"""Compare manually reviewed PharmCAT exports against named synthetic controls.

No directory scans, remote downloads or guessed PharmCAT JSON schema. A reviewer
supplies an explicit JSON manifest with a comparator version, synthetic sample
key, fixture SHA-256 and exact per-gene labels. This checks agreement only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from services.analysis_pipeline import demo_report
from services.diplotype_caller import PATTERNS
from services.samples import sample_text


def normalize_phenotype(name):
    key = "_".join(name.lower().replace("-", " ").replace("_", " ").split())
    return {"ultrarapid_metabolizer":"ultra_rapid_metabolizer",
            "non_carrier":"hla_b_1502_non_carrier",
            "carrier":"hla_b_1502_carrier"}.get(key, key)


def compare(manifest):
    if (not isinstance(manifest.get("pharmcat_version"), str)
            or not manifest["pharmcat_version"].strip()
            or not isinstance(manifest.get("cases"), list) or not manifest["cases"]):
        raise ValueError("No versioned comparison cases")
    results = []
    seen = set()
    for case in manifest["cases"]:
        sample = case["sample"]
        digest = hashlib.sha256(sample_text(sample).encode()).hexdigest()
        if case["sha256"] != digest or sample in seen:
            raise ValueError("Duplicate or stale fixture")
        seen.add(sample)
        if set(case["phenotypes"]) != set(PATTERNS):
            raise ValueError("Supply both evaluated genes including explicit nulls for missing calls")
        for g in demo_report(sample).gene_results:
            if g.gene not in PATTERNS:
                continue
            theirs = case["phenotypes"][g.gene]
            if theirs is not None and (not isinstance(theirs, str) or not theirs.strip()):
                raise ValueError("Provide a nonempty phenotype label or explicit null")
            a = normalize_phenotype(g.phenotype) if g.phenotype else None
            b = normalize_phenotype(theirs) if theirs else None
            state = ("both_unresolved" if a is None and b is None else
                     "match" if a and a == b else "disagreement")
            results.append(dict(sample=sample, gene=g.gene, panel=a, comparator=b, state=state))
    if not any(r["panel"] and r["comparator"] for r in results):
        raise ValueError("No comparable calls")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    rows = compare(json.loads(args.manifest.read_text(encoding="utf-8")))
    print(json.dumps(rows, indent=2))
    sys.exit(int(any(r["state"] == "disagreement" for r in rows)))
