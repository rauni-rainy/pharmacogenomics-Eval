"""Synchronize public reference annotations for curated panel sites only.

Never sends user-submitted identifiers, genotypes, or sample files to any API.
Published literature tables in data/evidence.json remain immutable and separate
from live-synced database snapshots written to data/references.json.
"""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import tempfile
from typing import Literal

import httpx
from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from services.evidence import BUNDLED, Record
from services.panel import RESEARCH_SITES

ENSEMBL_BASE = "https://rest.ensembl.org"
ENSEMBL_INFO = f"{ENSEMBL_BASE}/info/data"
ENSEMBL_VAR = f"{ENSEMBL_BASE}/variation/human/"
CPIC_PAIR_VIEW = "https://api.cpicpgx.org/v1/pair_view"
GNOMAD_API = "https://gnomad.broadinstitute.org/api"
GNOMAD_DATASET = "gnomad_r4"
P3_PREFIX = "1000GENOMES:phase_3:"
COHORTS = {"SAS": "South Asian", "EUR": "European", "EAS": "East Asian"}

TOPIC_SITES = frozenset(rsid for topic in BUNDLED.topics for rsid in topic.markers)
ALL_SITES = sorted(RESEARCH_SITES)
PAIRS = sorted({(topic.drug, gene) for topic in BUNDLED.topics for gene in topic.genes})
DEFAULT_SNAPSHOT = Path(__file__).resolve().parents[1] / "data" / "references.json"
MAX_RESPONSE_BYTES = 8_000_000

GNOMAD_QUERY = """
query VariantQuery($variantId: String!, $datasetId: DatasetId!) {
  variant(variantId: $variantId, dataset: $datasetId) {
    variantId
    genome { ac an populations { id ac an } }
    exome { ac an populations { id ac an } }
  }
}"""


def canonical_digest(data) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def coordinate(rsid: str) -> str:
    site = RESEARCH_SITES[rsid]
    return f"{site.chrom}:{site.pos}:{site.ref}>{site.alt}"


def gnomad_variant_id(rsid: str) -> str:
    site = RESEARCH_SITES[rsid]
    return f"{site.chrom}-{site.pos}-{site.ref}-{site.alt}"


def panel_digest() -> str:
    return canonical_digest({
        k: {
            "gene": s.gene, "chrom": s.chrom, "pos": s.pos,
            "ref": s.ref, "alt": s.alt,
        }
        for k, s in sorted(RESEARCH_SITES.items())
    })


class Counts(Record):
    ac: NonNegativeInt
    an: PositiveInt

    @model_validator(mode="after")
    def check_bounds(self):
        if self.ac > self.an:
            raise ValueError("Allele count exceeds denominator")
        return self


class GnomadSubset(Record):
    overall: Counts
    sas: Counts | None


class GnomadRecord(Record):
    dataset: Literal["gnomad_r4"]
    variant_id: str
    status: Literal["found", "not_found"]
    genome: GnomadSubset | None = None
    exome: GnomadSubset | None = None

    @model_validator(mode="after")
    def check_status(self):
        if self.status == "not_found" and (self.genome is not None or self.exome is not None):
            raise ValueError("not_found gnomAD record cannot include counts")
        return self


class VariantRef(Record):
    gene: str
    coordinate: str
    in_topic_catalog: bool
    status: Literal["verified", "alt_not_observed"]
    ensembl_alleles: list[str] = Field(min_length=2)
    cohorts: dict[str, Counts | None]
    gnomad: GnomadRecord | None = None
    allele_warnings: list[str] = Field(default_factory=list)


class PairRef(Record):
    drug: str
    gene: str
    level: str | None = Field(default=None, max_length=12, pattern=r"^[A-Za-z0-9 /.-]+$")
    clinpgx_level: str | None = Field(default=None, max_length=12, pattern=r"^[A-Za-z0-9 /.-]+$")
    guideline_name: str | None = Field(default=None, max_length=200)
    guideline_url: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_url(self):
        if self.guideline_url is not None and not self.guideline_url.startswith("https://"):
            raise ValueError("CPIC guideline URL must use https://")
        return self


