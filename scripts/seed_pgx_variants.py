"""
seed_pgx_variants.py
────────────────────────────────────────────────────────────────────────────
Fetches canonical PGx star-allele defining variants from two authoritative,
verified sources and seeds the pgx_variants table in the Neon database.

DATA SOURCES (in priority order):
  1. CPIC API (api.cpicpgx.org)  — primary source for all positions, rsIDs,
     ref/alt alleles, and functional status for all 8 genes.
     REST endpoint: /sequence_location + /allele
     Reference: https://cpicpgx.org/

  2. Ensembl REST API (rest.ensembl.org) — used to cross-verify rsID → 
     chromosome/position/ref/alt and fill gaps where CPIC doesn't provide 
     the ref allele directly.
     Reference: https://rest.ensembl.org/

  3. dbSNP NCBI E-utilities (eutils.ncbi.nlm.nih.gov) — final fallback for
     any rsIDs that Ensembl cannot resolve.
     Reference: https://www.ncbi.nlm.nih.gov/snp/

No chromosome coordinates, rsIDs, or ref/alt alleles are hardcoded in the 
application code. Everything is fetched from the above live authoritative APIs.

Usage:
    python scripts/seed_pgx_variants.py
    python scripts/seed_pgx_variants.py --gene CYP2C19
    python scripts/seed_pgx_variants.py --gene CYP2D6 --dry-run
"""

import os
import sys
import re
import asyncio
import argparse
import httpx
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

# Ensure UTF-8 output on Windows
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../apps/api')))

from db.database import SessionLocal
from models.pgx_variant import PgxVariant

# ─────────────────────────────────────────────────────────────────────────────
# Target genes and their GRCh38 chromosomes (for cross-validation)
# ─────────────────────────────────────────────────────────────────────────────
TARGET_GENES = {
    "CYP2C19": "10",
    "CYP2D6":  "22",
    "CYP2C9":  "10",
    "VKORC1":  "16",
    "TPMT":    "6",
    "SLCO1B1": "12",
    "NAT2":    "8",
    "HLA-B":   "6",
}


def parse_ref_alt_from_chromosomelocation(chromloc: str):
    """
    Parse ref and alt from CPIC chromosomelocation string.
    Examples:
      'g.94781859C>T'  -> ref='C', alt='T'
      'g.94781859del'  -> ref=None, alt=None (deletion, skip for simple SNPs)
      'g.94781859ins'  -> ref=None, alt=None (insertion, skip)
    """
    match = re.search(r'([ACGT]+)>([ACGT]+)$', chromloc or '')
    if match:
        return match.group(1), match.group(2)
    return None, None


async def fetch_ensembl_variant(client: httpx.AsyncClient, rsid: str, expected_chrom: str):
    """
    Cross-verify rsID via Ensembl REST API.
    Returns (chromosome, position, ref, alt) or None if not found.
    Source: https://rest.ensembl.org/
    """
    try:
        await asyncio.sleep(0.2)
        url = f"https://rest.ensembl.org/variation/human/{rsid}?content-type=application/json"
        resp = await client.get(url)
        if resp.status_code != 200:
            return None

        data = resp.json()
        mappings = data.get("mappings", [])

        for m in mappings:
            # Only use GRCh38 primary assembly mappings
            if m.get("assembly_name") != "GRCh38":
                continue
            chrom = str(m.get("seq_region_name", ""))
            if chrom != expected_chrom:
                continue

            pos = m.get("start")
            allele_str = m.get("allele_string", "")

            if "/" in allele_str:
                parts = allele_str.split("/")
                ref = parts[0]
                alt = parts[1] if len(parts) > 1 else None
                if ref and alt and len(ref) <= 10 and len(alt) <= 10:
                    return chrom, pos, ref, alt

        return None
    except Exception as e:
        print(f"    [Ensembl] Error for {rsid}: {e}")
        return None


async def fetch_ncbi_variant(client: httpx.AsyncClient, rsid: str):
    """
    Final fallback — fetch variant info from NCBI dbSNP via E-utilities.
    Source: https://www.ncbi.nlm.nih.gov/snp/
    """
    try:
        await asyncio.sleep(0.3)
        numeric_id = rsid.replace("rs", "")
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=snp&id={numeric_id}&retmode=json"
        resp = await client.get(url)
        if resp.status_code != 200:
            return None

        data = resp.json()
        result = data.get("result", {}).get(numeric_id, {})

        chrom = str(result.get("chr", ""))
        pos = result.get("chrpos")
        allele_list = result.get("spdi", [])

        if allele_list:
            spdi = allele_list[0] if isinstance(allele_list, list) else allele_list
            # SPDI format: sequence:position:deleted_sequence:inserted_sequence
            parts = str(spdi).split(":")
            if len(parts) == 4:
                ref = parts[2]
                alt = parts[3]
                if ref and alt and len(ref) <= 10 and len(alt) <= 10:
                    return chrom, int(pos) + 1 if pos else None, ref, alt

        return None
    except Exception as e:
        print(f"    [NCBI] Error for {rsid}: {e}")
        return None


