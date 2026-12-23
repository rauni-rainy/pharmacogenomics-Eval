"""Published cohort observations. Never inputs to a personal result."""
from services.panel import PANEL

# Table 1 reports rounded allele frequencies. The header lists cohort sizes,
# not per-site allele numbers. Do not manufacture counts from rounded values.
REFERENCE = "https://pmc.ncbi.nlm.nih.gov/articles/PMC6200732/"
COHORTS = (
    ("SAS", "South Asian", 8256),
    ("NFE", "Non-Finnish European", 33370),
    ("EAS", "East Asian", 4327),
)
FREQUENCIES = {
    "rs4244285": ("A", (0.34, 0.15, 0.31)),
    "rs4986893": ("A", (0.004, 0.000, 0.07)),
    "rs1799853": ("T", (0.05, 0.13, 0.00035)),
}


def comparison_rows():
    for rsid, (allele, values) in FREQUENCIES.items():
        if allele != PANEL[rsid].alt:
            raise ValueError("Reference allele mismatch")
        yield {
            "gene": PANEL[rsid].gene, "rsid": rsid, "allele": allele,
            "source": REFERENCE, "label": "ExAC cohorts · Table 1 · 2018",
            "cohorts": [
                {"id": code, "label": label, "cohort_size": size, "frequency": frequency}
                for (code, label, size), frequency in zip(COHORTS, values, strict=True)
            ],
        }