class Snapshot(Record):
    schema_version: Literal["reference-2"]
    assembly: Literal["GRCh38"]
    dataset: Literal["1000GENOMES:phase_3"]
    ensembl_release: PositiveInt
    gnomad_included: bool
    catalog_release: str
    catalog_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    panel_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    variants: dict[str, VariantRef]
    pairs: list[PairRef]
    retrieved: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def verify_integrity(self):
        when = datetime.fromisoformat(self.retrieved)
        if when.tzinfo is None or when > datetime.now(timezone.utc):
            raise ValueError("Invalid retrieval timestamp")
        if self.catalog_digest != BUNDLED.digest:
            raise ValueError("Snapshot catalog digest does not match bundled evidence")
        if self.panel_digest != panel_digest():
            raise ValueError("Snapshot panel digest does not match RESEARCH_SITES")
        if sorted(self.variants) != ALL_SITES:
            raise ValueError("Snapshot variants do not cover every RESEARCH_SITES marker")
        if [(p.drug, p.gene) for p in self.pairs] != PAIRS or not any(p.level for p in self.pairs):
            raise ValueError("Incomplete CPIC pair index")
        for key, row in self.variants.items():
            site = RESEARCH_SITES[key]
            if (row.gene != site.gene or row.coordinate != coordinate(key)
                    or row.in_topic_catalog != (key in TOPIC_SITES)):
                raise ValueError(f"{key} metadata does not match local panel/catalog")
            if set(row.cohorts) != set(COHORTS):
                raise ValueError(f"{key} has unexpected cohort keys")
            if row.status == "verified" and not any(row.cohorts.values()):
                raise ValueError(f"{key} marked verified without Phase 3 counts")
            if row.status == "alt_not_observed" and not row.allele_warnings:
                raise ValueError(f"{key} marked alt_not_observed without an explicit warning")
            if self.gnomad_included and row.gnomad is None:
                raise ValueError(f"{key} is missing gnomAD data in a gnomAD-enabled snapshot")
            if not self.gnomad_included and row.gnomad is not None:
                raise ValueError(f"{key} includes unexpected gnomAD data")
        if self.sha256 != canonical_digest(self.model_dump(exclude={"sha256"})):
            raise ValueError("Reference snapshot SHA-256 mismatch")
        return self

    @property
    def warning_count(self) -> int:
        return sum(len(row.allele_warnings) for row in self.variants.values())


