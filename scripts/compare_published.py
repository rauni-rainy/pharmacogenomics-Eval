"""Compare five projected sites with the two public PharmCAT example reports.

This does not run PharmCAT or reproduce full haplotype calling. Only the
source genotype columns enter the pipeline. Published labels are read after
analysis, never supplied to the parser or model.
"""
from io import BytesIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from services.analysis_pipeline import analyze
from services.diplotype_caller import MARKERS
from services.panel import PANEL

SNAPSHOT = ROOT / "apps/api/tests/fixtures/pharmcat_examples.json"


def compare(case):
    if set(case["genes"]) != set(MARKERS):
        raise ValueError("Missing comparator gene")
    keys = {k for markers in MARKERS.values() for k in markers}
    if set(case["entries"]) != keys:
        raise ValueError("Incomplete example")
    lines = ["# GRCh38, forward strand"]
    for k, obs in case["entries"].items():
        if PANEL[k].ref != obs["ref"]:
            raise ValueError("External reference does not match panel")
        lines.append(f"{k}\t10\t{obs['pos']}\t{obs['gt']}")
    result = analyze(BytesIO(("\n".join(lines) + "\n").encode()))
    rows = []
    for g in result.gene_results:
        if g.gene not in MARKERS:
            continue
        expected = case["genes"][g.gene]
        pattern = g.diplotype
        exact = ("not_evaluated" if not pattern or "REF" in pattern else
                 "same_label" if pattern == expected["label"] else "different_label")
        rows.append(dict(example=case["name"], gene=g.gene, source=case["url"],
                         version=case["version"], data_version=case["data_version"],
                         panel_pattern=pattern, published_diplotype=expected["label"],
                         label_comparison=exact, panel_phenotype=g.phenotype,
                         published_phenotype=expected["phenotype"],
                         phenotype_matches=g.phenotype == expected["phenotype"]))
    return rows


if __name__ == "__main__":
    results = [r for c in json.loads(SNAPSHOT.read_text(encoding="utf-8")) for r in compare(c)]
    print(json.dumps(results, indent=2))
    sys.exit(int(not results or any(not r["phenotype_matches"] or
                                  r["label_comparison"] == "different_label" for r in results)))
