import json
import os
import uuid
import hashlib
import aiofiles
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from db.database import get_db
from models.analysis_session import AnalysisSession
from services.file_parsers import FileTypeDetector
from services.analysis_pipeline import run_full_analysis

router = APIRouter()

TEMP_DIR = os.path.join(os.environ.get("TEMP", "/tmp"), "prakriti")
os.makedirs(TEMP_DIR, exist_ok=True)

# Location of pre-generated sample VCFs + metadata
SAMPLE_VCF_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_vcfs"
SAMPLE_META_FILE = SAMPLE_VCF_DIR / "sample_metadata.json"

# Valid sample keys → filenames
SAMPLE_KEYS: dict[str, str] = {
    "high_risk_sa": "sample_high_risk_sa.vcf",
    "standard_sa":  "sample_standard_sa.vcf",
    "normal":       "sample_normal.vcf",
}


def _load_sample_metadata() -> dict:
    """Load sample_metadata.json, return empty dict on missing file."""
    if SAMPLE_META_FILE.exists():
        return json.loads(SAMPLE_META_FILE.read_text(encoding="utf-8"))
    return {"samples": []}


# ─────────────────────────────────────────────────────────────────────────────
# POST /upload/init  — initialize chunked upload
# ─────────────────────────────────────────────────────────────────────────────

class InitUploadRequest(BaseModel):
    filename: str
    fileSize: int
    fileType: str
    totalChunks: int

