"""Independent study checks, arbitrary inventories and API ownership boundaries."""
from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pydantic import ValidationError
from pypdf import PdfReader
import pytest

from data.release import checked
from main import create_app
from services.evidence import BUNDLED, Catalog
from services.analysis_pipeline import analyze
from services.panel_review import review
from services.samples import sample_text
from services.south_asian_calibrator import comparison_rows, genotype_rows


@pytest.fixture
def api():
    with TestClient(create_app()) as c:
        yield c


def test_catalog_rejects_wrong_identity_and_duplicate_media():
    for key, bad in [("rsid", "rs2844682"), ("allele", "G")]:
        obj = BUNDLED.model_dump()
        obj["india"]["rows"][0][key] = bad
        with pytest.raises(ValidationError):
            Catalog.model_validate(obj)
    obj = BUNDLED.model_dump()
    obj["topics"].append(obj["topics"][0])
    with pytest.raises(ValidationError):
        Catalog.model_validate(obj)


@pytest.mark.parametrize("bad", [[0, 0, 0], [-1, 0, 0], [1, 2], [1, 1.2, 3], [True, 1, 1]])
def test_counts_fail_closed(bad):
    obj = BUNDLED.model_dump()
    obj["india"]["rows"][0]["counts"][0] = bad
    with pytest.raises(ValidationError):
        Catalog.model_validate(obj)


def test_postgres_payload_must_match_checked_release():
    record = SimpleNamespace(payload=BUNDLED.model_dump(), digest=BUNDLED.digest)
    assert checked(record) == BUNDLED
    record.payload["topics"][0]["drug"] = "altered"
    record.digest = Catalog.model_validate(record.payload).digest
    with pytest.raises(ValueError, match="digest"):
        checked(record)
    with pytest.raises(ValueError, match="missing"):
        checked(None)


def test_counts_reproduce_study_fractions():
    # PMC4785517, Table 3. Balija 2/68 is printed as .030 in the paper.
    expected = {
        "rs1799929": [.326, .296, .338, .326, .300, .235],
        "rs1799930": [.413, .444, .309, .442, .356, .382],
        "rs1799931": [.043, .037, .030, .070, .100, .118],
    }
    for key, fractions in expected.items():
        groups = genotype_rows(BUNDLED.india, key)
        assert [row["people"] for row in groups] == [46, 27, 34, 43, 45, 17]
        assert [row["frequency"] for row in groups] == pytest.approx(fractions, abs=.001)
    assert genotype_rows(BUNDLED.india, "rs1208") == []


def test_exac_context_is_separate_and_missing_is_not_zero():
    rows = {r["rsid"]: r for r in comparison_rows()}
    assert len(rows) == 8
    assert [c["frequency"] for c in rows["rs1799930"]["cohorts"]] == [.36, .29, .25]
    assert [c["frequency"] for c in rows["rs1057910"]["cohorts"]] == [.11, .07, .034]
    assert rows["rs4986893"]["cohorts"][1]["frequency"] == 0
    assert "rs1208" not in rows


def test_paste_inventory_only_no_genotype_inference(api):
    result = api.post("/panel/review", json={"drug":" isoniAzid ",
        "markers":["rs1799930", "rs1799930", "rs1799931", "rs999"]}).json()
    assert result["included"] == 2 and result["total"] == 6
    assert result["observed"] is None and result["patterns"] == []
    assert result["outside_topic"] == result["duplicates"] == 1
    assert all(s["genotype"] is None for s in result["sites"])
    example = next(s for s in result["sites"] if s["rsid"] == "rs1799930")
    assert example["groups"][0]["copies"] == 38
    assert example["groups"][0]["denominator"] == 92
    assert example["comparison"]["cohorts"][0]["frequency"] == .36


def test_empty_list_is_not_full_and_sample_data_can_only_be_removed(api):
    body = {"session_id":"complete", "drug":"Clopidogrel"}
    full = api.post("/panel/review", json=body).json()
    assert full["patterns"][0]["pattern"] == "REF/*2"
    empty = api.post("/panel/review", json={**body,"markers":[]}).json()
    assert empty["observed"] == empty["included"] == 0
    assert not empty["patterns"] and all(s["state"] == "excluded" for s in empty["sites"])
    assert all(s["genotype"] is None for s in empty["sites"])
    masked = api.post("/panel/review", json={**body,"markers":["rs4986893","rs12248560"]}).json()
    assert masked["observed"] == 2 and masked["status"] == "incomplete"
    assert not masked["patterns"]
    assert api.post("/panel/review", json=body).json() == full


@pytest.mark.parametrize("sample,drug,status,included,observed", [
    ("complete","Isoniazid","coverage_only",6,6),
    ("complete","Warfarin","coverage_only",3,3),
    ("complete","Simvastatin","coverage_only",1,1),
    ("complete","Ibuprofen","example_pattern",2,2),
    ("missing","Clopidogrel","incomplete",3,2),
    ("ambiguous","Clopidogrel","unresolved",3,3),
])
def test_assay_sample_and_interpretability_are_independent(api,sample,drug,status,included,observed):
    data = api.post("/panel/review", json={"drug":drug,"session_id":sample}).json()
    assert (data["status"],data["included"],data["observed"]) == (status,included,observed)
    assert bool(data["patterns"]) == (status == "example_pattern")
    assert data["digest"] == api.get("/panel/catalog").json()["digest"]


@pytest.mark.parametrize("extra", [{"markers":["rs0"]},{"markers":["rs1799930 0/1"]},
                                  {"markers":[123]},{"genotype":"GG"},{"markers":["rs1"]*10001}])
def test_no_raw_data_or_unbounded_ids(api,extra):
    assert api.post("/panel/review",json={"drug":"isoniazid", **extra}).status_code == 422


def test_no_fuzzy_match_or_unknown_sample_fallback(api):
    assert api.post("/panel/review", json={"drug":"ibuprofen 400"}).status_code == 404
    assert api.post("/panel/review", json={"drug":"ibuprofen","session_id":"unavailable"}).status_code == 404


def test_reader_rejection_propagates_through_medication_review():
    vcf = sample_text("complete").replace("GT\t0/1", "GT\t./.")
    report = analyze(BytesIO(vcf.encode()))
    data = review(BUNDLED, BUNDLED.lookup("clopidogrel"), None, report)
    assert data["sites"][0]["state"] == "no_call"
    assert data["observed"] == 2 and not data["patterns"]


def test_new_topic_is_loaded_without_code_changes():
    raw = BUNDLED.model_dump()
    raw["topics"][0]["drug"] = "Synthetic Topic"
    raw["topics"][0]["markers"] = ["rs1799930", "rs1208"]
    library = Catalog.model_validate(raw)
    info = review(library, library.lookup("synthetic topic"), ["rs1208"], None)
    assert (info["total"], info["included"]) == (2, 1)
    assert info["sites"][1]["comparison"] is None


def test_pdf_and_report_use_same_topic_release(api):
    pdf = api.get("/report/missing/pdf")
    text = " ".join(" ".join(p.extract_text().split()) for p in PdfReader(BytesIO(pdf.content)).pages)
    assert BUNDLED.release in text
    assert "Clopidogrel CYP2C19 2/3 observed" in text
    assert "Isoniazid NAT2 6/6 observed" in text
    assert all(t.url in text for t in BUNDLED.topics)