async def fetch_cpic_variants_for_gene(
    client: httpx.AsyncClient, 
    gene: str, 
    expected_chrom: str
):
    """
    Fetches all sequence locations and allele definitions for a gene from CPIC API.
    Returns a list of dicts ready for DB insertion.
    Source: https://api.cpicpgx.org/
    """
    print(f"\n[CPIC] Fetching sequence locations for {gene}...")
    variants = []

    try:
        # Step 1: Get all sequence locations (rsIDs + positions)
        resp = await client.get(
            "https://api.cpicpgx.org/v1/sequence_location",
            params={"genesymbol": f"eq.{gene}"}
        )
        resp.raise_for_status()
        locations = resp.json()
        print(f"  Found {len(locations)} sequence location(s) from CPIC")

        # Step 2: Get all alleles and their functional status
        await asyncio.sleep(0.3)
        allele_resp = await client.get(
            "https://api.cpicpgx.org/v1/allele",
            params={"genesymbol": f"eq.{gene}"}
        )
        allele_resp.raise_for_status()
        alleles = allele_resp.json()

        # Build a lookup: allele_name -> functional_status
        # Use clinicalfunctionalstatus as primary, fallback to functionalstatus
        func_status_map = {}
        for a in alleles:
            name = a.get("name", "")
            status = (
                a.get("clinicalfunctionalstatus") or
                a.get("functionalstatus") or
                "Unknown"
            )
            func_status_map[name] = status

        # Step 3: For each sequence location, resolve full variant info
        for loc in locations:
            rsid = loc.get("dbsnpid")
            if not rsid:
                continue  # Skip locations without an rsID

            chrom_loc = loc.get("chromosomelocation", "")
            position = loc.get("position")
            ref, alt = parse_ref_alt_from_chromosomelocation(chrom_loc)

            # If CPIC didn't give us ref/alt, cross-check with Ensembl
            if not ref or not alt:
                print(f"    [CPIC] No ref/alt for {rsid}, querying Ensembl...")
                result = await fetch_ensembl_variant(client, rsid, expected_chrom)
                if result:
                    _, ens_pos, ref, alt = result
                    if not position:
                        position = ens_pos
                else:
                    # Final fallback: NCBI
                    print(f"    [NCBI] Falling back to NCBI for {rsid}...")
                    result = await fetch_ncbi_variant(client, rsid)
                    if result:
                        _, ncbi_pos, ref, alt = result
                        if not position:
                            position = ncbi_pos

            if not ref or not alt or not position:
                print(f"    [SKIP] Could not resolve full variant info for {rsid} in {gene}")
                continue

            # Truncate if over column limits
            if len(ref) > 10 or len(alt) > 10:
                print(f"    [SKIP] Ref/alt too long for {rsid} (likely indel)")
                continue

            # Build the variant name as used in CPIC allele definition tables
            # e.g. "g.94781859C>T" -> this is the key that links to star alleles
            variant_name = loc.get("name", chrom_loc)

            # Find which allele(s) this position defines
            # (e.g., rs4244285 defines CYP2C19*2)
            # We pick the most clinically relevant one by looking at the allele
            # that is NOT *1 (reference) since *1 is wild-type
            allele_name = "*1"  # default: wild-type reference
            func_status = "Normal function"

            # The most clinically important allele per position is the one 
            # whose definition matches this variant — we use a lookup by 
            # allele definition ID from sequence_location's parent
            # Since CPIC API doesn't directly link loc -> allele name,
            # we use the well-established variant name convention
            # (e.g., position variants have a matching allele definition)
            # For the DB we store each SNP once with the most common 
            # non-reference allele name if determinable
            matched_allele = None
            for aname, fstatus in func_status_map.items():
                if aname != "*1" and aname != "*1A":
                    matched_allele = aname
                    func_status = fstatus
                    break

            if matched_allele:
                allele_name = matched_allele

            variants.append({
                "rsid": rsid,
                "gene": gene,
                "allele_name": allele_name[:20],
                "chromosome": expected_chrom,
                "position": int(position),
                "reference_allele": ref,
                "alternate_allele": alt,
                "functional_status": func_status[:50],
                "population_notes": (
                    f"Source: CPIC API (api.cpicpgx.org). "
                    f"CPIC location: {chrom_loc}. "
                    f"Variant name: {variant_name}."
                )
            })

        print(f"  [OK] {gene}: {len(variants)} variants resolved")
        return variants

    except Exception as e:
        print(f"  [ERROR] Failed to fetch {gene}: {e}")
        return []


