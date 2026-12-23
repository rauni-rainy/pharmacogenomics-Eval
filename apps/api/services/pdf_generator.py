"""Render plain text from the exact API report. No HTML or external fetches."""
from io import BytesIO
from textwrap import wrap

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from services.analysis_pipeline import Report


def generate_pdf(report: Report) -> bytes:
    output = BytesIO()
    canvas = Canvas(output, pagesize=A4)
    canvas.setTitle("Prakriti | Educational evidence report")
    y = 0

    def page():
        nonlocal y
        if y:
            canvas.showPage()
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawString(42, 795, "PRAKRITI    /    EDUCATIONAL EVIDENCE REPORT")
        canvas.setFont("Helvetica", 9)
        for i, part in enumerate(wrap(report.limitation, width=94)):
            canvas.drawString(42, 774 - i * 13, part)
        canvas.drawString(42, 35, f"GRCh38    /    {report.version}    /    Page {canvas.getPageNumber()}")
        y = 738

    def line(text, bold=False):
        nonlocal y
        for part in wrap(text, width=83 if bold else 99):
            if y < 64:
                page()
            canvas.setFont("Helvetica-Bold" if bold else "Helvetica", 11 if bold else 10)
            canvas.drawString(42, y, part)
            y -= 15

    page()
    line(("Synthetic example  /  " if report.sample_key else "") + report.title, True)
    line(f"{report.observed} of {report.required} panel sites observed.")
    line(report.summary)
    for item in report.gene_results:
        if y < 160 + 15 * len(item.observations):
            page()
        y -= 12
        line(f"{item.gene}  /  {item.status.replace('_', ' ')}", True)
        if item.phenotype:
            line(f"{item.diplotype}   {item.phenotype}")
        line(item.explanation)
        for obs in item.observations:
            line(f"{obs.rsid}   {obs.position}   {obs.ref}>{obs.alt}   {obs.genotype or '-'}   {obs.state}")
        if item.source:
            line(item.source)
    if y < 225:
        page()
    y -= 12
    line("Published test allele frequencies   /   Reference cohorts only", True)
    for row in report.comparisons:
        line(f"{row.rsid} {row.allele}    " + "    ".join(
            f"{c.id} {c.frequency * 100:.3f}%" for c in row.cohorts))
    if report.comparisons:
        first = report.comparisons[0]
        line("   ".join(f"{c.id} {c.label} (n={c.cohort_size})" for c in first.cohorts))
        line(first.label + "   " + first.source)
        line("Rounded study values. Cohort sizes are not site-level denominators. A reported zero can reflect rounding.")
    canvas.save()
    return output.getvalue()
