"""Read each published series separately. No ancestry or effect estimates."""
from services.evidence import BUNDLED
from services.panel import RESEARCH_SITES


def comparison_rows(catalog=BUNDLED):
    study = catalog.exac
    for row in study.rows:
        yield {
            "gene": RESEARCH_SITES[row.rsid].gene, "rsid": row.rsid, "allele": row.allele,
            "source": study.url, "label": study.citation,
            "cohorts": [dict(id=c.id, label=c.label, cohort_size=c.n,
                             frequency=row.frequencies[c.id]) for c in study.cohorts],
        }


def genotype_rows(study, rsid):
    row = next((r for r in study.rows if r.rsid == rsid), None)
    if row is None:
        return []
    results = []
    for label, (ref, het, alt) in zip(study.groups, row.counts, strict=True):
        n = ref + het + alt
        results.append(dict(label=label, ref=ref, het=het, alt=alt, people=n,
                            copies=het + 2 * alt, denominator=2 * n,
                            frequency=(het + 2 * alt) / (2 * n)))
    return results
