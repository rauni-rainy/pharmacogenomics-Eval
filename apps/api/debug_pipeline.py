"""
debug_pipeline.py
──────────────────────────────────────────────────────────────────────────────
STANDALONE DEBUG SCRIPT — traces every DB call, API call, and processing
decision made during the VCF-upload analysis pipeline.

Run from the apps/api directory:
    python debug_pipeline.py [vcf_file_path]

If no path is given it defaults to the sample_high_risk_sa.vcf.
──────────────────────────────────────────────────────────────────────────────
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

# ── Path fix so local imports work when run directly ──────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

# Load .env from repo root
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# ── Colour helpers ────────────────────────────────────────────────────────────
RESET   = "\033[0m"
BOLD    = "\033[1m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
RED     = "\033[91m"
CYAN    = "\033[96m"
MAGENTA = "\033[95m"
DIM     = "\033[2m"

def hdr(title: str):
    bar = "═" * 70
    print(f"\n{BOLD}{CYAN}{bar}{RESET}")
    print(f"{BOLD}{CYAN}  {title}{RESET}")
    print(f"{BOLD}{CYAN}{bar}{RESET}")

def step(msg: str):
    print(f"\n{BOLD}{GREEN}▶ {msg}{RESET}")

def info(msg: str):
    print(f"  {CYAN}ℹ  {msg}{RESET}")

def warn(msg: str):
    print(f"  {YELLOW}⚠  {msg}{RESET}")

def err(msg: str):
    print(f"  {RED}✖  {msg}{RESET}")

def ok(msg: str):
    print(f"  {GREEN}✔  {msg}{RESET}")

def db_call(query_desc: str):
    print(f"  {MAGENTA}[DB] {query_desc}{RESET}")

def api_call(url: str):
    print(f"  {YELLOW}[API] GET {url}{RESET}")

def kv(key: str, value):
    print(f"  {DIM}{key}:{RESET} {value}")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN DEBUG RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def debug_pipeline(vcf_path: str):
    hdr("PRAKRITI — VCF ANALYSIS PIPELINE DEBUG TRACE")
    kv("VCF file", vcf_path)
    kv("File exists", os.path.exists(vcf_path))
    kv("File size", f"{os.path.getsize(vcf_path):,} bytes" if os.path.exists(vcf_path) else "N/A")

    if not os.path.exists(vcf_path):
        err(f"File not found: {vcf_path}")
        return

    # ── STEP 0: File type detection ───────────────────────────────────────────
    hdr("STEP 0 — File Type Detection (FileTypeDetector)")

    from services.file_parsers import FileTypeDetector
    detector = FileTypeDetector()
    t0 = time.time()
    file_type = detector.detect(vcf_path)
    info(f"Detected file type: '{file_type}' in {time.time()-t0:.3f}s")
    if file_type == "unknown":
        err("File type 'unknown' — pipeline would ABORT here with HTTP 400.")
        return
    ok(f"File type OK: {file_type}")

    # ── STEP 1: Database connection & PGx variant load ────────────────────────
    hdr("STEP 1 — Database Connection + Load PGx Variants")

    from db.database import SessionLocal
    db_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://prakriti:prakriti@localhost:5432/prakriti")
    info(f"DATABASE_URL: {db_url}")

    from sqlalchemy import select, text
    from models.pgx_variant import PgxVariant
    from models.ancestry_aim import AncestryAim

    pgx_variants = []
    ancestry_aims = []

    try:
        async with SessionLocal() as db:
            step("Testing DB connection...")
            db_call("SELECT 1  [connectivity check]")
            await db.execute(text("SELECT 1"))
            ok("Database connection successful")

            # ── Load PGx variants ─────────────────────────────────────────────
            step("Loading PGx variants from DB...")
            db_call("SELECT * FROM pgx_variants")
            result = await db.execute(select(PgxVariant))
            pgx_variants = result.scalars().all()
            ok(f"Loaded {len(pgx_variants)} PGx variants from DB")

            if not pgx_variants:
                warn("ZERO pgx_variants in DB — diplotype callers will receive empty lookup sets!")
                warn("Run: python data/pgx_variants_seed.py  to seed the DB first.")
            else:
                genes = {}
                for v in pgx_variants:
                    genes.setdefault(v.gene, []).append(v.rsid)
                for gene, rsids in genes.items():
                    info(f"  {gene}: {rsids}")

            # ── Build lookup sets (mirrors analysis_pipeline.py) ───────────────
            pgx_rsids = {v.rsid for v in pgx_variants}
            pgx_positions = {(v.chromosome, v.position): v.rsid for v in pgx_variants}
            kv("pgx_rsids count", len(pgx_rsids))
            kv("pgx_positions count", len(pgx_positions))

            # ── Load ancestry AIMs ────────────────────────────────────────────
            step("Loading Ancestry-Informative Markers (AIMs) from DB...")
            db_call("SELECT * FROM ancestry_aims ORDER BY fst_sas_eur DESC")
            aim_result = await db.execute(
                select(AncestryAim).order_by(AncestryAim.fst_sas_eur.desc())
            )
            ancestry_aims = aim_result.scalars().all()
            ok(f"Loaded {len(ancestry_aims)} AIMs from DB")

            if not ancestry_aims:
                warn("ZERO ancestry AIMs in DB — ancestry estimation will return 'Insufficient data' with 0.5 confidence!")

    except Exception as e:
        err(f"DB ERROR: {e}")
        err("Pipeline would fail at Step 1 and mark session as 'error'.")
        import traceback; traceback.print_exc()
        return

    # ── STEP 2: VCF Parsing ───────────────────────────────────────────────────
    hdr("STEP 2 — VCF Parsing (VCFParser.parse)")

    from services.file_parsers import VCFParser
    parser = VCFParser(pgx_rsids, pgx_positions)

    info(f"Hunting for {len(pgx_rsids)} PGx rsids by ID  + {len(pgx_positions)} by chr/pos")
    t0 = time.time()
    variants = parser.parse(vcf_path)
    elapsed = time.time() - t0

    ok(f"Parsed {len(variants)} PGx variants from file in {elapsed:.2f}s")

    if not variants:
        warn("ZERO variants matched! Check chromosome naming (e.g. '10' vs 'chr10') or rsid presence in VCF.")
    else:
        print()
        for rsid, vc in sorted(variants.items()):
            gt_str = f"{vc.genotype[0]}/{vc.genotype[1]}"
            flags = []
            if vc.is_homozygous_alt: flags.append("HOM_ALT")
            if vc.is_heterozygous:   flags.append("HET")
            if vc.is_homozygous_ref: flags.append("HOM_REF")
            flag_str = ",".join(flags) if flags else "HOM_REF"
            print(f"  {CYAN}{rsid:15}{RESET}  GT={gt_str:7}  {flag_str}")

    # Check which PGx rsids are MISSING from the VCF
    step("Checking which PGx rsids are MISSING from the VCF...")
    critical_rsids = {
        "rs4244285": "CYP2C19 *2",
        "rs4986893": "CYP2C19 *3",
        "rs12248560": "CYP2C19 *17",
        "rs1801279": "NAT2 slow",
        "rs1041983": "NAT2 slow",
        "rs1801280": "NAT2 slow",
        "rs1799929": "NAT2 slow",
        "rs1799930": "NAT2 slow",
        "rs1208":    "NAT2 slow",
        "rs1799931": "NAT2 slow",
        "rs2844682": "HLA-B *15:02 proxy",
        "rs1799853": "CYP2C9 *2",
        "rs1057910": "CYP2C9 *3",
        "rs9923231": "VKORC1",
        "rs1800462": "TPMT *2",
        "rs1142345": "TPMT *3C",
        "rs1800460": "TPMT *3B",
        "rs4149056": "SLCO1B1 *5",
    }
    missing_critical = {rsid: label for rsid, label in critical_rsids.items() if rsid not in variants}
    if missing_critical:
        warn(f"{len(missing_critical)} critical rsids MISSING from VCF (callers will use *1 fallback):")
        for rsid, label in missing_critical.items():
            print(f"    {RED}✖ {rsid:15}{RESET}  ({label})")
    else:
        ok("All critical rsids found in VCF.")

    # ── STEP 3: Ancestry Estimation ───────────────────────────────────────────
    hdr("STEP 3 — Ancestry Estimation (AncestryEstimator.estimate)")

    from services.ancestry_estimator import AncestryEstimator
    estimator = AncestryEstimator()

    # Manually inject already-loaded aims cache
    estimator._aims_cache = ancestry_aims

    # Score each AIM
    n_found = sum(1 for aim in ancestry_aims if aim.rsid in variants)
    kv("AIMs in DB", len(ancestry_aims))
    kv("AIMs found in VCF", n_found)

    if n_found < 5:
        warn(f"Only {n_found} AIMs found — ancestry estimator will return placeholder confidence=0.5")
        warn("This means SAS calibration is DISABLED (frequency_adjustment=0.7 floor)")
    
    try:
        async with SessionLocal() as db:
            db_call("SELECT * FROM ancestry_aims ORDER BY fst_sas_eur DESC  [estimator _load_aims]")
            ancestry = await estimator.estimate(variants, db)
        ok(f"Ancestry estimated: sas_confidence={ancestry.sas_confidence:.3f}")
        kv("confidence_label", ancestry.confidence_label)
        kv("aims_found / aims_checked", f"{ancestry.aims_found} / {ancestry.aims_checked}")
        kv("total_llr", f"{ancestry.total_llr:+.4f}")
        kv("frequency_adjustment", ancestry.frequency_adjustment)
        kv("calibration_note", ancestry.calibration_note)
        if ancestry.top_supporting_aims:
            info("Top supporting AIMs:")
            for s in ancestry.top_supporting_aims:
                print(f"    rsid={s.rsid}  llr={s.llr:+.3f}  sas_af={s.sas_af:.3f}  eur_af={s.eur_af:.3f}")
    except Exception as e:
        err(f"Ancestry estimation FAILED: {e}")
        import traceback; traceback.print_exc()

    # ── STEP 4: Diplotype Calling ──────────────────────────────────────────────
    hdr("STEP 4 — Diplotype Calling (DiplotypePipeline.call_all)")

    from services.diplotype_caller import DiplotypePipeline
    pipeline = DiplotypePipeline()

    callers_debug = [
        ("CYP2C19", ["rs4244285", "rs4986893", "rs12248560"]),
        ("NAT2",    ["rs1801279", "rs1041983", "rs1801280", "rs1799929", "rs1799930", "rs1208", "rs1799931"]),
        ("HLA-B",   ["rs2844682"]),
        ("CYP2C9",  ["rs1799853", "rs1057910"]),
        ("VKORC1",  ["rs9923231"]),
        ("TPMT",    ["rs1800462", "rs1142345", "rs1800460"]),
        ("SLCO1B1", ["rs4149056"]),
    ]
    print()
    print(f"  {'Gene':10} {'rsid':15} {'In VCF?':8} {'Genotype':10} {'Flags'}")
    print(f"  {'-'*60}")
    for gene, rsids in callers_debug:
        for rsid in rsids:
            if rsid in variants:
                vc = variants[rsid]
                gt = f"{vc.genotype[0]}/{vc.genotype[1]}"
                flags = []
                if vc.is_homozygous_alt: flags.append("HOM_ALT")
                if vc.is_heterozygous:   flags.append("HET")
                if vc.is_homozygous_ref: flags.append("HOM_REF")
                print(f"  {gene:10} {rsid:15} {GREEN}YES{RESET}      {gt:10} {','.join(flags)}")
            else:
                print(f"  {gene:10} {rsid:15} {RED}MISSING{RESET}  {'':10} → treated as *1 (ref)")

    diplotype_results = pipeline.call_all(variants)
    print()
    ok(f"Diplotype pipeline produced {len(diplotype_results)} results")
    for r in diplotype_results:
        conf_color = GREEN if r.confidence == "high" else YELLOW if r.confidence == "medium" else RED
        print(f"  {BOLD}{r.gene:10}{RESET}  diplotype={r.diplotype:20}  phenotype={r.phenotype_display:30}  "
              f"score={r.activity_score}  conf={conf_color}{r.confidence}{RESET}")
        if r.missing_variants:
            print(f"    {RED}missing_variants: {r.missing_variants}{RESET}")

    # ── STEP 5: South Asian Calibration ───────────────────────────────────────
    hdr("STEP 5 — SAS Calibration (SASCalibrator.calibrate)")

    from services.south_asian_calibrator import SASCalibrator, SAS_FREQUENCIES
    calibrator = SASCalibrator()
    enriched_results = [calibrator.calibrate(r) for r in diplotype_results]

    for er in enriched_results:
        print(f"\n  {BOLD}{er.gene}{RESET}")
        kv("    diplotype", er.diplotype)
        kv("    phenotype", er.phenotype_display)
        kv("    sas_allele_frequency", f"{er.sas_allele_frequency:.3f}")
        kv("    global_allele_frequency", f"{er.global_allele_frequency:.3f}")
        kv("    frequency_divergence", f"{er.frequency_divergence:+.3f}")
        kv("    is_sas_enriched", er.is_sas_enriched)
        kv("    sas_context_note", er.sas_context_note)
        if er.sas_allele_frequency == 0.0 and er.global_allele_frequency == 0.0:
            warn(f"    No SAS frequency data found for {er.gene} / diplotype '{er.diplotype}' — check SAS_FREQUENCIES dict")

    # ── STEP 6: PharmGKB API + DB Cache ───────────────────────────────────────
    hdr("STEP 6 — PharmGKB / ClinPGx Guidelines (with_fallback)")

    from services.pharmgkb_client import PharmGKBClient, CPIC_BASE, CACHE_TTL_DAYS
    info(f"CPIC base URL: {CPIC_BASE}")
    info(f"Cache TTL: {CACHE_TTL_DAYS} days (PostgreSQL pharmgkb_cache table)")

    guideline_map = {}
    async with SessionLocal() as db:
        client = PharmGKBClient(db)
        for er in enriched_results:
            gene = er.gene
            phenotype = er.phenotype

            # Check cache first
            from models.pharmgkb_cache import PharmGKBCache
            from datetime import datetime, timezone
            safe_pheno = phenotype.lower().replace(" ", "_").replace("-", "_")
            cache_key_guidelines = f"cpic_recs:{gene}:{safe_pheno}"

            db_call(f"SELECT * FROM pharmgkb_cache WHERE cache_key='{cache_key_guidelines}' AND expires_at > NOW()")
            cached_result = await db.execute(
                select(PharmGKBCache).where(
                    PharmGKBCache.cache_key == cache_key_guidelines,
                    PharmGKBCache.expires_at > datetime.now(timezone.utc)
                )
            )
            cached_row = cached_result.scalar_one_or_none()
            if cached_row:
                ok(f"  {gene}: Cache HIT for guidelines (cache_key='{cache_key_guidelines}')")
            else:
                api_call(f"{CPIC_BASE}/guideline?genes=cs.{{\"{gene}\"}}")
                warn(f"  {gene}: Cache MISS — will call live CPIC API (or fall back to local TSV)")

            try:
                guidelines = await client.with_fallback(gene, phenotype)
                guideline_map[gene] = guidelines
                if guidelines:
                    ok(f"  {gene} ({phenotype}): {len(guidelines)} guideline(s) found")
                    for g in guidelines[:3]:  # show max 3
                        print(f"    drug={g.drug_name}  level={g.cpic_level}  severity={g.severity}")
                        print(f"    rec: {g.recommendation_text[:120]}...")
                else:
                    warn(f"  {gene} ({phenotype}): 0 guidelines returned (API down? No TSV fallback data?)")
                    guideline_map[gene] = []
            except Exception as e:
                err(f"  {gene}: PharmGKB call FAILED: {e}")
                guideline_map[gene] = []

    # ── STEP 7: LLM Interpretation ────────────────────────────────────────────
    hdr("STEP 7 — LLM Interpretation (LLMInterpreter via Gemini)")

    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if not gemini_key:
        warn("GEMINI_API_KEY not set — LLM calls will fail and fallback interpretation will be used!")
    else:
        key_preview = gemini_key[:8] + "..." + gemini_key[-4:]
        ok(f"GEMINI_API_KEY set: {key_preview}")

    info("Model: gemini-2.5-flash  (LLMInterpreter.__init__)")

    from services.llm_interpreter import LLMInterpreter
    interpreter = LLMInterpreter(api_key=gemini_key)

    gene_interpretations = []
    for er in enriched_results:
        print(f"\n  {BOLD}Interpreting {er.gene}...{RESET}")
        info(f"[LLM] Calling model.generate_content_async for {er.gene} / {er.phenotype_display}")
        t0 = time.time()
        try:
            interp = await interpreter.interpret_gene_result(er, guideline_map[er.gene], ancestry)
            elapsed = time.time() - t0
            ok(f"  {er.gene}: LLM interpretation OK in {elapsed:.2f}s")
            kv("    what_this_gene_does", interp.what_this_gene_does[:100])
            kv("    your_result_explained", interp.your_result_explained[:100])
            kv("    affected_medications count", len(interp.affected_medications))
        except Exception as e:
            elapsed = time.time() - t0
            err(f"  {er.gene}: LLM FAILED in {elapsed:.2f}s: {e}")
            from services.llm_interpreter import GeneInterpretation
            interp = GeneInterpretation(
                gene=er.gene,
                what_this_gene_does=f"[FALLBACK] {er.gene} gene.",
                your_result_explained=f"[FALLBACK] {er.diplotype} / {er.phenotype_display}",
                south_asian_context=er.sas_context_note,
                affected_medications=[],
                what_to_tell_your_doctor="",
                reassurance_note=""
            )
        gene_interpretations.append(interp)

    # Report summary
    step("Generating report summary...")
    high_concern_count = sum(1 for r in enriched_results if r.phenotype in ["poor_metabolizer", "slow_acetylator"])
    info(f"[LLM] Calling generate_report_summary  (high_concern_count={high_concern_count})")
    try:
        summary = await interpreter.generate_report_summary(enriched_results, ancestry, high_concern_count)
        ok("Summary generated")
        kv("summary", summary[:200])
    except Exception as e:
        err(f"generate_report_summary FAILED: {e}")
        summary = "[FALLBACK SUMMARY]"

    # ── STEP 8: High Concern Drugs ────────────────────────────────────────────
    hdr("STEP 8 — Medication Cross-Check (compute_medication_concerns)")

    from services.analysis_pipeline import compute_medication_concerns
    high_concern_drugs = compute_medication_concerns(enriched_results, guideline_map)
    ok(f"{len(high_concern_drugs)} high-concern drug interactions identified")
    for d in high_concern_drugs:
        print(f"    drug={d['drug']}  gene={d['gene']}  phenotype={d['phenotype']}")
        print(f"    rec: {d['recommendation'][:100]}")

    # ── STEP 9: Final Results JSON ─────────────────────────────────────────────
    hdr("STEP 9 — Final results_dict Structure (what gets saved to DB)")

    from services.analysis_pipeline import to_dict
    results_dict = {
        "ancestry": to_dict(ancestry),
        "summary": summary,
        "gene_results": [
            {
                "diplotype": to_dict(r),
                "interpretation": to_dict(i),
                "guidelines": [
                    {
                        "drug": getattr(g, 'drug_name', getattr(g, 'drug', 'Unknown')),
                        "recommendation": getattr(g, 'recommendation_text', getattr(g, 'recommendation_summary', ''))
                    }
                    for g in guideline_map[r.gene]
                ]
            }
            for r, i in zip(enriched_results, gene_interpretations)
        ],
        "high_concern_drugs": high_concern_drugs,
        "variants_analyzed": len(variants),
        "generated_at": "DEBUG_RUN"
    }

    print(json.dumps(results_dict, indent=2, default=str)[:3000])
    print(f"\n  {DIM}... (truncated to 3000 chars){RESET}")

    # ── STEP 10: Session Update ────────────────────────────────────────────────
    hdr("STEP 10 — Session DB Update (update_session)")
    info("In the real pipeline this runs:")
    db_call("UPDATE analysis_sessions SET status='complete', results_json=..., ancestry_confidence=..., variants_found=..., completed_at=NOW()")
    ok("This is the last step. Report is now retrievable via GET /report/{session_id}")

    # ── SUMMARY OF BUGS FOUND ─────────────────────────────────────────────────
    hdr("DIAGNOSIS SUMMARY")

    issues = []

    if not pgx_variants:
        issues.append("❌ CRITICAL: pgx_variants table is EMPTY — all diplotype callers return None → no gene_results")

    if not ancestry_aims:
        issues.append("❌ CRITICAL: ancestry_aims table is EMPTY — ancestry confidence stuck at 0.5, SAS calibration disabled")

    missing_hla = "rs2844682" not in variants
    if missing_hla:
        issues.append("⚠  rs2844682 (HLA-B*15:02 proxy) MISSING from VCF → HLABCaller returns None (gene omitted from report)")

    missing_nat2_snps = [r for r in ["rs1041983","rs1799929"] if r not in variants]
    if missing_nat2_snps:
        issues.append(f"⚠  NAT2 SNPs missing: {missing_nat2_snps} → NAT2 caller using incomplete data")

    for er in enriched_results:
        if er.sas_allele_frequency == 0.0 and er.global_allele_frequency == 0.0 and er.phenotype not in ["normal_metabolizer","rapid_acetylator","normal_function","normal_warfarin_sensitivity","hla_b_1502_non_carrier"]:
            issues.append(f"⚠  {er.gene}/{er.diplotype}: SAS frequency lookup MISSED — check SAS_FREQUENCIES in south_asian_calibrator.py")

    empty_guideline_genes = [g for g, v in guideline_map.items() if not v]
    if empty_guideline_genes:
        issues.append(f"⚠  0 guidelines returned for genes: {empty_guideline_genes} (API down or no TSV fallback)")

    if not gemini_key:
        issues.append("⚠  GEMINI_API_KEY not set → LLM falls back to generic static text for all genes")

    if not issues:
        ok("No obvious issues found. Pipeline looks healthy!")
    else:
        for issue in issues:
            print(f"  {issue}")

    print(f"\n{BOLD}Done.{RESET}\n")


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    default_vcf = Path(__file__).parent / "data" / "sample_vcfs" / "sample_high_risk_sa.vcf"
    vcf_path = sys.argv[1] if len(sys.argv) > 1 else str(default_vcf)
    asyncio.run(debug_pipeline(vcf_path))
