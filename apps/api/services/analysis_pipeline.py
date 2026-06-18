import os
from datetime import datetime
from dataclasses import asdict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from db.database import SessionLocal
from models.analysis_session import AnalysisSession
from models.pgx_variant import PgxVariant
from models.cpic_guideline import CpicGuideline
from services.file_parsers import VCFParser, TwentyThreeMeParser
from services.ancestry_estimator import AncestryEstimator
from services.diplotype_caller import DiplotypePipeline
from services.south_asian_calibrator import SASCalibrator
from services.llm_interpreter import LLMInterpreter
from services.pharmgkb_client import PharmGKBClient

def to_dict(obj):
    if hasattr(obj, 'dict'):
        return obj.dict()
    elif hasattr(obj, '__dataclass_fields__'):
        return asdict(obj)
    return obj

async def load_pgx_variants_from_db(db: AsyncSession):
    result = await db.execute(select(PgxVariant))
    return result.scalars().all()

async def fetch_cpic_guidelines(db: AsyncSession, gene: str, phenotype: str):
    stmt = select(CpicGuideline).where(
        CpicGuideline.gene == gene,
        CpicGuideline.phenotype == phenotype
    )
    result = await db.execute(stmt)
    return result.scalars().all()

async def update_session(session_id: str, status: str, **kwargs):
    async with SessionLocal() as db:
        stmt = update(AnalysisSession).where(AnalysisSession.id == session_id).values(status=status, **kwargs)
        await db.execute(stmt)
        await db.commit()

# CPIC publishes levels as bare letters ('A', 'B') in their own data, but the
# ClinPGx / PharmGKB API returns them as '1A', '1B', '2A', '2B', '3', '4'.
# We accept both representations so nothing slips through.
_ACTIONABLE_CPIC_LEVELS = {"A", "B", "A/B", "1A", "1B", "2A"}

def compute_medication_concerns(enriched_results, guideline_map):
    concerns = []
    for r in enriched_results:
        guidelines = guideline_map.get(r.gene, [])
        for g in guidelines:
            raw_level = str(getattr(g, 'cpic_level', '') or '').strip().upper()
            if raw_level in _ACTIONABLE_CPIC_LEVELS:
                concerns.append({
                    "drug": getattr(g, 'drug_name', getattr(g, 'drug', 'Unknown')),
                    "gene": r.gene,
                    "phenotype": r.phenotype_display,
                    "recommendation": getattr(g, 'recommendation_text', getattr(g, 'recommendation_summary', ''))
                })
    return concerns

