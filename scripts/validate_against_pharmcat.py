"""
validate_against_pharmcat.py
─────────────────────────────────────────────────────────────────────────────
Validates the Prakriti PGx diplotype calling pipeline against PharmCAT,
the CPIC-official reference implementation.

Runs the three synthetic sample VCFs through both our internal 
DiplotypePipeline and PharmCAT, then compares the resulting phenotypes.
"""

import os
import sys
import json
import subprocess
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

# Add apps/api to path so we can import our pipeline
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../apps/api")))

from services.file_parsers import VCFParser
from services.diplotype_caller import DiplotypePipeline
from models.pgx_variant import PgxVariant
from db.database import SessionLocal
from sqlalchemy import select
import asyncio

PHARMCAT_JAR = "pharmcat.jar"
PHARMCAT_VERSION = "2.14.2" # Current latest version
PHARMCAT_URL = f"https://github.com/PharmGKB/PharmCAT/releases/download/v{PHARMCAT_VERSION}/pharmcat-{PHARMCAT_VERSION}-all.jar"

VCF_DIR = Path(__file__).resolve().parent.parent / "apps" / "api" / "data" / "sample_vcfs"
OUT_DIR = Path("/tmp/pharmcat_output")
REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"

def setup_pharmcat():
    """Ensure PharmCAT is downloaded and Java 17+ is available."""
    print("Checking for Java 17+...")
    try:
        java_version = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True)
        print("Java found.")
    except FileNotFoundError:
        print("ERROR: Java is not installed or not in PATH.")
        sys.exit(1)
        
    if not os.path.exists(PHARMCAT_JAR):
        print(f"Downloading PharmCAT v{PHARMCAT_VERSION}...")
        try:
            urllib.request.urlretrieve(PHARMCAT_URL, PHARMCAT_JAR)
            print("Download complete.")
        except Exception as e:
            print(f"Failed to download PharmCAT: {e}")
            sys.exit(1)
            
    try:
        subprocess.check_call(["java", "-jar", PHARMCAT_JAR, "--version"], stdout=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        print("ERROR: Downloaded PharmCAT JAR is invalid or requires a newer Java version.")
        sys.exit(1)

async def load_pgx_reference():
    async with SessionLocal() as db:
        result = await db.execute(select(PgxVariant))
        variants = result.scalars().all()
        rsids = {v.rsid for v in variants}
        positions = {(v.chromosome, v.position): v.rsid for v in variants}
        return rsids, positions

def normalize_phenotype(name: str) -> str:
    """Normalize PharmCAT's display phenotype to our internal snake_case format."""
    name = name.lower()
    if name == "normal metabolizer": return "normal_metabolizer"
    if name == "intermediate metabolizer": return "intermediate_metabolizer"
    if name == "poor metabolizer": return "poor_metabolizer"
    if name == "rapid metabolizer": return "rapid_metabolizer"
    if name == "ultrarapid metabolizer" or name == "ultra-rapid metabolizer": return "ultra_rapid_metabolizer"
    if name == "rapid acetylator": return "rapid_acetylator"
    if name == "intermediate acetylator": return "intermediate_acetylator"
    if name == "slow acetylator": return "slow_acetylator"
    if name == "normal function": return "normal_function"
    if name == "decreased function": return "decreased_function"
    if name == "poor function": return "poor_function"
    if "positive" in name or "carrier" in name: return "hla_b_1502_carrier"
    if "negative" in name or "non-carrier" in name: return "hla_b_1502_non_carrier"
    if name == "normal sensitivity": return "normal_warfarin_sensitivity"
    if name == "moderate sensitivity": return "moderate_warfarin_sensitivity"
    if name == "high sensitivity": return "high_warfarin_sensitivity"
    return name.replace(" ", "_")

def run_pharmcat(vcf_path: Path):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        "java", "-jar", PHARMCAT_JAR, 
        "-vcf", str(vcf_path), 
        "-o", str(OUT_DIR), 
        "-f", "json"
    ]
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    # PharmCAT creates a JSON file with the same prefix as the VCF
    report_file = OUT_DIR / f"{vcf_path.stem}.report.json"
    if not report_file.exists():
        # Fallback if pharmcat names it differently
        files = list(OUT_DIR.glob("*.json"))
        if not files:
            raise FileNotFoundError("PharmCAT did not produce a JSON output.")
        report_file = files[0]
        
    with open(report_file, "r") as f:
        data = json.load(f)
        
    results = {}
    for gene, info in data.get("genes", {}).items():
        phenotype = info.get("phenotype", {}).get("name", "Unknown")
        results[gene] = normalize_phenotype(phenotype)
        
    return results

async def main():
    setup_pharmcat()
    
    print("Loading PGx reference data from DB...")
    rsids, positions = await load_pgx_reference()
    parser = VCFParser(rsids, positions)
    pipeline = DiplotypePipeline()
    
    vcfs = list(VCF_DIR.glob("*.vcf"))
    if not vcfs:
        print("No sample VCFs found. Run scripts/generate_sample_vcfs.py first.")
        return
        
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    
    all_comparisons = []
    
    print("\nStarting Validation...")
    print(f"{'Gene':<10} | {'Our Result':<25} | {'PharmCAT Result':<25} | {'Match?':<6}")
    print("-" * 73)
    
    for vcf in vcfs:
        print(f"\nProcessing {vcf.name}...")
        
        # 1. Run our pipeline
        variants = parser.parse(str(vcf))
        our_results_raw = pipeline.call_all(variants)
        our_results = {r.gene: r.phenotype for r in our_results_raw}
        
        # 2. Run PharmCAT
        pharmcat_results = run_pharmcat(vcf)
        
        # 3. Compare
        for gene in ["CYP2C19", "NAT2", "HLA-B", "CYP2D6", "CYP2C9", "VKORC1", "TPMT", "SLCO1B1"]:
            ours = our_results.get(gene, "not_called")
            theirs = pharmcat_results.get(gene, "not_called")
            
            # Skip if neither called it (e.g. CYP2D6 might not be fully implemented yet)
            if ours == "not_called" and theirs == "not_called":
                continue
                
            match = "✓" if ours == theirs else "✗"
            print(f"{gene:<10} | {ours:<25} | {theirs:<25} | {match:<6}")
            
            all_comparisons.append({
                "file": vcf.name,
                "gene": gene,
                "our_phenotype": ours,
                "pharmcat_phenotype": theirs,
                "match": ours == theirs
            })
            
    # Write report
    report_path = REPORTS_DIR / f"pharmcat_validation_{datetime.now().strftime('%Y%m%d')}.json"
    with open(report_path, "w") as f:
        json.dump(all_comparisons, f, indent=2)
        
    print(f"\nValidation complete. Report saved to {report_path}")

if __name__ == "__main__":
    asyncio.run(main())