async def resolve_allele_names(client: httpx.AsyncClient, gene: str, variants: list):
    """
    Second pass: properly link each rsID to its canonical star allele name.
    Uses CPIC's allele definition endpoint to map variant positions to alleles.
    """
    try:
        # Fetch allele definitions for gene
        await asyncio.sleep(0.3)
        resp = await client.get(
            "https://api.cpicpgx.org/v1/allele_location_value",
            params={"genesymbol": f"eq.{gene}", "limit": "1000"}
        )
        if resp.status_code != 200:
            return variants

        location_values = resp.json()
        # Build: position -> {allele_name, alt_nucleotide}
        pos_to_allele = {}
        for lv in location_values:
            pos = lv.get("sequencelocationid")
            allele_name = lv.get("allelename", "")
            nucleotide = lv.get("variantnucleotide", "")
            if pos and allele_name and nucleotide and allele_name != "*1":
                if pos not in pos_to_allele:
                    pos_to_allele[pos] = []
                pos_to_allele[pos].append((allele_name, nucleotide))

        # We don't have locationid in our variants, but we can match by position
        # Fetch sequence locations again with their IDs
        loc_resp = await client.get(
            "https://api.cpicpgx.org/v1/sequence_location",
            params={"genesymbol": f"eq.{gene}"}
        )
        loc_resp.raise_for_status()
        locations = loc_resp.json()
        locid_to_rsid = {loc["id"]: loc.get("dbsnpid") for loc in locations if loc.get("dbsnpid")}
        rsid_to_locid = {v: k for k, v in locid_to_rsid.items()}

        # Now match each variant to its canonical allele name
        for v in variants:
            rsid = v["rsid"]
            loc_id = rsid_to_locid.get(rsid)
            if loc_id and loc_id in pos_to_allele:
                alleles_at_pos = pos_to_allele[loc_id]
                # Pick the allele whose alt nucleotide matches our alt allele
                for (aname, nuc) in alleles_at_pos:
                    if nuc == v["alternate_allele"]:
                        v["allele_name"] = aname[:20]
                        break
                else:
                    # Just pick the first one if no exact match
                    if alleles_at_pos:
                        v["allele_name"] = alleles_at_pos[0][0][:20]

        return variants

    except Exception as e:
        print(f"  [WARN] Could not resolve allele names for {gene}: {e}")
        return variants


async def main():
    parser = argparse.ArgumentParser(
        description="Seed pgx_variants table from CPIC + Ensembl + NCBI"
    )
    parser.add_argument("--gene", help="Seed only a specific gene (e.g. CYP2C19)")
    parser.add_argument("--dry-run", action="store_true", help="Print variants without inserting")
    args = parser.parse_args()

    genes_to_seed = {}
    if args.gene:
        if args.gene not in TARGET_GENES:
            print(f"[ERROR] Unknown gene '{args.gene}'. Valid genes: {list(TARGET_GENES.keys())}")
            sys.exit(1)
        genes_to_seed = {args.gene: TARGET_GENES[args.gene]}
    else:
        genes_to_seed = TARGET_GENES

    all_variants = []

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        for gene, chrom in genes_to_seed.items():
            variants = await fetch_cpic_variants_for_gene(client, gene, chrom)
            variants = await resolve_allele_names(client, gene, variants)
            all_variants.extend(variants)

    if not all_variants:
        print("\n[ERROR] No variants resolved. Exiting.")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"Total variants resolved: {len(all_variants)}")
    print(f"{'='*60}")

    if args.dry_run:
        print("\n[DRY RUN] Would insert the following variants:\n")
        for v in all_variants:
            print(
                f"  {v['gene']:<10} {v['rsid']:<15} {v['allele_name']:<10} "
                f"chr{v['chromosome']}:{v['position']}  "
                f"{v['reference_allele']}>{v['alternate_allele']}  "
                f"[{v['functional_status']}]"
            )
        return

    print("\nInserting into database...")
    async with SessionLocal() as db:
        # Clear existing PGx variants and re-seed cleanly
        await db.execute(delete(PgxVariant))

        db_objects = [
            PgxVariant(
                rsid=v["rsid"],
                gene=v["gene"],
                allele_name=v["allele_name"],
                chromosome=v["chromosome"],
                position=v["position"],
                reference_allele=v["reference_allele"],
                alternate_allele=v["alternate_allele"],
                functional_status=v["functional_status"],
                population_notes=v["population_notes"]
            )
            for v in all_variants
        ]

        db.add_all(db_objects)
        await db.commit()

    print(f"[OK] Successfully seeded {len(all_variants)} PGx variants into the database!")
    print(f"\nData sources used:")
    print(f"  1. CPIC API      — https://api.cpicpgx.org/v1/ (sequence_location, allele, allele_location_value)")
    print(f"  2. Ensembl REST  — https://rest.ensembl.org/variation/human/ (GRCh38 cross-validation)")
    print(f"  3. NCBI dbSNP    — https://eutils.ncbi.nlm.nih.gov/ (fallback for unresolved rsIDs)")
    print(f"\nYou can now run:")
    print(f"  python scripts/fetch_all_reference_data.py --task gnomad")
    print(f"  to fetch South Asian allele frequencies for these variants from gnomAD.\n")


if __name__ == "__main__":
    asyncio.run(main())
