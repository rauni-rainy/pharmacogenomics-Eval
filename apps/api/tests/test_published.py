import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from scripts.compare_published import SNAPSHOT, compare


def test_independent_example_projections():
    cases = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert len(cases) == 2
    rows = [row for case in cases for row in compare(case)]
    assert len(rows) == 4
    assert all(r["phenotype_matches"] for r in rows)
    assert sum(r["label_comparison"] == "not_evaluated" for r in rows) == 3
    reference = next(r for r in rows if r["published_diplotype"] == "*38/*38")
    assert reference["panel_pattern"] == "REF/REF"
    assert reference["label_comparison"] == "not_evaluated"


def test_comparator_cannot_supply_the_answer():
    case = json.loads(SNAPSHOT.read_text(encoding="utf-8"))[0]
    case["genes"]["CYP2C19"]["phenotype"] = "Poor Metabolizer"
    assert not compare(case)[0]["phenotype_matches"]
    case["entries"]["rs4244285"]["gt"] = "AA"
    assert compare(case)[0]["phenotype_matches"]
    assert compare(case)[0]["label_comparison"] == "different_label"
    del case["entries"]["rs4986893"]
    with pytest.raises(ValueError):
        compare(case)
