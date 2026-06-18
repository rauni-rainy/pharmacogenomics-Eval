from datetime import datetime
import io

def generate_clinical_pdf(session_id: str, results_dict: dict) -> bytes:
    try:
        from xhtml2pdf import pisa
        from io import BytesIO
    except ImportError:
        raise RuntimeError("PDF generator is not installed correctly.")
        
    ancestry = results_dict.get("ancestry", {})
    summary = results_dict.get("summary", "")
    genes = results_dict.get("gene_results", [])
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Prakriti Pharmacogenomics Report</title>
        <style>
            @page {{ margin: 2cm; }}
            body {{ font-family: 'Helvetica', 'Arial', sans-serif; color: #333; line-height: 1.5; }}
            h1 {{ color: #E8963A; border-bottom: 2px solid #E8963A; padding-bottom: 10px; font-family: 'Georgia', serif; margin-bottom: 10px; }}
            h2 {{ color: #1E2D45; margin-top: 30px; border-bottom: 1px solid #ccc; padding-bottom: 5px; }}
            h3 {{ color: #3B8FDB; margin-bottom: 5px; }}
            .metadata {{ font-size: 14px; margin-bottom: 20px; color: #666; background: #f9f9f9; padding: 15px; border-radius: 5px; border-left: 4px solid #1E2D45; }}
            .summary {{ font-size: 16px; margin-bottom: 30px; font-style: italic; border-left: 4px solid #E8963A; padding-left: 15px; }}
            .gene-card {{ border: 1px solid #ddd; border-radius: 8px; padding: 20px; margin-bottom: 20px; page-break-inside: avoid; }}
            .gene-title {{ font-size: 20px; font-weight: bold; margin-bottom: 10px; }}
            .phenotype {{ display: inline-block; padding: 4px 8px; background: #eee; border-radius: 4px; font-size: 14px; font-weight: bold; margin-left: 10px; border: 1px solid #ccc; }}
            .context {{ background: #fff8eb; padding: 10px; border-left: 3px solid #E8963A; margin: 15px 0; font-size: 14px; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 14px; }}
            th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; vertical-align: top; }}
            th {{ background-color: #f5f5f5; color: #333; font-weight: bold; }}
            .disclaimer {{ margin-top: 50px; font-size: 12px; color: #666; text-align: justify; border-top: 1px solid #ccc; padding-top: 20px; page-break-before: always; }}
            .acknowledgment {{ margin-top: 20px; font-size: 12px; color: #666; text-align: justify; }}
            .severity-HIGH {{ color: #EF4444; font-weight: bold; }}
            .severity-MODERATE {{ color: #E8963A; font-weight: bold; }}
            .severity-LOW {{ color: #7A8BA3; }}
        </style>
    </head>
    <body>
        <h1>PRAKRITI Pharmacogenomics Report</h1>
        <div class="metadata">
            <strong>Session ID:</strong> {session_id}<br>
            <strong>Date Generated:</strong> {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC<br>
            <strong>Ancestry Confidence:</strong> South Asian ancestry confidence: {int(ancestry.get('sas_confidence', 0)*100)}% ({ancestry.get('confidence_label', '')})
        </div>
        
        <div class="summary">
            {summary}
        </div>
        
        <h2>Gene Analysis Results</h2>
    """
    
    for g in genes:
        diplo = g.get('diplotype', {})
        interp = g.get('interpretation', {})
        
        gene_name = diplo.get('gene', 'Unknown')
        diplotype = diplo.get('diplotype', '')
        phenotype = diplo.get('phenotype_display', '')
        context = diplo.get('sas_context_note', '')
        meds = interp.get('affected_medications', [])
        
        html += f"""
        <div class="gene-card">
            <div class="gene-title">{gene_name} <span style="font-size: 16px; font-family: monospace; color: #666;">{diplotype}</span> <span class="phenotype">{phenotype}</span></div>
            <div class="context"><strong>South Asian Context:</strong> {context}</div>
        """
        
        if meds:
            html += """
            <table>
                <tr>
                    <th width="25%">Drug</th>
                    <th width="20%">Impact</th>
                    <th width="55%">Recommendation</th>
                </tr>
            """
            for m in meds:
                sev = m.get('severity', 'LOW').upper()
                html += f"""
                <tr>
                    <td><strong>{m.get('drug_name', '')}</strong></td>
                    <td class="severity-{sev}">{sev}</td>
                    <td>{m.get('recommendation', '')}</td>
                </tr>
                """
            html += "</table>"
        else:
            html += "<p style='font-size: 14px; color: #666; font-style: italic;'>No actionable medications found for this phenotype.</p>"
            
        html += "</div>"
        
    html += """
        <div class="disclaimer">
            <strong>Clinical Disclaimer:</strong> This report is for educational purposes only. It does not constitute medical advice. Pharmacogenomics results should be discussed with a qualified healthcare provider or clinical pharmacist before making any changes to medications. Do not alter, start, or stop any prescribed treatments based solely on this automated analysis.
        </div>
        <div class="acknowledgment">
            <strong>Acknowledgments:</strong> PGx data sourced from CPIC (cpicpgx.org) and PharmGKB (pharmgkb.org). South Asian population frequencies derived from the gnomAD v4 South Asian subset.
        </div>
    </body>
    </html>
    """
    
    pdf_io = BytesIO()
    pisa_status = pisa.CreatePDF(html, dest=pdf_io)
    
    if pisa_status.err:
        raise RuntimeError("Failed to generate PDF document.")
        
    return pdf_io.getvalue()
