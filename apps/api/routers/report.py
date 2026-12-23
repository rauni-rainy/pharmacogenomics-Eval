from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from routers.upload import owned
from services.analysis_pipeline import Report, demo_report
from services.pdf_generator import generate_pdf
from services.samples import SAMPLES
from services.panel_review import review

router = APIRouter()


async def resolve(sid: str, request: Request) -> Report:
    if sid in SAMPLES:
        return await run_in_threadpool(demo_report, sid, catalog=request.app.state.library)
    job = owned(request, sid)
    if job.status == "error":
        raise HTTPException(422, "Analysis failed")
    if job.report is None:
        raise HTTPException(409, "Report is not ready")
    return job.report


@router.get("/{session_id}", response_model=Report)
async def report(session_id: str, request: Request):
    return await resolve(session_id, request)


@router.get("/{session_id}/pdf")
async def pdf(session_id: str, request: Request):
    result = await resolve(session_id, request)
    data = await run_in_threadpool(generate_pdf, result, catalog=request.app.state.library)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="prakriti-evidence.pdf"'})


class MedCheckRequest(BaseModel):
    session_id: str = Field(max_length=64)
    medications: list[str] = Field(min_length=1, max_length=12)


@router.post("/medication-check")
async def check(body: MedCheckRequest, request: Request):
    result = await resolve(body.session_id, request)
    library = request.app.state.library
    items = []
    for term in body.medications:
        if not term.strip() or len(term) > 80:
            raise HTTPException(422, "Invalid topic")
        topic = library.lookup(term)
        if topic is None:
            items.append(dict(query=term, state="unsupported", gene=None, source=None))
            continue
        evidence = review(library, topic, None, result)
        state = "reference_only" if evidence["status"] == "example_pattern" else "insufficient_evidence"
        items.append(dict(query=term, state=state, gene=" / ".join(topic.genes),
                          source=topic.url, drug=topic.drug, coverage=evidence["status"]))
    return {"items": items, "message": "Reference lookup only. Medication safety was not assessed."}
