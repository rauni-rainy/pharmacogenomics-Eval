import httpx
import asyncio
import json
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.pharmgkb_cache import PharmGKBCache

CPIC_BASE = "https://api.cpicpgx.org/v1"
CACHE_TTL_DAYS = 7  # cache responses for 7 days

@dataclass
class GuidelineRecommendation:
    drug_name: str
    drug_class: str
    recommendation_text: str
    cpic_level: str          # "A", "B", "C", "D"
    evidence_source: str     # "CPIC", "DPWG", "FDA"
    severity: str            # "high", "moderate", "low" 
    actionability_india: int # 1–5 score

class PharmGKBError(Exception):
    pass

class PharmGKBClient:
    """
    Now using CPIC API directly to bypass ClinPGx instability.
    Implements:
    - PostgreSQL-backed response cache (7-day TTL)
    - Fallback to locally downloaded data if API unreachable
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        
    async def _get_cached(self, cache_key: str, fetch_func) -> dict:
        """Get from cache or fetch and cache."""
        cached = await self.db.execute(
            select(PharmGKBCache).where(
                PharmGKBCache.cache_key == cache_key,
                PharmGKBCache.expires_at > datetime.now(timezone.utc)
            )
        )
        row = cached.scalar_one_or_none()
        if row:
            return json.loads(row.response_json)
        
        data = await fetch_func()
        
        self.db.add(PharmGKBCache(
            cache_key=cache_key,
            response_json=json.dumps(data),
            expires_at=datetime.now(timezone.utc) + timedelta(days=CACHE_TTL_DAYS)
        ))
        await self.db.commit()
        return data

    async def get_guidelines_for_phenotype(
        self, 
        gene: str, 
        phenotype: str
    ) -> list[GuidelineRecommendation]:
        
        phenotype_aliases = {
            "poor_metabolizer":         ["poor metabolizer", "pm", "poor"],
            "intermediate_metabolizer": ["intermediate metabolizer", "im", "intermediate"],
            "normal_metabolizer":       ["normal metabolizer", "nm", "normal", "extensive metabolizer", "extensive"],
            "rapid_metabolizer":        ["rapid metabolizer", "rm", "rapid"],
            "ultra_rapid_metabolizer":  ["ultra-rapid metabolizer", "um", "ultrarapid", "ultra rapid"],
            "slow_acetylator":          ["slow acetylator", "slow"],
            "intermediate_acetylator":  ["intermediate acetylator", "intermediate"],
            "rapid_acetylator":         ["rapid acetylator", "fast acetylator", "fast"],
            "hla_b_1502_carrier":       ["carrier", "positive", "*15:02 positive", "positive for *15:02"],
            "hla_b_1502_non_carrier":   ["non-carrier", "negative", "*15:02 negative", "negative for *15:02"],
        }
        safe_pheno = phenotype.lower().replace(" ", "_").replace("-", "_")
        aliases = phenotype_aliases.get(safe_pheno, [phenotype.lower()])

        async def fetch_cpic():
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    r1 = await client.get(f"{CPIC_BASE}/guideline", params={"genes": f"cs.{{\"{gene}\"}}"})
                    r1.raise_for_status()
                    guidelines = r1.json()
                    
                    all_recs = []
                    drug_cache = {}
                    for g in guidelines:
                        gid = g["id"]
                        r2 = await client.get(f"{CPIC_BASE}/recommendation", params={"guidelineid": f"eq.{gid}"})
                        if r2.status_code == 200:
                            recs = r2.json()
                            for rec in recs:
                                phens = rec.get("phenotypes", {})
                                lookups = rec.get("lookupkey", {})
                                gene_pheno = phens.get(gene, "").lower()
                                gene_lookup = lookups.get(gene, "").lower()
                                combined_target = gene_pheno + " " + gene_lookup
                                
                                # Strip out extra context from our callers (e.g. "Decreased Function (Moderate Myopathy Risk)" -> "Decreased Function")
                                base_phenotype = phenotype.lower().split("(")[0].strip()
                                no_gene_phenotype = base_phenotype.replace(gene.lower(), "").strip()
                                extra_aliases = [
                                    base_phenotype,
                                    base_phenotype.replace("_", " "),
                                    base_phenotype.replace("carrier", "positive"),
                                    no_gene_phenotype,
                                    no_gene_phenotype.replace("carrier", "positive"),
                                ]
                                
                                if any(a in combined_target for a in aliases + extra_aliases):
                                    drug_id = rec.get("drugid")
                                    if drug_id and drug_id not in drug_cache:
                                        r3 = await client.get(f"{CPIC_BASE}/drug", params={"drugid": f"eq.{drug_id}"})
                                        if r3.status_code == 200 and r3.json():
                                            drug_cache[drug_id] = r3.json()[0].get("name", "Unknown").title()
                                        else:
                                            drug_cache[drug_id] = "Unknown"
                                    
                                    rec["_resolved_drug_name"] = drug_cache.get(drug_id, "Unknown")
                                    all_recs.append(rec)
                    return all_recs
                except Exception as e:
                    raise PharmGKBError(f"CPIC API Error: {str(e)}")

        cache_key = f"cpic_recs:{gene}:{safe_pheno}"
        recs_data = await self._get_cached(cache_key, fetch_cpic)

        recommendations = []
        for rec in recs_data:
            rec_text = rec.get("drugrecommendation", "")
            cpic_level = rec.get("classification", "C")
            drug_name = rec.get("_resolved_drug_name", "Unknown")
            
            severity = "high" if "avoid" in rec_text.lower() or "contraindicated" in rec_text.lower() else ("moderate" if "dose" in rec_text.lower() else "low")
            
            recommendations.append(GuidelineRecommendation(
                drug_name=drug_name,
                drug_class="Unknown",
                recommendation_text=rec_text,
                cpic_level=cpic_level,
                evidence_source="CPIC",
                severity=severity,
                actionability_india=3
            ))
            
        return recommendations

    async def with_fallback(self, gene: str, phenotype: str) -> list[GuidelineRecommendation]:
        try:
            return await self.get_guidelines_for_phenotype(gene, phenotype)
        except Exception:
            return self._load_from_local_tsv(gene, phenotype)
    
    def _load_from_local_tsv(self, gene: str, phenotype: str) -> list[GuidelineRecommendation]:
        tsv_path = Path("apps/api/data/pharmgkb_downloaded/clinical_ann.tsv")
        if not tsv_path.exists():
            return []
            
        recommendations = []
        safe_pheno = phenotype.lower().replace(" ", "_").replace("-", "_")
        phenotype_aliases = {
            "poor_metabolizer":         ["poor metabolizer", "pm", "poor"],
            "intermediate_metabolizer": ["intermediate metabolizer", "im", "intermediate"],
            "normal_metabolizer":       ["normal metabolizer", "nm", "normal", "extensive metabolizer", "extensive"],
            "rapid_metabolizer":        ["rapid metabolizer", "rm", "rapid"],
            "ultra_rapid_metabolizer":  ["ultra-rapid metabolizer", "um", "ultrarapid", "ultra rapid"],
            "slow_acetylator":          ["slow acetylator", "slow"],
            "intermediate_acetylator":  ["intermediate acetylator", "intermediate"],
            "rapid_acetylator":         ["rapid acetylator", "fast acetylator", "fast"],
            "hla_b_1502_carrier":       ["carrier", "positive", "*15:02 positive", "positive for *15:02"],
            "hla_b_1502_non_carrier":   ["non-carrier", "negative", "*15:02 negative", "negative for *15:02"],
        }
        aliases = phenotype_aliases.get(safe_pheno, [phenotype.lower()])
        
        try:
            with open(tsv_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f, delimiter="\t")
                for row in reader:
                    if row.get("Gene", "") == gene:
                        row_phenotypes = row.get("Phenotypes", "").lower()
                        match = any(alias in row_phenotypes for alias in aliases)
                        if match:
                            rec_text = row.get("Annotation Text", "")
                            if not rec_text: continue
                            severity = "high" if "avoid" in rec_text.lower() or "contraindicated" in rec_text.lower() else ("moderate" if "dose" in rec_text.lower() else "low")
                            
                            recommendations.append(GuidelineRecommendation(
                                drug_name=row.get("Drug(s)", "Unknown"),
                                drug_class="Unknown",
                                recommendation_text=rec_text,
                                cpic_level=row.get("Level of Evidence", "C"),
                                evidence_source="PharmGKB",
                                severity=severity,
                                actionability_india=3
                            ))
        except Exception:
            pass
            
        return recommendations
