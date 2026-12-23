from io import BytesIO
import gzip
import time

from fastapi.testclient import TestClient
from pypdf import PdfReader
import pytest

from main import create_app
from routers import upload
from services.analysis_pipeline import analyze
from services.samples import SAMPLES, sample_text

KEY = "a" * 32
AUTH = {"Authorization": "Bearer " + KEY}


def start(c, data):
    body = {"fileSize": len(data), "totalChunks": (len(data) + upload.PART - 1) // upload.PART}
    return c.post("/upload/init", headers=AUTH, json=body).json()["uploadSessionId"]


def finish(c, sid):
    return c.post("/upload/finalize", json={"uploadSessionId": sid})


@pytest.mark.parametrize("key", SAMPLES)
def test_sample_formats_and_pdf(key):
    with TestClient(create_app()) as c:
        vcf = c.get(f"/upload/samples/{key}/vcf").content
        tsv = c.get(f"/upload/samples/{key}/tsv").content
        output = [analyze(BytesIO(b)) for b in (vcf, tsv, gzip.compress(vcf))]
        assert all(report.gene_results == output[0].gene_results for report in output)
        assert c.post("/upload/sample", params={"sample_type":key}).json()["session_id"] == key
        result = c.get("/report/" + key).json()
        assert result["observed"] == (17 if key == "missing" else 18)
        assert result["gene_results"][0]["status"] == (
            "indeterminate" if key in ("missing","ambiguous") else "panel_pattern")
        if key == "missing":
            assert result["gene_results"][0]["observations"][1]["state"] == "missing"
        assert all(g["phenotype"] is None for g in result["gene_results"][2:])
        assert "ancestry" not in result and "high_concern_drugs" not in result
        pdf = c.get("/report/" + key + "/pdf")
        text = " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
        text = " ".join(text.split())
        assert result["summary"] in text and result["limitation"] in text
        assert all(g["gene"] in text for g in result["gene_results"])


def test_context_is_independent():
    results = [analyze(BytesIO(sample_text(k).encode())).comparisons for k in SAMPLES]
    assert all(rows == results[0] for rows in results)
    sas = {r.rsid: next(c.frequency for c in r.cohorts if c.id == "SAS") for r in results[0]}
    assert (sas["rs4244285"], sas["rs4986893"], sas["rs1799853"]) == (0.34, 0.004, 0.05)


def test_public_mode():
    with TestClient(create_app()) as c:
        assert not c.get("/upload/samples").json()["uploads_enabled"]
        for path in ("init","finalize","chunk"):
            assert c.post("/upload/" + path).status_code == 404
        assert c.put("/upload/chunk/x/0").status_code == 404
        assert c.get("/report/old").status_code == 404
        r = c.post("/report/medication-check",json={"session_id":"missing",
            "medications":[" CLopidogrel ","Ibuprofen","ibuprofen 50mg","unknown"]})
        assert [item["state"] for item in r.json()["items"]] == [
            "insufficient_evidence", "reference_only", "unsupported", "unsupported"
        ]
        assert c.post("/report/medication-check",json={"session_id":"unknown","medications":["x"]}).status_code == 404


def test_private_retries_ownership_and_cleanup(monkeypatch):
    app = create_app(KEY)
    monkeypatch.setattr(upload, "PART", 600)
    data = sample_text("complete").encode()
    with TestClient(app) as c:
        other = TestClient(app)
        assert c.post("/upload/init",json={"fileSize":1,"totalChunks":1}).status_code == 403
        assert c.post("/upload/init",headers=AUTH,json={"fileSize":upload.MAX_FILE+1,"totalChunks":1}).status_code == 422
        sid = start(c, data)
        path = "/upload/chunk/" + sid + "/"
        assert other.put(path+"0",content=data[:600]).status_code == 404
        assert c.put(path+"88",content=b"x").status_code == 400
        assert c.put(path+"0",content=data[:2]).status_code == 400
        assert c.put(path+"0",content=data[:601]).status_code == 413
        for _ in range(2):
            assert c.put(path+"0",content=data[:600]).json()["received"] == 1
        assert c.put(path+"0",content=b"y"*600).status_code == 409
        assert finish(c,sid).status_code == 400
        for offset in range(600,len(data),600):
            assert c.put(path+str(offset//600),content=data[offset:offset+600]).status_code == 200
        assert finish(c,sid).json() == finish(c,sid).json() == {"session_id":sid,"status":"complete"}
        assert not app.state.jobs[sid].chunks
        assert c.get("/report/"+sid).status_code == 200
        assert c.get("/report/"+sid).headers["cache-control"] == "private, no-store"
        assert other.get("/report/"+sid).status_code == 404
        assert other.get("/report/"+sid+"/pdf").status_code == 404
        assert other.post("/report/medication-check",json={"session_id":sid,"medications":["x"]}).status_code == 404
        assert other.delete("/upload/"+sid).status_code == 404
        assert c.delete("/upload/"+sid).status_code == 200
        assert c.get("/report/"+sid).status_code == 404
        other.close()


def test_failure_and_expiry(monkeypatch):
    app = create_app(KEY)
    with TestClient(app) as c:
        for crash in (False, True):
            if crash:
                def fail(_, **kwargs):
                    raise RuntimeError("private exception")
                monkeypatch.setattr(upload, "analyze", fail)
            sid = start(c,b"bad")
            c.put(f"/upload/chunk/{sid}/0",content=b"bad")
            r = finish(c,sid)
            assert r.status_code == (500 if crash else 422)
            assert "private exception" not in r.text
            assert not app.state.jobs[sid].chunks
            assert app.state.jobs[sid].status == "error"
            assert c.get("/report/"+sid).status_code == 422
            app.state.jobs[sid].expires = time.monotonic() - 1
            assert c.get("/report/"+sid).status_code == 404
            assert sid not in app.state.jobs


@pytest.mark.parametrize("token", ["x", " " * 32, "\u00f1" * 32])
def test_invalid_local_token_is_not_accepted(token):
    with pytest.raises(ValueError):
        create_app(token)


def test_capacity_and_automatic_recovery(monkeypatch):
    app = create_app(KEY)
    monkeypatch.setattr(upload, "CAPACITY", 1)
    with TestClient(app) as c:
        sid = start(c, b"data")
        assert c.post("/upload/init", headers=AUTH, json={"fileSize": 1, "totalChunks": 1}).status_code == 429
        app.state.jobs[sid].expires = 0
        assert start(c, b"new") != sid
        assert sid not in app.state.jobs
