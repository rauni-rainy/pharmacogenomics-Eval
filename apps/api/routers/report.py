from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import List

from db.database import get_db
from models.analysis_session import AnalysisSession

router = APIRouter()

class MedCheckRequest(BaseModel):
    session_id: str
    medications: List[str]

@router.get("/{session_id}")
async def get_report(session_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(AnalysisSession).where(AnalysisSession.id == session_id)
    result = await db.execute(stmt)
    session = result.scalars().first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    if session.status == "complete":
        return session.results_json
    elif session.status == "error":
        return {"status": "error", "message": "Analysis failed."}
    else:
        return {"status": "processing", "progress": "Analysis in progress. Please check back soon."}

@router.get("/{session_id}/pdf")
async def get_report_pdf(session_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(AnalysisSession).where(AnalysisSession.id == session_id)
    result = await db.execute(stmt)
    session = result.scalars().first()
    
    if not session or session.status != "complete":
        raise HTTPException(status_code=404, detail="Completed session not found")
        
    try:
        from xhtml2pdf import pisa
        from io import BytesIO
    except ImportError:
        raise HTTPException(status_code=500, detail="PDF generator is not installed correctly.")
        
    # Generate simple HTML wrapper for PDF representing the report
    html_content = f"""
    <html>
        <head><style>body {{ font-family: sans-serif; padding: 20px; }}</style></head>
        <body>
            <h1>Prakriti Pharmacogenomics Report</h1>
            <p><strong>Ancestry Confidence:</strong> {session.ancestry_confidence}</p>
            <h3>Summary</h3>
            <p>{session.results_json.get('summary', '')}</p>
            <h3>Gene Results</h3>
            <p>See web platform for full interactive details and actionable Drug Response Cards.</p>
            <p><i>Note: South Asian calibration applied where relevant. This report is for educational purposes.</i></p>
        </body>
    </html>
    """
    
    pdf_io = BytesIO()
    pisa_status = pisa.CreatePDF(html_content, dest=pdf_io)
    
    if pisa_status.err:
        raise HTTPException(status_code=500, detail="Failed to generate PDF document.")
        
    pdf_bytes = pdf_io.getvalue()
    
    return Response(
        content=pdf_bytes, 
        media_type="application/pdf", 
        headers={"Content-Disposition": f"attachment; filename=prakriti_report_{session_id}.pdf"}
    )

@router.post("/medication-check")
async def medication_check(request: MedCheckRequest, db: AsyncSession = Depends(get_db)):
    stmt = select(AnalysisSession).where(AnalysisSession.id == request.session_id)
    result = await db.execute(stmt)
    session = result.scalars().first()
    
    if not session or session.status != "complete":
        raise HTTPException(status_code=404, detail="Completed session not found")
        
    results_json = session.results_json
    concerns = results_json.get("high_concern_drugs", [])
    
    # Cross reference the provided meds against high concern list
    matched_concerns = []
    meds_lower = [m.lower() for m in request.medications]
    
    for c in concerns:
        if c.get("drug", "").lower() in meds_lower:
            matched_concerns.append(c)
            
    return {"status": "success", "checked_medications": request.medications, "concerns_found": matched_concerns}