def parse_ensembl_variant(rsid: str, payload: dict) -> dict:
    """Validate GRCh38 mapping, alleles, and exact 1000G Phase 3 counts."""
    site = RESEARCH_SITES[rsid]
    if payload.get("name") != rsid:
        raise ValueError(f"Ensembl returned a different ID for {rsid}")
    mappings = [
        m for m in payload.get("mappings", [])
        if (m.get("assembly_name") == "GRCh38"
            and m.get("seq_region_name") == site.chrom
            and m.get("start") == m.get("end") == site.pos
            and m.get("strand") == 1)
    ]
    if len(mappings) != 1:
        raise ValueError(f"Unverified GRCh38 forward-strand mapping for {rsid}")
    alleles = mappings[0]["allele_string"].split("/")
    if len(alleles) < 2 or alleles[0] != site.ref or site.alt not in alleles[1:]:
        raise ValueError(f"Incompatible alleles for {rsid}: expected {site.ref}>{site.alt}, got {alleles}")
    cohorts: dict[str, dict | None] = {}
    other_observed_alts: set[str] = set()
    for code in COHORTS:
        group = [r for r in payload.get("populations", []) if r.get("population") == P3_PREFIX + code]
        if not group:
            cohorts[code] = None
            continue
        counts: dict[str, int] = {}
        for row in group:
            allele, n = row.get("allele"), row.get("allele_count")
            if allele not in alleles or allele in counts or type(n) is not int or n < 0:
                raise ValueError(f"Invalid allele rows for {rsid} {code}")
            counts[allele] = n
        total = sum(counts.values())
        if total <= 0 or any(
            type(row.get("frequency")) not in (int, float)
            or not 0 <= row["frequency"] <= 1
            or not math.isclose(counts[row["allele"]] / total, row["frequency"], abs_tol=0.0001)
            for row in group
        ):
            raise ValueError(f"Unreconciled 1000G Phase 3 frequencies for {rsid} {code}")
        for allele, n in counts.items():
            if allele != site.ref and allele != site.alt and n > 0:
                other_observed_alts.add(allele)
        # An absent alternate allele record is never silently converted to zero.
        cohorts[code] = (
            {"ac": counts[site.alt], "an": total}
            if site.alt in counts else None
        )
    warnings: list[str] = []
    has_alt_obs = any(c is not None and c["ac"] > 0 for c in cohorts.values())
    if not has_alt_obs:
        detail = (
            f"; observed alternate allele(s): {', '.join(sorted(other_observed_alts))}"
            if other_observed_alts else ""
        )
        warnings.append(
            f"Configured alt {site.alt} was not observed in 1000G Phase 3 SAS/EUR/EAS{detail}"
        )
    return {
        "gene": site.gene,
        "coordinate": coordinate(rsid),
        "in_topic_catalog": rsid in TOPIC_SITES,
        "status": "verified" if has_alt_obs else "alt_not_observed",
        "ensembl_alleles": alleles,
        "cohorts": cohorts,
        "gnomad": None,
        "allele_warnings": warnings,
    }


def _gnomad_counts(row: dict | None) -> dict | None:
    if row is None:
        return None
    ac, an = row.get("ac"), row.get("an")
    if type(ac) is not int or type(an) is not int or an <= 0 or not 0 <= ac <= an:
        raise ValueError("Invalid gnomAD AC/AN counts")
    return {"ac": ac, "an": an}


def parse_gnomad_response(rsid: str, body: dict) -> dict:
    """Parse one gnomAD v4 GraphQL response, separating genome and exome counts."""
    vid = gnomad_variant_id(rsid)
    errors = body.get("errors")
    data = (body.get("data") or {}).get("variant")
    if errors:
        # gnomAD returns an error entry with "Variant not found" when data.variant is null.
        only_not_found = (
            data is None
            and all(isinstance(e, dict) and e.get("message") == "Variant not found" for e in errors)
        )
        if only_not_found:
            return {"dataset": GNOMAD_DATASET, "variant_id": vid, "status": "not_found",
                    "genome": None, "exome": None}
        raise ValueError(f"gnomAD returned GraphQL errors for {vid}")
    if data is None:
        return {"dataset": GNOMAD_DATASET, "variant_id": vid, "status": "not_found",
                "genome": None, "exome": None}
    if data.get("variantId") != vid:
        raise ValueError(f"gnomAD variantId mismatch for {vid}: got {data.get('variantId')}")
    subsets: dict[str, dict | None] = {}
    for source in ("genome", "exome"):
        block = data.get(source)
        if not block:
            subsets[source] = None
            continue
        sas = [p for p in block.get("populations", []) if p.get("id") == "sas"]
        if len(sas) > 1:
            raise ValueError(f"Ambiguous gnomAD {source} SAS counts for {vid}")
        overall = _gnomad_counts(block)
        if overall is None:
            raise ValueError(f"Missing gnomAD {source} overall counts for {vid}")
        subsets[source] = {
            "overall": overall,
            "sas": _gnomad_counts(sas[0]) if sas else None,
        }
    return {
        "dataset": GNOMAD_DATASET,
        "variant_id": vid,
        "status": "found",
        "genome": subsets["genome"],
        "exome": subsets["exome"],
    }