@router.post("/init")
async def init_upload(body: InitUploadRequest):
    session_uuid = str(uuid.uuid4())
    session_dir = os.path.join(TEMP_DIR, session_uuid)
    os.makedirs(session_dir, exist_ok=True)
    
    meta = {
        "filename": body.filename,
        "fileSize": body.fileSize,
        "fileType": body.fileType,
        "totalChunks": body.totalChunks,
        "chunksReceived": 0
    }
    
    with open(os.path.join(session_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)
        
    return {"uploadSessionId": session_uuid}

# ─────────────────────────────────────────────────────────────────────────────
# POST /upload/chunk  — receive a file chunk
# ─────────────────────────────────────────────────────────────────────────────

from fastapi import Form

@router.post("/chunk")
async def upload_chunk(
    chunk: UploadFile = File(...),
    chunkIndex: int = Form(...),
    uploadSessionId: str = Form(...)
):
    session_dir = os.path.join(TEMP_DIR, uploadSessionId)
    if not os.path.exists(session_dir):
        raise HTTPException(status_code=404, detail="Upload session not found")
        
    meta_path = os.path.join(session_dir, "meta.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
        
    chunk_path = os.path.join(session_dir, f"chunk_{chunkIndex:06d}")
    async with aiofiles.open(chunk_path, "wb") as out_file:
        while data := await chunk.read(1024 * 1024):
            await out_file.write(data)
            
    meta["chunksReceived"] += 1
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
        
    return {"received": True, "chunkIndex": chunkIndex}

# ─────────────────────────────────────────────────────────────────────────────
# POST /upload/finalize  — assemble chunks and start analysis
# ─────────────────────────────────────────────────────────────────────────────

class FinalizeUploadRequest(BaseModel):
    uploadSessionId: str

@router.post("/finalize")
async def finalize_upload(
    body: FinalizeUploadRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    session_uuid = body.uploadSessionId
    session_dir = os.path.join(TEMP_DIR, session_uuid)
    
    if not os.path.exists(session_dir):
        raise HTTPException(status_code=404, detail="Upload session not found")
        
    meta_path = os.path.join(session_dir, "meta.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
        
    if meta["chunksReceived"] != meta["totalChunks"]:
        raise HTTPException(status_code=400, detail=f"Missing chunks. Received {meta['chunksReceived']} of {meta['totalChunks']}")
        
    assembled_path = os.path.join(session_dir, f"assembled_{meta['filename']}")
    sha256_hash = hashlib.sha256()
    
    # Assemble chunks
    async with aiofiles.open(assembled_path, "wb") as out_file:
        for i in range(meta["totalChunks"]):
            chunk_path = os.path.join(session_dir, f"chunk_{i:06d}")
            async with aiofiles.open(chunk_path, "rb") as in_file:
                while data := await in_file.read(1024 * 1024):
                    sha256_hash.update(data)
                    await out_file.write(data)
            os.remove(chunk_path) # Cleanup chunk after appending
            
    file_hash = sha256_hash.hexdigest()
    
    # Deduplication
    stmt = select(AnalysisSession).where(
        AnalysisSession.file_hash == file_hash,
        AnalysisSession.status == "complete",
    )
    result = await db.execute(stmt)
    existing = result.scalars().first()

    if existing:
        os.remove(assembled_path)
        return {
            "session_id": str(existing.id),
            "status": "complete",
            "file_type": existing.file_type,
        }

    # Detect file type
    detector = FileTypeDetector()
    file_type = detector.detect(assembled_path)

    if file_type == "unknown":
        os.remove(assembled_path)
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Please upload VCF or 23andMe raw data.",
        )

    # Create session record
    analysis_session_uuid_obj = uuid.uuid4()
    analysis_session_uuid = str(analysis_session_uuid_obj)
    
    new_session = AnalysisSession(
        id=analysis_session_uuid_obj,
        file_hash=file_hash,
        file_type=file_type,
        status="processing",
    )
    db.add(new_session)
    await db.commit()

    # Launch background analysis
    background_tasks.add_task(run_full_analysis, analysis_session_uuid, assembled_path, file_type)

    return {"session_id": analysis_session_uuid, "status": "processing", "file_type": file_type}


# ─────────────────────────────────────────────────────────────────────────────
# POST /upload/sample  — load a pre-generated synthetic VCF
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/sample")
async def upload_sample(
    sample_type: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Load a pre-generated synthetic VCF and run it through the same full
    analysis pipeline as a real upload.  Returns the same
    {"session_id", "status", "file_type"} envelope so the frontend can poll
    /report/{session_id} identically.
    """
    sample_key = sample_type.strip().lower()

    if sample_key not in SAMPLE_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown sample key '{sample_key}'. "
                   f"Valid options: {', '.join(SAMPLE_KEYS)}",
        )

    vcf_filename = SAMPLE_KEYS[sample_key]
    vcf_path = SAMPLE_VCF_DIR / vcf_filename

    if not vcf_path.exists():
        raise HTTPException(
            status_code=404,
            detail=(
                f"Sample file '{vcf_filename}' not found. "
                "Run scripts/generate_sample_vcfs.py to generate sample data."
            ),
        )

    # Use a deterministic hash so repeated clicks on the same sample reuse
    # any existing completed session (same deduplication as real uploads).
    file_hash = f"synthetic__{sample_key}"

    stmt = select(AnalysisSession).where(
        AnalysisSession.file_hash == file_hash,
        AnalysisSession.status == "complete",
    )
    result = await db.execute(stmt)
    existing = result.scalars().first()

    if existing:
        return {
            "session_id": str(existing.id),
            "status": "complete",
            "file_type": "vcf",
            "is_sample": True,
            "sample_key": sample_key,
            "display_name": _get_display_name(sample_key),
        }

    # Create a fresh analysis session
    session_uuid_obj = uuid.uuid4()
    session_uuid = str(session_uuid_obj)

    new_session = AnalysisSession(
        id=session_uuid_obj,
        file_hash=file_hash,
        file_type="vcf",
        status="processing",
    )
    db.add(new_session)
    await db.commit()

    # Run through the *real* pipeline — no special-casing
    background_tasks.add_task(
        run_full_analysis,
        session_uuid,
        str(vcf_path),   # absolute path to pre-generated VCF
        "vcf",
        is_sample=True,
        sample_key=sample_key,
    )

    return {
        "session_id": session_uuid,
        "status": "processing",
        "file_type": "vcf",
        "is_sample": True,
        "sample_key": sample_key,
        "display_name": _get_display_name(sample_key),
    }


# ─────────────────────────────────────────────────────────────────────────────
# GET /upload/samples  — list available sample profiles
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/samples")
async def list_samples():
    """Return metadata for all available sample profiles."""
    meta = _load_sample_metadata()
    # Enrich each entry with availability flag
    for sample in meta.get("samples", []):
        vcf_path = SAMPLE_VCF_DIR / sample["filename"]
        sample["available"] = vcf_path.exists()
    return meta


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_display_name(sample_key: str) -> str:
    meta = _load_sample_metadata()
    for s in meta.get("samples", []):
        if s.get("sample_key") == sample_key:
            return s.get("display_name", sample_key)
    return sample_key
