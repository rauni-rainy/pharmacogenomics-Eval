"""Offline tests for reference-data synchronization. Zero network calls."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from main import create_app
from services import reference_sync as rs
from services.evidence import BUNDLED
from services.panel import RESEARCH_SITES

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from scripts import sync_references as cli


def _ensembl_payload(rsid, *, alt_counts=None, extra_alleles=(), ref_override=None,
                     strand=1, allele_string=None):
    site = RESEARCH_SITES[rsid]
    ref = ref_override or site.ref
    alleles = list(dict.fromkeys([ref, site.alt, *extra_alleles]))
    pops = []
    for code in rs.COHORTS:
        counts = (alt_counts or {}).get(code, {ref: 90, site.alt: 10})
        if counts is None:
            continue
        total = sum(counts.values())
        for allele, n in counts.items():
            pops.append({
                "population": rs.P3_PREFIX + code,
                "allele": allele,
                "allele_count": n,
                "frequency": n / total,
            })
    return {
        "name": rsid,
        "mappings": [{
            "assembly_name": "GRCh38",
            "seq_region_name": site.chrom,
            "start": site.pos,
            "end": site.pos,
            "strand": strand,
            "allele_string": allele_string or "/".join(alleles),
        }],
        "populations": pops,
    }


def _snapshot(*, release=116, retrieved=None, include_gnomad=False, pair_rows=None, overrides=None):
    variants = {}
    for key in rs.ALL_SITES:
        if overrides and key in overrides:
            variants[key] = overrides[key]
        else:
            variants[key] = rs.parse_ensembl_variant(key, _ensembl_payload(key))
        if include_gnomad:
            vid = rs.gnomad_variant_id(key)
            variants[key]["gnomad"] = {
                "dataset": rs.GNOMAD_DATASET,
                "variant_id": vid,
                "status": "found",
                "genome": {"overall": {"ac": 10, "an": 100}, "sas": {"ac": 2, "an": 20}},
                "exome": None,
            }
    pairs = pair_rows or [
        {"drug": d, "gene": g, "level": "A", "clinpgx_level": "1A",
         "guideline_name": f"{g} and {d}", "guideline_url": "https://www.clinpgx.org/guideline/PA1"}
        for d, g in rs.PAIRS
    ]
    payload = {
        "schema_version": "reference-2",
        "assembly": "GRCh38",
        "dataset": "1000GENOMES:phase_3",
        "ensembl_release": release,
        "gnomad_included": include_gnomad,
        "catalog_release": BUNDLED.release,
        "catalog_digest": BUNDLED.digest,
        "panel_digest": rs.panel_digest(),
        "variants": variants,
        "pairs": pairs,
        "retrieved": (retrieved or datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(timespec="seconds"),
    }
    return rs.Snapshot.model_validate({**payload, "sha256": rs.canonical_digest(payload)})


def test_covers_all_17_research_sites_and_excludes_fixture_only():
    assert len(rs.ALL_SITES) == 17
    assert "rs2844682" not in rs.ALL_SITES
    assert {"rs1801279", "rs1800462", "rs1142345", "rs1800460"} <= set(rs.ALL_SITES)
    snap = _snapshot()
    assert snap.variants["rs1142345"].in_topic_catalog is False
    assert snap.variants["rs4244285"].in_topic_catalog is True


def test_detects_unobserved_alt_allele_like_rs1142345():
    # Mirrors real rs1142345 TPMT*3C: panel expects T>G, 1000G Phase 3 observes T>C only.
    payload = _ensembl_payload(
        "rs1142345",
        extra_alleles=("A", "C"),
        alt_counts={
            "SAS": {"T": 961, "C": 17},
            "EUR": {"T": 977, "C": 29},
            "EAS": {"T": 986, "C": 22},
        },
    )
    row = rs.parse_ensembl_variant("rs1142345", payload)
    assert row["status"] == "alt_not_observed"
    assert all(v is None for v in row["cohorts"].values())
    assert len(row["allele_warnings"]) == 1
    assert "observed alternate allele(s): C" in row["allele_warnings"][0]


def test_ensembl_rejects_strand_allele_and_frequency_errors():
    with pytest.raises(ValueError, match="mapping"):
        rs.parse_ensembl_variant("rs4244285", _ensembl_payload("rs4244285", strand=-1))
    with pytest.raises(ValueError, match="Incompatible alleles"):
        rs.parse_ensembl_variant("rs4244285", _ensembl_payload("rs4244285", ref_override="C"))
    bad = _ensembl_payload("rs4244285")
    bad["populations"][0]["frequency"] = 0.5
    with pytest.raises(ValueError, match="Unreconciled"):
        rs.parse_ensembl_variant("rs4244285", bad)


def test_gnomad_not_found_and_error_handling():
    vid = rs.gnomad_variant_id("rs1142345")
    missing = rs.parse_gnomad_response("rs1142345", {
        "errors": [{"message": "Variant not found"}],
        "data": {"variant": None},
    })
    assert missing == {"dataset": "gnomad_r4", "variant_id": vid, "status": "not_found",
                       "genome": None, "exome": None}
    with pytest.raises(ValueError, match="GraphQL errors"):
        rs.parse_gnomad_response("rs1142345", {"errors": [{"message": "Rate limit"}]})
    found = rs.parse_gnomad_response("rs4244285", {
        "data": {
            "variant": {
                "variantId": rs.gnomad_variant_id("rs4244285"),
                "genome": {"ac": 100, "an": 1000, "populations": [{"id": "sas", "ac": 30, "an": 100}]},
                "exome": None,
            }
        }
    })
    assert found["status"] == "found"
    assert found["genome"]["sas"] == {"ac": 30, "an": 100}
    assert found["exome"] is None


def test_cpic_pair_index_checks_duplicates_and_urls():
    rows = [
        {"genesymbol": g, "drugname": d.upper(), "cpiclevel": "A", "clinpgxlevel": "1A",
         "guidelinename": f"{g} and {d}", "guidelineurl": "https://www.clinpgx.org/guideline/PA1"}
        for d, g in rs.PAIRS
    ]
    parsed = rs.parse_cpic_pairs(rows)
    assert len(parsed) == len(rs.PAIRS)
    assert all(p["level"] == "A" for p in parsed)
    rows.append(rows[0])
    with pytest.raises(ValueError, match="Duplicate CPIC"):
        rs.parse_cpic_pairs(rows)


def test_snapshot_integrity_and_monotonic_updates():
    snap = _snapshot(include_gnomad=True)
    raw = snap.model_dump()
    raw["ensembl_release"] = 115
    with pytest.raises(ValidationError, match="SHA-256"):
        rs.Snapshot.model_validate(raw)

    older = _snapshot(release=115, include_gnomad=True)
    with pytest.raises(ValueError, match="Older Ensembl"):
        rs.validate_update(snap, older)

    # Timezone-aware timestamp comparison catches an earlier UTC instant written in +05:30.
    t_now = datetime.now(timezone.utc) - timedelta(minutes=1)
    t_earlier_ist = (t_now - timedelta(minutes=10)).astimezone(timezone(timedelta(hours=5, minutes=30)))
    s_new = _snapshot(release=116, retrieved=t_now, include_gnomad=True)
    s_old_tz = _snapshot(release=116, retrieved=t_earlier_ist, include_gnomad=True)
    with pytest.raises(ValueError, match="Older retrieval timestamp"):
        rs.validate_update(s_new, s_old_tz)

    # Refuses dropping gnomAD data when updating a gnomAD-enabled snapshot.
    without_gnomad = _snapshot(release=116, retrieved=datetime.now(timezone.utc), include_gnomad=False)
    with pytest.raises(ValueError, match="drop gnomAD"):
        rs.validate_update(s_new, without_gnomad)

    # Refuses losing a previously present cohort count.
    lost_sas = rs.parse_ensembl_variant("rs4244285", _ensembl_payload(
        "rs4244285", alt_counts={"SAS": {"G": 100}, "EUR": {"G": 90, "A": 10}, "EAS": {"G": 80, "A": 20}}
    ))
    s_lost = _snapshot(release=116, retrieved=datetime.now(timezone.utc), overrides={"rs4244285": lost_sas})
    with pytest.raises(ValueError, match="Refusing to lose"):
        rs.validate_update(_snapshot(release=116, retrieved=t_now), s_lost)


def test_save_and_api_endpoint(tmp_path, monkeypatch):
    target = tmp_path / "references.json"
    snap = _snapshot(include_gnomad=True)
    rs.save_snapshot(snap, target)
    assert rs.read_snapshot(target) == snap

    monkeypatch.setattr(rs, "DEFAULT_SNAPSHOT", target)
    with TestClient(create_app()) as c:
        res = c.get("/panel/references")
        assert res.status_code == 200
        body = res.json()
        assert body["available"] is True
        assert body["snapshot"]["sha256"] == snap.sha256

    missing = tmp_path / "absent.json"
    monkeypatch.setattr(rs, "DEFAULT_SNAPSHOT", missing)
    with TestClient(create_app()) as c:
        body = c.get("/panel/references").json()
        assert body["available"] is False
        assert "No local reference snapshot" in body["reason"]


def test_cli_check_uses_out_path_and_strict_alleles(tmp_path, monkeypatch):
    target = tmp_path / "custom.json"
    warned_row = rs.parse_ensembl_variant("rs1142345", _ensembl_payload(
        "rs1142345", extra_alleles=("C",),
        alt_counts={"SAS": {"T": 90, "C": 10}, "EUR": {"T": 90, "C": 10}, "EAS": {"T": 90, "C": 10}},
    ))
    rs.save_snapshot(_snapshot(overrides={"rs1142345": warned_row}), target)
    monkeypatch.setattr(sys, "argv", ["sync_references.py", "--check", "--out", str(target)])
    assert cli.main() == 0
    monkeypatch.setattr(sys, "argv", ["sync_references.py", "--check", "--out", str(target), "--strict-alleles"])
    assert cli.main() == 1


def test_committed_snapshot_is_valid_if_present():
    if rs.DEFAULT_SNAPSHOT.exists():
        snap = rs.read_snapshot(rs.DEFAULT_SNAPSHOT)
        assert snap.catalog_digest == BUNDLED.digest
        assert snap.panel_digest == rs.panel_digest()
        assert len(snap.variants) == len(RESEARCH_SITES)
