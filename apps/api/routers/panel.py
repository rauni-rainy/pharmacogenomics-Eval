from fastapi import APIRouter, HTTPException, Request

from routers.report import resolve
from services.panel_review import ReviewRequest, review
from services import reference_sync

router = APIRouter()


@router.get("/catalog")
def catalog(request: Request):
    library = request.app.state.library
    return {
        "release": library.release, "digest": library.digest,
        "storage": request.app.state.storage,
        "topics": [{"drug": t.drug, "genes": t.genes, "markers": t.markers,
                    "category": t.category, "source": t.url} for t in library.topics],
    }


@router.get("/references")
def references():
    return reference_sync.load_available_snapshot(reference_sync.DEFAULT_SNAPSHOT)


@router.post("/review")
async def compare(body: ReviewRequest, request: Request):
    library = request.app.state.library
    topic = library.lookup(body.drug)
    if not topic:
        raise HTTPException(404, "Medication outside this evidence release")
    report = await resolve(body.session_id, request) if body.session_id is not None else None
    return review(library, topic, body.markers, report)
