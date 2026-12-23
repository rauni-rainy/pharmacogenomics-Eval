import asyncio
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from routers import report, upload


async def sweep(app):
    while True:
        await asyncio.sleep(30)
        upload.expire(app)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(sweep(app))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        app.state.jobs.clear()


def create_app(local_token=""):
    api = FastAPI(title="Prakriti evidence explorer", lifespan=lifespan)
    api.state.jobs = {}
    api.state.local_token = local_token
    api.include_router(upload.router, prefix="/upload")
    api.include_router(report.router, prefix="/report")
    if local_token:
        if len(local_token) < 32 or not local_token.isascii() or any(c.isspace() for c in local_token):
            raise ValueError("PRAKRITI_LOCAL_TOKEN must be at least 32 ASCII characters without spaces")
        api.include_router(upload.local, prefix="/upload")

    @api.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"detail": "Invalid request fields"}, status_code=422)

    @api.middleware("http")
    async def privacy(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @api.get("/health")
    def health():
        return {"status": "ok", "service": "prakriti-api"}

    return api


# Explicit process configuration only. Never activate uploads from a checked-out .env.
app = create_app(os.environ.get("PRAKRITI_LOCAL_TOKEN", ""))
