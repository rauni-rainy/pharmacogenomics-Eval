"""Refresh public annotations for the curated catalog, never for submitted IDs."""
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

ENSEMBL = "https://rest.ensembl.org/variation/human/"
CPIC = "https://api.cpicpgx.org/v1/pair_view"
PREFIX = "1000GENOMES:phase_3:"
COHORTS = {"SAS": "South Asian", "EUR": "European", "EAS": "East Asian"}
SITES = sorted({rsid for topic in BUNDLED.topics for rsid in topic.markers})
PAIRS = sorted({(topic.drug, gene) for topic in BUNDLED.topics for gene in topic.genes})
DEFAULT = Path(__file__).resolve().parents[1] / "data" / "references.json"


def digest(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class Counts(Record):
    ac: NonNegativeInt
    an: PositiveInt

    @model_validator(mode="after")
    def bounds(self):
        if self.ac > self.an:
            raise ValueError("Allele count exceeds denominator")
        return self


class Variant(Record):
    coordinate: str
    cohorts: dict[str, Counts | None]


class Pair(Record):
    drug: str
    gene: str
    level: str | None = Field(max_length=12, pattern=r"^[A-Za-z0-9 /.-]+$")


class Snapshot(Record):
    schema_version: Literal["reference-1"]
    assembly: Literal["GRCh38"]
    dataset: Literal["1000GENOMES:phase_3"]
    ensembl_release: PositiveInt
    catalog_digest: str
    variants: dict[str, Variant]
    pairs: list[Pair]
    retrieved: str
    sha256: str

    @model_validator(mode="after")
    def verify(self):
        when = datetime.fromisoformat(self.retrieved)
        if when.tzinfo is None or when > datetime.now(timezone.utc):
            raise ValueError("Invalid retrieval timestamp")
        if self.catalog_digest != BUNDLED.digest or sorted(self.variants) != SITES:
            raise ValueError("Snapshot does not match this catalog")
        if [(p.drug, p.gene) for p in self.pairs] != PAIRS or not any(p.level for p in self.pairs):
            raise ValueError("Incomplete CPIC pair index")
        for key, row in self.variants.items():
            if row.coordinate != coordinate(key) or set(row.cohorts) != set(COHORTS):
                raise ValueError(f"{key} has different coordinates or cohorts")
            if not any(row.cohorts.values()):
                raise ValueError(f"No usable Phase 3 rows for {key}")
        if self.sha256 != digest(self.model_dump(exclude={"sha256"})):
            raise ValueError("Reference checksum mismatch")
        return self


def coordinate(key):
    s = RESEARCH_SITES[key]
    return f"{s.chrom}:{s.pos}:{s.ref}>{s.alt}"


def variant(key, payload):
    site = RESEARCH_SITES[key]
    if payload["name"] != key:
        raise ValueError(f"Ensembl returned a different ID for {key}")
    mappings = [m for m in payload["mappings"] if m["assembly_name"] == "GRCh38"
                and m["seq_region_name"] == site.chrom and m["start"] == m["end"] == site.pos
                and m["strand"] == 1]
    if len(mappings) != 1:
        raise ValueError(f"Unverified GRCh38 mapping for {key}")
    alleles = mappings[0]["allele_string"].split("/")
    if alleles[0] != site.ref or site.alt not in alleles[1:]:
        raise ValueError(f"Incompatible alleles for {key}")
    cohorts = {}
    for code in COHORTS:
        group = [r for r in payload["populations"] if r["population"] == PREFIX + code]
        if not group:
            cohorts[code] = None
            continue
        counts = {}
        for r in group:
            allele, n = r["allele"], r["allele_count"]
            if (allele not in alleles or allele in counts or type(n) is not int or n < 0):
                raise ValueError(f"Invalid allele rows for {key} {code}")
            counts[allele] = n
        total = sum(counts.values())
        if total <= 0 or any(type(r["frequency"]) not in (int, float)
                             or not 0 <= r["frequency"] <= 1 or not math.isclose(
                                 counts[r["allele"]] / total, r["frequency"], abs_tol=0.0001)
                             for r in group):
            raise ValueError(f"Unreconciled frequencies for {key} {code}")
        # An absent alternate allele record is not evidence for a zero frequency.
        cohorts[code] = (dict(ac=counts[site.alt], an=total) if site.alt in counts else None)
    return dict(coordinate=coordinate(key), cohorts=cohorts)


def pair_index(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty CPIC pair view")
    out = []
    for drug, gene in PAIRS:
        matching = [row for row in rows if row["genesymbol"] == gene
                    and row["drugname"].casefold() == drug.casefold()]
        if len(matching) > 1:
            raise ValueError(f"Duplicate CPIC rows for {drug} / {gene}")
        level = matching[0]["cpiclevel"] if matching else None
        out.append(dict(drug=drug, gene=gene, level=level))
    return out


async def get_json(client, url, params=None):
    for attempt in range(3):
        try:
            reply = await client.get(url, params=params)
            if reply.status_code not in {429, 500, 502, 503, 504} or attempt == 2:
                reply.raise_for_status()
                if len(reply.content) > 8_000_000:
                    raise ValueError("Oversized upstream response")
                return reply.json()
            retry = reply.headers.get("Retry-After", "")
        except httpx.TransportError:
            if attempt == 2:
                raise
            retry = ""
        await asyncio.sleep(min(60, int(retry)) if retry.isdecimal() else 2 ** attempt)


async def fetch(client):
    info_url = "https://rest.ensembl.org/info/data"
    start = await get_json(client, info_url)
    release, = start["releases"]
    genes = ",".join(sorted({gene for _, gene in PAIRS}))
    rows = await get_json(client, CPIC, {"genesymbol": f"in.({genes})",
                                        "select": "genesymbol,drugname,cpiclevel"})
    pairs = pair_index(rows)
    variants = {}
    for key in SITES:
        await asyncio.sleep(.25)
        payload = await get_json(client, ENSEMBL + key, {"pops": 1})
        variants[key] = variant(key, payload)
    if (await get_json(client, info_url))["releases"] != [release]:
        raise ValueError("Ensembl release changed mid-refresh")
    result = dict(schema_version="reference-1", assembly="GRCh38", dataset="1000GENOMES:phase_3",
                  ensembl_release=release, catalog_digest=BUNDLED.digest, pairs=pairs,
                  variants=variants, retrieved=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return Snapshot.model_validate({**result, "sha256": digest(result)})


async def download():
    async with httpx.AsyncClient(headers={"Accept":"application/json", "Content-Type":"application/json",
                                           "User-Agent":"Prakriti-Research/1.0"},
                                 timeout=25, follow_redirects=False) as client:
        return await asyncio.wait_for(fetch(client), timeout=240)


def read_snapshot(path=DEFAULT):
    return Snapshot.model_validate_json(path.read_bytes())


def validate_update(previous, new):
    if new.ensembl_release < previous.ensembl_release or new.retrieved < previous.retrieved:
        raise ValueError("Older snapshot cannot replace newer data")
    for key, row in previous.variants.items():
        for code, old in row.cohorts.items():
            if old and new.variants[key].cohorts[code] is None:
                raise ValueError(f"Refusing to lose {key} {code}")
    for old, current in zip(previous.pairs, new.pairs, strict=True):
        if old.level and not current.level:
            raise ValueError(f"Refusing to lose {old.drug} / {old.gene}")


def save(snapshot, path):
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
