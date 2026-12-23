"""Public controls plus opt-in, bounded local uploads for a single process."""
import asyncio
import secrets
import time
from dataclasses import dataclass, field
from io import BytesIO
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from services.analysis_pipeline import Report, analyze
from services.samples import SAMPLES, sample_text

router = APIRouter()
local = APIRouter()
PART = 5 * 1024 * 1024
MAX_FILE = 32 * 1024 * 1024
TTL = 15 * 60
CAPACITY = 6


@router.get("/samples")
def samples(request: Request):
    return {"samples": [{"sample_key": k, "display_name": v[0], "description": v[1]}
                        for k, v in SAMPLES.items()],
            "uploads_enabled": bool(request.app.state.local_token)}


@router.get("/samples/{key}/{fmt}")
def download_sample(key: str, fmt: Literal["vcf", "tsv"]):
    if key not in SAMPLES:
        raise HTTPException(404, "Unknown example")
    return Response(sample_text(key, fmt), media_type="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="synthetic-{key}.{fmt}"'})


@router.post("/sample")
def select_sample(sample_type: str):
    if sample_type not in SAMPLES:
        raise HTTPException(400, "Unknown example")
    return {"session_id": sample_type, "status": "complete", "is_sample": True}


@dataclass
class Job:
    size: int
    count: int
    secret: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)
    chunks: dict[int, bytes] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    status: str = "uploading"
    report: Report | None = None


def expire(app):
    for sid, job in list(app.state.jobs.items()):
        if not job.lock.locked() and job.expires <= time.monotonic():
            app.state.jobs.pop(sid, None)


def owned(request, sid):
    expire(request.app)
    job = request.app.state.jobs.get(sid)
    cookie = request.cookies.get(f"prakriti_{sid}", "")
    if not job or not cookie.isascii() or not secrets.compare_digest(cookie, job.secret):
        raise HTTPException(404, "Local session unavailable or expired")
    return job


class Init(BaseModel):
    fileSize: int = Field(gt=0, le=MAX_FILE, strict=True)
    totalChunks: int = Field(gt=0, le=(MAX_FILE + PART - 1) // PART, strict=True)


@local.post("/init")
async def init(body: Init, request: Request, response: Response):
    expected = request.app.state.local_token
    supplied = request.headers.get("Authorization", "")
    if not expected or not supplied.isascii() or not secrets.compare_digest(supplied, "Bearer " + expected):
        raise HTTPException(403, "Local access key required")
    if body.totalChunks != (body.fileSize + PART - 1) // PART:
        raise HTTPException(400, "Unexpected chunk count")
    expire(request.app)
    if len(request.app.state.jobs) >= CAPACITY:
        raise HTTPException(429, "Local session limit reached. Clear an earlier report or wait 15 minutes.")
    sid = str(uuid4())
    job = Job(body.fileSize, body.totalChunks)
    request.app.state.jobs[sid] = job
    response.set_cookie(f"prakriti_{sid}", job.secret, max_age=TTL, httponly=True,
                        samesite="strict", secure=request.url.scheme == "https")
    return {"uploadSessionId": sid}


@local.put("/chunk/{session_id}/{index}")
async def chunk(session_id: UUID, index: int, request: Request):
    sid = str(session_id)
    job = owned(request, sid)
    if not 0 <= index < job.count:
        raise HTTPException(400, "Invalid chunk index")
    required = min(PART, job.size - index * PART)
    async with job.lock:
        if job.status != "uploading" or owned(request, sid) is not job:
            raise HTTPException(409, "Upload no longer active")
        buf = bytearray()
        try:
            async with asyncio.timeout(30):
                async for part in request.stream():
                    if len(buf) + len(part) > required:
                        raise HTTPException(413, "Chunk too large")
                    buf.extend(part)
        except TimeoutError:
            raise HTTPException(408, "Chunk timed out")
        if len(buf) != required:
            raise HTTPException(400, "Incomplete chunk")
        if index in job.chunks and job.chunks[index] != buf:
            raise HTTPException(409, "Conflicting chunk retry")
        job.chunks[index] = bytes(buf)
        return {"received": len(job.chunks), "chunkIndex": index}


class Finalize(BaseModel):
    uploadSessionId: UUID


@local.post("/finalize")
async def finalize(body: Finalize, request: Request):
    sid = str(body.uploadSessionId)
    job = owned(request, sid)
    async with job.lock:
        if owned(request, sid) is not job:
            raise HTTPException(404, "Session expired")
        if job.status == "error":
            raise HTTPException(422, "Previous analysis failed. Start a new upload.")
        if job.status == "uploading":
            if set(job.chunks) != set(range(job.count)) or sum(map(len, job.chunks.values())) != job.size:
                raise HTTPException(400, "Missing chunks")
            job.status = "processing"
            try:
                with BytesIO(b"".join(job.chunks[i] for i in range(job.count))) as raw:
                    job.chunks.clear()
                    job.report = await run_in_threadpool(analyze, raw, catalog=request.app.state.library)
                job.status = "complete"
            except ValueError:
                raise HTTPException(422, "Invalid or unsupported input. Check assembly, format and sample count.")
            except Exception:
                raise HTTPException(500, "Local analysis failed")
            finally:
                job.chunks.clear()
                if not job.report:
                    job.status = "error"
        return {"session_id": sid, "status": job.status}


@local.delete("/{session_id}")
async def discard(session_id: UUID, request: Request, response: Response):
    sid = str(session_id)
    job = owned(request, sid)
    async with job.lock:
        request.app.state.jobs.pop(sid, None)
        job.chunks.clear()
        job.report = None
        job.status = "deleted"
    response.delete_cookie(f"prakriti_{sid}")
    return {"status": "deleted"}