def parse_cpic_pairs(rows: list[dict]) -> list[dict]:
    """Reconcile exact (drug, gene) entries from CPIC pair_view."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty CPIC pair view response")
    out = []
    for drug, gene in PAIRS:
        matching = [
            row for row in rows
            if row.get("genesymbol") == gene
            and isinstance(row.get("drugname"), str)
            and row["drugname"].casefold() == drug.casefold()
        ]
        if len(matching) > 1:
            raise ValueError(f"Duplicate CPIC rows for {drug} / {gene}")
        if matching:
            row = matching[0]
            url = row.get("guidelineurl")
            out.append({
                "drug": drug,
                "gene": gene,
                "level": row.get("cpiclevel"),
                "clinpgx_level": row.get("clinpgxlevel"),
                "guideline_name": row.get("guidelinename"),
                "guideline_url": url if isinstance(url, str) and url.startswith("https://") else None,
            })
        else:
            out.append({"drug": drug, "gene": gene, "level": None,
                        "clinpgx_level": None, "guideline_name": None, "guideline_url": None})
    return out


async def _request_json(client: httpx.AsyncClient, method: str, url: str,
                        *, params=None, json_body=None) -> dict | list:
    for attempt in range(3):
        try:
            reply = await client.request(method, url, params=params, json=json_body)
            if reply.status_code not in {429, 500, 502, 503, 504} or attempt == 2:
                reply.raise_for_status()
                if len(reply.content) > MAX_RESPONSE_BYTES:
                    raise ValueError(f"Oversized upstream response from {url}")
                return reply.json()
            retry = reply.headers.get("Retry-After", "")
        except httpx.TransportError:
            if attempt == 2:
                raise
            retry = ""
        await asyncio.sleep(min(60, int(retry)) if retry.isdecimal() else 2 ** attempt)
    raise RuntimeError("Unreachable retry state")


async def fetch(client: httpx.AsyncClient, *, include_gnomad: bool = True,
                ensembl_delay: float = 0.25, gnomad_delay: float = 0.5) -> Snapshot:
    start = await _request_json(client, "GET", ENSEMBL_INFO)
    release, = start["releases"]
    genes = ",".join(sorted({gene for _, gene in PAIRS}))
    cpic_rows = await _request_json(
        client, "GET", CPIC_PAIR_VIEW,
        params={
            "genesymbol": f"in.({genes})",
            "select": "genesymbol,drugname,cpiclevel,clinpgxlevel,guidelinename,guidelineurl",
        },
    )
    pairs = parse_cpic_pairs(cpic_rows)
    variants: dict[str, dict] = {}
    for key in ALL_SITES:
        if ensembl_delay > 0:
            await asyncio.sleep(ensembl_delay)
        payload = await _request_json(client, "GET", ENSEMBL_VAR + key, params={"pops": 1})
        record = parse_ensembl_variant(key, payload)
        if include_gnomad:
            if gnomad_delay > 0:
                await asyncio.sleep(gnomad_delay)
            body = await _request_json(
                client, "POST", GNOMAD_API,
                json_body={
                    "query": GNOMAD_QUERY,
                    "variables": {"variantId": gnomad_variant_id(key), "datasetId": GNOMAD_DATASET},
                },
            )
            gnomad = parse_gnomad_response(key, body)
            record["gnomad"] = gnomad
            if gnomad["status"] == "not_found":
                record["allele_warnings"].append(
                    f"gnomAD v4 returned Variant not found for {gnomad['variant_id']}"
                )
        variants[key] = record
    end = await _request_json(client, "GET", ENSEMBL_INFO)
    if end["releases"] != [release]:
        raise ValueError("Ensembl release changed mid-refresh")
    payload = {
        "schema_version": "reference-2",
        "assembly": "GRCh38",
        "dataset": "1000GENOMES:phase_3",
        "ensembl_release": release,
        "gnomad_included": include_gnomad,
        "catalog_release": BUNDLED.release,
        "catalog_digest": BUNDLED.digest,
        "panel_digest": panel_digest(),
        "variants": variants,
        "pairs": pairs,
        "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return Snapshot.model_validate({**payload, "sha256": canonical_digest(payload)})


async def download(*, include_gnomad: bool = True) -> Snapshot:
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Prakriti-Research/1.0",
    }
    async with httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=False) as client:
        return await asyncio.wait_for(fetch(client, include_gnomad=include_gnomad), timeout=300)


def read_snapshot(path: Path = DEFAULT_SNAPSHOT) -> Snapshot:
    return Snapshot.model_validate_json(path.read_bytes())


def diff_snapshots(previous: Snapshot, current: Snapshot) -> dict:
    prev_pairs = {(p.drug, p.gene): p for p in previous.pairs}
    curr_pairs = {(p.drug, p.gene): p for p in current.pairs}
    changed_variants = sorted(
        key for key in set(previous.variants) & set(current.variants)
        if previous.variants[key] != current.variants[key]
    )
    changed_pairs = sorted(
        pair for pair in set(prev_pairs) & set(curr_pairs)
        if prev_pairs[pair] != curr_pairs[pair]
    )
    return {
        "ensembl_release_changed": previous.ensembl_release != current.ensembl_release,
        "added_variants": sorted(set(current.variants) - set(previous.variants)),
        "removed_variants": sorted(set(previous.variants) - set(current.variants)),
        "changed_variants": changed_variants,
        "added_pairs": sorted(set(curr_pairs) - set(prev_pairs)),
        "removed_pairs": sorted(set(prev_pairs) - set(curr_pairs)),
        "changed_pairs": changed_pairs,
    }


def validate_update(previous: Snapshot, current: Snapshot) -> None:
    if current.ensembl_release < previous.ensembl_release:
        raise ValueError("Older Ensembl release cannot replace newer data")
    if datetime.fromisoformat(current.retrieved) < datetime.fromisoformat(previous.retrieved):
        raise ValueError("Older retrieval timestamp cannot replace newer data")
    if previous.gnomad_included and not current.gnomad_included:
        raise ValueError("Refusing to drop gnomAD counts from an existing gnomAD-enabled snapshot")
    for key in set(previous.variants) & set(current.variants):
        old_row, new_row = previous.variants[key], current.variants[key]
        for code, old_counts in old_row.cohorts.items():
            if old_counts is not None and new_row.cohorts.get(code) is None:
                raise ValueError(f"Refusing to lose 1000G Phase 3 {key} {code}")
        if (old_row.gnomad and old_row.gnomad.status == "found"
                and new_row.gnomad and new_row.gnomad.status == "not_found"):
            raise ValueError(f"Refusing to lose gnomAD record for {key}")
    prev_pairs = {(p.drug, p.gene): p for p in previous.pairs}
    curr_pairs = {(p.drug, p.gene): p for p in current.pairs}
    for pair in set(prev_pairs) & set(curr_pairs):
        if prev_pairs[pair].level and not curr_pairs[pair].level:
            raise ValueError(f"Refusing to lose CPIC level for {pair[0]} / {pair[1]}")


def save_snapshot(snapshot: Snapshot, path: Path = DEFAULT_SNAPSHOT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        validate_update(read_snapshot(path), snapshot)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(snapshot.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
        read_snapshot(temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def load_available_snapshot(path: Path = DEFAULT_SNAPSHOT) -> dict:
    """Offline read helper for the API. Never accesses the network or fabricates rows."""
    if not path.exists():
        return {"available": False, "reason": "No local reference snapshot found. Run scripts/sync_references.py."}
    try:
        snapshot = read_snapshot(path)
    except Exception as exc:
        return {"available": False, "reason": f"Local reference snapshot failed validation: {exc}"}
    return {"available": True, "snapshot": snapshot.model_dump()}
