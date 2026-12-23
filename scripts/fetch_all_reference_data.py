"""Optional staging export for source review. Never replace live tables.

Use --task gnomad or --task cpic. No patient observations are accepted.
Review upstream schemas and data licensing before promoting a new snapshot.
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from services.panel import RESEARCH_SITES

QUERY = """
query VariantQuery($variantId: String!, $datasetId: DatasetId!) {
  variant(variantId: $variantId, dataset: $datasetId) {
    variantId
    genome { ac an populations { id ac an } }
    exome { ac an populations { id ac an } }
  }
}"""


def counts(row):
    if not row:
        return None
    ac, an = row["ac"], row["an"]
    if type(ac) is not int or type(an) is not int or not 0 <= ac <= an:
        raise ValueError("Invalid AC/AN")
    return {"ac": ac, "an": an, "frequency": ac / an if an else None}


def extract(variant):
    observations = {}
    for source in ("genome", "exome"):
        group = variant[source]
        if not group:
            observations[source] = None
            continue
        sas = [p for p in group["populations"] if p["id"] == "sas"]
        if len(sas) > 1:
            raise ValueError("Ambiguous SAS counts")
        observations[source] = {"sas": counts(sas[0]) if sas else None, "overall": counts(group)}
    return observations


async def fetch(task, client):
    rows = {}
    if task == "gnomad":
        for key, s in RESEARCH_SITES.items():
            vid = f"{s.chrom}-{s.pos}-{s.ref}-{s.alt}"
            reply = await client.post("https://gnomad.broadinstitute.org/api", json={
                "query": QUERY, "variables": {"variantId": vid, "datasetId": "gnomad_r4"}})
            reply.raise_for_status()
            body = reply.json()
            if body.get("errors"):
                raise ValueError("gnomAD response contains errors")
            data = body["data"]["variant"]
            if data is not None and data["variantId"] != vid:
                raise ValueError("Variant mismatch")
            rows[key] = {"id": vid, "dataset": "gnomad_r4", "counts": extract(data) if data else None}
            await asyncio.sleep(2)
    elif task == "cpic":
        for gene in ("CYP2C19", "CYP2C9"):
            reply = await client.get("https://api.cpicpgx.org/v1/pair", params={"genesymbol": f"eq.{gene}"})
            reply.raise_for_status()
            pairs = reply.json()
            if not pairs or any(r["genesymbol"] != gene for r in pairs):
                raise ValueError("Invalid CPIC pair response")
            rows[gene] = [{"drugid": r["drugid"], "cpiclevel": r["cpiclevel"]} for r in pairs]
    else:
        raise ValueError("Unknown source")
    return {"source": task, "retrieved": datetime.now(timezone.utc).isoformat(), "records": rows}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["cpic","gnomad"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    async with httpx.AsyncClient(timeout=30) as client:
        snapshot = await fetch(args.task, client)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, allow_nan=False)


if __name__ == "__main__":
    asyncio.run(main())
