"""Optional CPIC research client. Isolated from the offline sample reports."""
from datetime import datetime, timedelta, timezone
import json

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from models.pharmgkb_cache import PharmGKBCache

CPIC_BASE = "https://api.cpicpgx.org/v1"
CACHE_TTL_DAYS = 7


def normalize(label):
    return " ".join(label.casefold().replace("_", " ").replace("-", " ").split())


def matches_single_gene(record, gene, phenotype):
    """Reject partial matches and recommendations requiring other inputs."""
    labels = record.get("phenotypes")
    keys = record.get("lookupkey", {})
    if not isinstance(labels, dict) or set(labels) != {gene} or not isinstance(keys, dict):
        return False
    if set(keys) - {gene} or not isinstance(labels[gene], str):
        return False
    return bool(normalize(phenotype)) and normalize(labels[gene]) == normalize(phenotype)


class PharmGKBClient:
    """Use a dedicated database session. Failed lookups propagate as errors."""
    def __init__(self, db):
        self.db = db

    async def _get_cached(self, cache_key, fetch_func):
        row = (await self.db.execute(select(PharmGKBCache).where(
            PharmGKBCache.cache_key == cache_key,
            PharmGKBCache.expires_at > datetime.now(timezone.utc),
        ))).scalar_one_or_none()
        if row is not None:
            return json.loads(row.response_json)
        data = await fetch_func()
        fields = {
            "response_json": json.dumps(data),
            "expires_at": datetime.now(timezone.utc) + timedelta(days=CACHE_TTL_DAYS),
        }
        statement = insert(PharmGKBCache).values(cache_key=cache_key, **fields)
        try:
            await self.db.execute(statement.on_conflict_do_update(index_elements=["cache_key"], set_=fields))
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return data

    async def get_guidelines_for_phenotype(self, gene, phenotype):
        async def fetch():
            async with httpx.AsyncClient(base_url=CPIC_BASE + "/", timeout=15) as client:
                response = await client.get("guideline", params={"genes": 'cs.{"' + gene + '"}'})
                response.raise_for_status()
                results = []
                for guideline in response.json():
                    recs = await client.get("recommendation", params={"guidelineid": f"eq.{guideline['id']}"})
                    recs.raise_for_status()
                    for rec in recs.json():
                        if matches_single_gene(rec, gene, phenotype):
                            results.append({
                                "guideline_id": guideline["id"], "drug_id": rec["drugid"],
                                "classification": rec.get("classification"),
                                "phenotype": rec["phenotypes"][gene],
                                "source_text": rec["drugrecommendation"],
                            })
                return results
        return await self._get_cached(f"research-2:{gene}:{normalize(phenotype)}", fetch)
