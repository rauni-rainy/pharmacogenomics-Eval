import os
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '..', '.env'))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import upload, analysis, report

app = FastAPI(title="Prakriti API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router, prefix="/upload", tags=["Upload"])
app.include_router(analysis.router, prefix="/analysis", tags=["Analysis"])
app.include_router(report.router, prefix="/report", tags=["Report"])

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "prakriti-api"}