async def run_full_analysis(session_id: str, file_path: str, file_type: str, is_sample: bool = False, sample_key: str | None = None):
    """
    The full orchestration function. Runs as a FastAPI background task.
    Updates analysis_sessions.status as it progresses.
    """
    try:
        print(f"\n{'='*60}\n[Pipeline] STARTING FULL ANALYSIS FOR SESSION: {session_id}\n{'='*60}")
        async with SessionLocal() as db:
            # Step 1: Load PGx variant reference data from DB
            print("[Pipeline] Step 1: Loading PGx reference variants from DB...")
            pgx_variants = await load_pgx_variants_from_db(db)
            pgx_rsids = {v.rsid for v in pgx_variants}
            print(f"  -> Loaded {len(pgx_variants)} target variants.")
            
            # Build position lookup with all three chromosome key formats so we
            # match regardless of whether the user's VCF uses "10", "chr10", etc.
            pgx_positions: dict = {}
            for v in pgx_variants:
                raw = v.chromosome  # as stored in DB (e.g. "10" or "chrX")
                norm = raw[3:] if raw.startswith("chr") else raw  # numeric form
                prefixed = f"chr{norm}"  # chr-prefixed form
                for chrom_key in {raw, norm, prefixed}:
                    pgx_positions[(chrom_key, v.position)] = v.rsid
            
            # Step 2: Parse the file
            # NOTE: sample files go through the exact same real parser as uploads.
            # is_sample only controls temp-file cleanup and session metadata.
            if file_type == "vcf":
                parser = VCFParser(pgx_rsids, pgx_positions)
            else:
                parser = TwentyThreeMeParser(pgx_rsids)

            print(f"[Pipeline] Step 2: Parsing {file_type.upper()} file...")
            variants = parser.parse(file_path)
            print(f"  -> Found {len(variants)} relevant SNPs in uploaded file.")

            # Step 3: Estimate ancestry (requires live DB session)
            print("[Pipeline] Step 3: Estimating Ancestry via AIMs...")
            ancestry = await AncestryEstimator().estimate(variants, db)
            print(f"  -> Ancestry Confidence: {ancestry.sas_confidence:.2f} ({ancestry.confidence_label})")
            
            # Step 4: Call diplotypes
            print("[Pipeline] Step 4: Calling Diplotypes across 7 target genes...")
            pipeline = DiplotypePipeline()
            diplotype_results = pipeline.call_all(variants)
            print(f"  -> Called diplotypes for {len(diplotype_results)} genes.")
            
            # Step 5: Calibrate with South Asian frequencies
            print("[Pipeline] Step 5: Calibrating results against South Asian gnomAD frequencies...")
            calibrator = SASCalibrator()
            enriched_results = [calibrator.calibrate(r) for r in diplotype_results]
            
            # Step 6: PharmGKB Guidelines (uses CPIC API directly)
            print("[Pipeline] Step 6: Fetching CPIC / PharmGKB Guidelines...")
            client = PharmGKBClient(db)
            guideline_map = {}
            for er in enriched_results:
                recs = await client.with_fallback(er.gene, er.phenotype)
                guideline_map[er.gene] = recs
                print(f"  -> {er.gene} ({er.phenotype_display}): {len(recs)} guidelines found.")
                
            # Step 7: LLM Interpretation
            print("[Pipeline] Step 7: Generating LLM clinical interpretations via Gemini...")
            gemini_key = os.getenv("GEMINI_API_KEY", "")
            interpreter = LLMInterpreter(api_key=gemini_key)
            
            gene_interpretations = []
            for er in enriched_results:
                interp = await interpreter.interpret_gene_result(
                    er, 
                    guideline_map.get(er.gene, []),
                    ancestry
                )
                gene_interpretations.append(interp)
            print("  -> Generated personalized LLM interpretations.")
                
            # Step 8: Compute top concerns
            print("[Pipeline] Step 8: Cross-checking for high-concern medication interactions...")
            high_concern_drugs = compute_medication_concerns(enriched_results, guideline_map)
            print(f"  -> {len(high_concern_drugs)} high-concern interactions flagged.")

            # Step 9: Finalizing Payload
            print("[Pipeline] Step 9: Structuring final report data...")
            summary = await interpreter.generate_report_summary(
                enriched_results, ancestry, 
                sum(1 for r in enriched_results if r.phenotype in ["poor_metabolizer", "slow_acetylator"])
            )
            
            # Step 9: Build final results JSON
            results_dict = {
                "ancestry": to_dict(ancestry),
                "summary": summary,
                "gene_results": [
                    {
                        "diplotype": to_dict(r),
                        "interpretation": to_dict(i),
                        "guidelines": [{"drug": getattr(g, 'drug_name', getattr(g, 'drug', 'Unknown')), "recommendation": getattr(g, 'recommendation_text', getattr(g, 'recommendation_summary', ''))} for g in guideline_map.get(r.gene, [])]
                    }
                    for r, i in zip(enriched_results, gene_interpretations)
                ],
                "high_concern_drugs": high_concern_drugs,
                "variants_analyzed": len(variants),
                "generated_at": datetime.utcnow().isoformat()
            }
            
        # Step 10: DB Update
        print("[Pipeline] Step 10: Updating database session...")
        await update_session(
            session_id, 
            status="complete", 
            results_json=results_dict, 
            ancestry_confidence=ancestry.sas_confidence,
            variants_found=len(variants),
            completed_at=datetime.utcnow()
        )
        print(f"[Pipeline] COMPLETE! Results ready for session: {session_id}\n{'='*60}")
        
    except Exception as e:
        print(f"[Pipeline] ERROR during analysis: {e}")
        import traceback
        traceback.print_exc()
        await update_session(session_id, status="error", error_message=str(e))
    finally:
        # Clean up temp file
        if not is_sample and os.path.exists(file_path):
            try:
                os.remove(file_path)
                print(f"[Pipeline] Cleanup: Deleted temporary uploaded file: {file_path}")
            except OSError:
                pass
