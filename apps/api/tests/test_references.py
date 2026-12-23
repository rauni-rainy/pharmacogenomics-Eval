"""Use synthetic responses only. Never access the developer's DB or network."""
import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from data.pgx_variants_seed import records, seed_pgx_variants
from models.pgx_variant import PgxVariant
from models.pharmgkb_cache import PharmGKBCache
from services.pharmgkb_client import PharmGKBClient, matches_single_gene
from services.analysis_pipeline import demo_report
from services.samples import SAMPLES, sample_text
from scripts.fetch_all_reference_data import extract
from scripts.validate_against_pharmcat import compare, normalize_phenotype


def test_manifest():
    metadata = json.loads((ROOT / "apps/api/data/sample_vcfs/sample_metadata.json").read_text())
    assert {v["sample_key"] for v in metadata["samples"]} == set(SAMPLES)
    for item in metadata["samples"]:
        report = demo_report(item["sample_key"])
        assert report.version == metadata["panel_version"]
        assert item["observed"] == report.observed
        assert {g.gene:g.diplotype for g in report.gene_results[:2]} == item["patterns"]


def test_unverified_coordinate_is_excluded_from_research():
    from services.panel import RESEARCH_SITES
    assert "rs2844682" not in RESEARCH_SITES
    assert {r["rsid"] for r in records()} == set(RESEARCH_SITES)
    assert len(records()) == 17
    with pytest.raises(ValueError):
        records("HLA-B")


def test_source_counts_are_not_mixed():
    counts = extract({"genome":{"ac":10, "an":100, "populations":[
        {"id":"XX","ac":1,"an":30}, {"id":"mid","ac":5,"an":20}, {"id":"sas","ac":2,"an":10},
    ]}, "exome":{"ac":1, "an":40, "populations":[]}})
    assert counts["genome"]["overall"]["frequency"] == 0.10
    assert counts["genome"]["sas"]["frequency"] == 0.20
    assert counts["exome"]["sas"] is None
    assert counts["exome"]["overall"]["frequency"] == 0.025


@pytest.mark.parametrize("description,expected", [
    ("rapid metabolizer", True), ("ultrarapid metabolizer",False), ("intermediate",False),
])
def test_exact_match(description,expected):
    record = {"phenotypes":{"CYP2C19":description}}
    assert matches_single_gene(record,"CYP2C19","rapid_metabolizer") is expected
    record["lookupkey"] = {"another":"condition"}
    assert not matches_single_gene(record,"CYP2C19","rapid_metabolizer")
    assert not matches_single_gene({"phenotypes":{"HLA-B":"non-carrier"}},"HLA-B","carrier")


def test_external_manifest_safeguards():
    assert normalize_phenotype("non-carrier") != normalize_phenotype("carrier")
    with pytest.raises(ValueError):
        compare({"pharmcat_version":"test", "cases":[]})
    # Deliberately synthetic comparator, not PharmCAT validation.
    case = {"sample":"complete", "phenotypes":{"CYP2C19":"intermediate metabolizer","CYP2C9":"poor metabolizer"},
            "sha256":hashlib.sha256(sample_text("complete").encode()).hexdigest()}
    manifest = {"pharmcat_version":"test","cases":[case]}
    assert [r["state"] for r in compare(manifest)] == ["match","disagreement"]
    case["phenotypes"]["CYP2C9"] = ""
    with pytest.raises(ValueError, match="explicit null"):
        compare(manifest)
    case["phenotypes"]["CYP2C9"] = None
    assert [r["state"] for r in compare(manifest)] == ["match", "disagreement"]
    case["sha256"] = "wrong"
    with pytest.raises(ValueError):
        compare(manifest)


class Adapter:
    """In-memory database contract tests, not a substitute for Postgres CI."""
    def __init__(self, db):
        self.db = db

    def begin(self):
        class Context:
            async def __aenter__(inner):
                self.db.begin()

            async def __aexit__(inner, typ, value, tb):
                self.db.rollback() if typ else self.db.commit()
        return Context()

    async def execute(self, stmt):
        return self.db.execute(stmt)

    async def commit(self):
        self.db.commit()

    async def rollback(self):
        self.db.rollback()


def test_expired_cache_upsert():
    engine = create_engine("sqlite://")
    PharmGKBCache.__table__.create(engine)
    with Session(engine) as db:
        db.add(PharmGKBCache(cache_key="test", response_json="[]",
                             expires_at=datetime.now(timezone.utc)-timedelta(days=1)))
        db.commit()
        client = PharmGKBClient(Adapter(db))
        fetch = AsyncMock(return_value=[{"drug_id":"example"}])
        for _ in range(2):
            assert asyncio.run(client._get_cached("test",fetch)) == [{"drug_id":"example"}]
        fetch.assert_awaited_once()
        assert len(db.scalars(select(PharmGKBCache)).all()) == 1


def test_scoped_seed_preserves_other_genes_and_conflicts_rollback():
    engine = create_engine("sqlite://")
    PgxVariant.__table__.create(engine)
    with Session(engine) as db:
        db.add(PgxVariant(**records("CYP2C9")[0]))
        db.commit()
        assert asyncio.run(seed_pgx_variants(Adapter(db),"CYP2C19")) == 3
        assert asyncio.run(seed_pgx_variants(Adapter(db),"CYP2C19")) == 3
        assert len(db.scalars(select(PgxVariant)).all()) == 4
        row = db.scalar(select(PgxVariant).where(PgxVariant.gene=="CYP2C9"))
        row.position = 1
        db.commit()
        with pytest.raises(ValueError,match="conflict"):
            asyncio.run(seed_pgx_variants(Adapter(db),"CYP2C9"))
        assert len(db.scalars(select(PgxVariant)).all()) == 4
