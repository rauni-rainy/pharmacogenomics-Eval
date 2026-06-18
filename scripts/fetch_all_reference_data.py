import os
import sys
import argparse
import asyncio
import httpx
import pandas as pd
import zipfile
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

# Ensure the apps/api folder is in sys.path to import DB and models
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../apps/api')))

from db.database import SessionLocal
from models.cpic_guideline import CpicGuideline
from models.pgx_variant import PgxVariant
from models.sas_frequency import SasFrequency
from models.pharmgkb_annotation import PharmGKBAnnotation
from models.ancestry_aim import AncestryAim

TARGET_GENES = ["CYP2C19", "NAT2", "HLA-B", "CYP2D6", "CYP2C9", "VKORC1", "TPMT", "SLCO1B1"]


# ─────────────────────────────────────────────
# TASK 1: CPIC Gene-Drug Pairs
# ─────────────────────────────────────────────
async def fetch_cpic_guidelines(db: AsyncSession):
    print("[CPIC] Fetching gene-drug pairs...")

    # Step 1: Get gene-drug pair info (level, drugid -> drug name)
    level_map = {}     # (genesymbol, drugid) -> cpic_level
    drugid_to_name = {}
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        try:
            # Fetch all pairs
            resp = await client.get("https://api.cpicpgx.org/v1/pair")
            resp.raise_for_status()
            for row in resp.json():
                genesymbol = row.get("genesymbol", "")
                drugid = row.get("drugid", "")
                level = row.get("cpiclevel", "C")
                if genesymbol and drugid and level:
                    level_map[(genesymbol.upper(), drugid)] = level

            # Fetch drug names separately
            drug_resp = await client.get("https://api.cpicpgx.org/v1/drug")
            drug_resp.raise_for_status()
            for d in drug_resp.json():
                did = d.get("drugid", "")
                name = d.get("name", "")
                if did and name:
                    drugid_to_name[did] = name
        except Exception as e:
            print(f"[CPIC] Warning: could not fetch pair/drug list: {e}. Defaulting levels to 'C'.")

        # Step 2: Fetch recommendations per gene via guidelineid
        # First get guidelineids for our target genes from the pair endpoint
        guidelines_to_insert = []

        for gene in TARGET_GENES:
            print(f"[CPIC] Fetching guidelines for {gene}...")
            try:
                # Get all pairs for this gene
                resp = await client.get(
                    f"https://api.cpicpgx.org/v1/pair",
                    params={"genesymbol": f"eq.{gene}"}
                )
                resp.raise_for_status()
                gene_pairs = resp.json()

                if not gene_pairs:
                    print(f"[CPIC] No pairs found for {gene}")
                    continue

                # Collect unique guideline IDs
                guideline_ids = list({row.get("guidelineid") for row in gene_pairs if row.get("guidelineid")})

                for guide_id in guideline_ids:
                    await asyncio.sleep(0.3)
                    try:
                        rec_resp = await client.get(
                            f"https://api.cpicpgx.org/v1/recommendation",
                            params={"guidelineid": f"eq.{guide_id}"}
                        )
                        rec_resp.raise_for_status()
                        recs = rec_resp.json()

                        for item in recs:
                            drug_id = item.get("drugid", "")
                            drug_name = drugid_to_name.get(drug_id, drug_id)

                            # Extract phenotype from lookupkey
                            lookupkey = item.get("lookupkey", {})
                            pheno_name = "Unknown"
                            if isinstance(lookupkey, dict) and gene in lookupkey:
                                pheno_name = lookupkey[gene]
                            elif isinstance(lookupkey, dict) and lookupkey:
                                pheno_name = list(lookupkey.values())[0]

                            # Extract implication
                            impl_dict = item.get("implications", {})
                            impl = impl_dict.get(gene, "") if isinstance(impl_dict, dict) else str(impl_dict)

                            cpic_level = level_map.get((gene.upper(), drug_id), item.get("classification", "C"))

                            guidelines_to_insert.append(CpicGuideline(
                                gene=gene,
                                drug=drug_name.capitalize(),
                                phenotype=str(pheno_name),
                                cpic_level=str(cpic_level),
                                recommendation_summary=item.get("drugrecommendation", ""),
                                recommendation_full=item.get("drugrecommendation", ""),
                                implications_for_phenotype=impl
                            ))

                    except Exception as e:
                        print(f"[CPIC] Error fetching recommendations for guideline {guide_id}: {e}")

            except Exception as e:
                print(f"[CPIC] Error processing {gene}: {e}")

    if guidelines_to_insert:
        print(f"[CPIC] Found {len(guidelines_to_insert)} guidelines for {len(TARGET_GENES)} genes. Inserting into DB...")
        await db.execute(delete(CpicGuideline))
        db.add_all(guidelines_to_insert)
        await db.commit()
        print(f"[CPIC] Done. {len(guidelines_to_insert)} guidelines seeded.")
    else:
        print("[CPIC] No guidelines found to insert.")


# ─────────────────────────────────────────────
# TASK 2: gnomAD South Asian Allele Frequencies
# ─────────────────────────────────────────────
async def fetch_gnomad_frequencies(reset_cache: bool = False):
    import json
    print("[gnomAD] Fetching South Asian Allele Frequencies...")

    GNOMAD_QUERY = """
    query VariantQuery($variantId: String!, $datasetId: DatasetId!) {
      variant(variantId: $variantId, dataset: $datasetId) {
        variantId
        rsids
        genome {
          populations {
            id
            ac
            an
          }
        }
        exome {
          populations {
            id
            ac
            an
          }
        }
      }
    }
    """

    # Step 1: Load variants with a short-lived DB query, then close that session
    async with SessionLocal() as db:
        result = await db.execute(select(PgxVariant))
        raw_variants = result.scalars().all()
        variant_list = [
            {
                "rsid": v.rsid,
                "gene": v.gene,
                "chromosome": v.chromosome,
                "position": v.position,
                "ref": v.reference_allele,
                "alt": v.alternate_allele,
            }
            for v in raw_variants
        ]

    if not variant_list:
        print("[gnomAD] No PgxVariants found in database. Cannot fetch frequencies.")
        return

    print(f"[gnomAD] Loaded {len(variant_list)} variants.")

    # Step 2: Checkpoint-aware HTTP calls
    # We save progress after EVERY variant so interruptions don't lose work
    cache_file = Path("gnomad_cache.json")

    if reset_cache and cache_file.exists():
        cache_file.unlink()
        print("[gnomAD] Cache reset.")

    if cache_file.exists():
        print(f"[gnomAD] Resuming from checkpoint ({cache_file})...")
        with open(cache_file, "r") as f:
            checkpoint = json.load(f)
        frequency_data = checkpoint.get("completed", [])
        done_rsids = {r["rsid"] for r in frequency_data}
        remaining = [v for v in variant_list if v["rsid"] not in done_rsids]
        print(f"[gnomAD] {len(frequency_data)} already done, {len(remaining)} remaining.")
    else:
        frequency_data = []
        remaining = variant_list

    if remaining:
        print("[gnomAD] Starting gnomAD queries...")
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            for v in remaining:
                variant_id = f"{v['chromosome']}-{v['position']}-{v['ref']}-{v['alt']}"
                payload = {
                    "query": GNOMAD_QUERY,
                    "variables": {"variantId": variant_id, "datasetId": "gnomad_r4"}
                }

                max_retries = 5
                retry_delay = 2.0

                for attempt in range(max_retries):
                    try:
                        await asyncio.sleep(retry_delay)
                        resp = await client.post("https://gnomad.broadinstitute.org/api", json=payload)

                        if resp.status_code == 429:
                            wait = retry_delay * 2
                            print(f"    [gnomAD] Rate limited (429) for {variant_id}. Retrying in {wait}s...")
                            retry_delay = wait
                            await asyncio.sleep(wait)
                            continue

                        resp.raise_for_status()
                        data = resp.json().get("data", {}).get("variant", {})

                        if not data:
                            print(f"[gnomAD] No data found for {variant_id} ({v['rsid']})")
                            break

                        sas_ac = sas_an = total_ac = total_an = 0

                        for source in ["genome", "exome"]:
                            source_data = data.get(source)
                            if not source_data:
                                continue
                            for pop in source_data.get("populations", []):
                                pop_id = pop.get("id", "")
                                ac = pop.get("ac", 0)
                                an = pop.get("an", 0)
                                if pop_id == "sas" or (source == "genome" and pop_id == "mid"):
                                    sas_ac += ac
                                    sas_an += an
                                if pop_id == "XX":
                                    total_ac += ac
                                    total_an += an

                        sas_af = sas_ac / sas_an if sas_an > 0 else 0.0
                        global_af = total_ac / total_an if total_an > 0 else 0.0
                        sas_samples = sas_an // 2

                        frequency_data.append({
                            "rsid": v["rsid"],
                            "gene": v["gene"],
                            "allele": v["alt"],
                            "sas_af": sas_af,
                            "global_af": global_af,
                            "sas_samples": sas_samples,
                        })
                        print(f"[gnomAD] [{len(frequency_data)}/{len(variant_list)}] SAS AF: {sas_af:.4f} for {v['rsid']}")

                        # Checkpoint save after every successful fetch
                        with open(cache_file, "w") as f:
                            json.dump({"completed": frequency_data}, f)

                        retry_delay = 2.0  # reset delay on success
                        break

                    except httpx.HTTPStatusError as e:
                        if e.response.status_code == 400:
                            print(f"[gnomAD] 400 Bad Request for {variant_id} (not in gnomAD, skipping)")
                            break
                        elif e.response.status_code == 429:
                            pass
                        else:
                            print(f"[gnomAD] HTTP Error processing {variant_id}: {e}")
                            break
                    except Exception as e:
                        print(f"[gnomAD] Error processing {variant_id}: {e}")
                        break

    # Step 3: Open a FRESH DB session just for the insert
    if frequency_data:
        print(f"[gnomAD] Found {len(frequency_data)} frequencies. Inserting into DB...")
        async with SessionLocal() as fresh_db:
            await fresh_db.execute(delete(SasFrequency))
            fresh_db.add_all([
                SasFrequency(
                    rsid=f["rsid"],
                    gene=f["gene"],
                    allele=f["allele"],
                    sas_allele_frequency=f["sas_af"],
                    global_allele_frequency=f["global_af"],
                    sas_sample_count=f["sas_samples"],
                    source="gnomAD v4"
                )
                for f in frequency_data
            ])
            await fresh_db.commit()
        # Clean up cache after successful insert
        if cache_file.exists():
            cache_file.unlink()
        print(f"[gnomAD] Done. {len(frequency_data)} frequencies seeded.")
    else:
        print("[gnomAD] No frequencies found to insert.")



# ─────────────────────────────────────────────
# TASK 3: PharmGKB Clinical Annotations
# ─────────────────────────────────────────────
async def fetch_pharmgkb_annotations(db: AsyncSession):
    print("[PharmGKB] Downloading Clinical Annotations...")

    # PharmGKB redirects to S3 — follow redirects. The real file is clinicalAnnotations.zip
    zip_url = "https://api.pharmgkb.org/v1/download/file/data/clinicalAnnotations.zip"
    temp_dir = Path(os.environ.get("TEMP", "/tmp")) / "prakriti_pharmgkb"
    temp_dir.mkdir(parents=True, exist_ok=True)
    zip_path = temp_dir / "clinicalAnnotations.zip"
    tsv_path = None

    try:
        async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
            print("[PharmGKB] Downloading ZIP file (following S3 redirect)...")
            async with client.stream("GET", zip_url) as resp:
                resp.raise_for_status()
                with open(zip_path, "wb") as f:
                    async for chunk in resp.aiter_bytes():
                        f.write(chunk)

        print("[PharmGKB] Extracting ZIP file...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            names = zip_ref.namelist()
            print(f"[PharmGKB] ZIP contains: {names}")
            # Find any .tsv file in the archive
            tsv_names = [n for n in names if n.endswith(".tsv")]
            if not tsv_names:
                print("[PharmGKB] No TSV found in ZIP.")
                return
            zip_ref.extractall(temp_dir)
            tsv_path = temp_dir / tsv_names[0]

        print(f"[PharmGKB] Parsing {tsv_path.name}...")
        df = pd.read_csv(tsv_path, sep="\t", dtype=str)
        df.fillna("", inplace=True)

        annotations_to_insert = []
        for _, row in df.iterrows():
            genes = str(row.get("Gene", "")).split(",")
            genes = [g.strip() for g in genes if g.strip()]

            for gene in genes:
                if gene in TARGET_GENES:
                    annotations_to_insert.append(PharmGKBAnnotation(
                        gene=gene,
                        drug=row.get("Drug(s)", ""),
                        level_of_evidence=row.get("Level of Evidence", ""),
                        genotype=row.get("Genotype", ""),
                        annotation_text=row.get("Annotation Text", ""),
                        variant_haplotypes=row.get("Variant/Haplotypes", "")
                    ))

        if annotations_to_insert:
            print(f"[PharmGKB] Found {len(annotations_to_insert)} annotations. Inserting into DB...")
            await db.execute(delete(PharmGKBAnnotation))
            db.add_all(annotations_to_insert)
            await db.commit()
            print(f"[PharmGKB] Done. {len(annotations_to_insert)} annotations seeded.")
        else:
            print("[PharmGKB] No annotations found for our target genes.")

    except Exception as e:
        print(f"[PharmGKB] Error: {e}")
    finally:
        if zip_path.exists():
            os.remove(zip_path)
        if tsv_path and tsv_path.exists():
            os.remove(tsv_path)


# ─────────────────────────────────────────────
# TASK 4: 1000G Ancestry-Informative Markers
# ─────────────────────────────────────────────
async def fetch_1000g_aims(db: AsyncSession):
    print("[1000G] Fetching Ancestry-Informative Markers...")

    AIM_LIST = [
        ("rs1426654",  "15", 48426484, "G", "A", "SLC24A5",    0.950, 0.995, 0.010, 0.020),
        ("rs16891982", "5",  33951693, "C", "G", "SLC45A2",    0.720, 0.940, 0.020, 0.030),
        ("rs885479",   "16", 89919709, "G", "A", "MC1R",       0.450, 0.820, 0.100, 0.150),
        ("rs6058017",  "15", 28212722, "G", "A", "HERC2",      0.750, 0.980, 0.050, 0.100),
        ("rs12913832", "15", 28120472, "A", "G", "HERC2/OCA2", 0.600, 0.940, 0.080, 0.120),
        ("rs4778218",  "15", 28206083, "C", "A", "OCA2",       0.680, 0.920, 0.060, 0.200),
        ("rs2240203",  "15", 28048001, "A", "C", "OCA2",       0.580, 0.870, 0.160, 0.300),
        ("rs7495174",  "15", 28196709, "A", "G", "OCA2",       0.470, 0.840, 0.200, 0.350),
        ("rs3794606",  "5",  33954096, "A", "G", "SLC45A2",    0.660, 0.890, 0.010, 0.020),
        ("rs1805005",  "16", 89919709, "T", "G", "MC1R",       0.030, 0.110, 0.010, 0.005),
        ("rs4778137",  "15", 28194103, "G", "A", "OCA2",       0.590, 0.870, 0.180, 0.280),
        ("rs2378249",  "5",  33951270, "C", "T", "SLC45A2",    0.710, 0.930, 0.025, 0.040),
        ("rs1800414",  "11", 89017961, "C", "T", "OCA2",       0.120, 0.010, 0.020, 0.280),
        ("rs4911442",  "20", 32668291, "A", "G", "ASIP",       0.560, 0.750, 0.830, 0.600),
        ("rs1015362",  "20", 32694285, "A", "G", "ASIP",       0.420, 0.290, 0.100, 0.520),
        ("rs1800407",  "15", 28006888, "C", "T", "OCA2",       0.030, 0.080, 0.010, 0.015),
        ("rs12203592", "6",  396321,   "C", "T", "IRF4",       0.030, 0.190, 0.020, 0.040),
        ("rs1540771",  "5",  33951837, "A", "G", "SLC45A2",    0.710, 0.920, 0.020, 0.030),
        ("rs2402130",  "15", 28205042, "A", "G", "OCA2",       0.680, 0.910, 0.120, 0.200),
        ("rs1393350",  "11", 68542907, "G", "A", "TYR",        0.430, 0.800, 0.200, 0.550),
        ("rs7183877",  "22", 46757193, "C", "A", "CACNA1I",    0.500, 0.700, 0.400, 0.350),
        ("rs2238289",  "15", 28037977, "C", "T", "OCA2",       0.640, 0.860, 0.160, 0.280),
        ("rs8039195",  "15", 28099155, "T", "C", "HERC2",      0.660, 0.900, 0.100, 0.150),
        ("rs1448484",  "15", 28126040, "T", "C", "HERC2",      0.570, 0.830, 0.090, 0.130),
        ("rs916977",   "15", 28193283, "A", "G", "HERC2",      0.580, 0.840, 0.100, 0.160),
        ("rs2290418",  "8",  17637891, "A", "G", "PAX3",       0.750, 0.900, 0.700, 0.820),
        ("rs3739084",  "11", 65631177, "G", "C", "MAPT",       0.700, 0.550, 0.750, 0.680),
        ("rs7041",     "4",  72616476, "G", "T", "GC",         0.710, 0.630, 0.550, 0.480),
        ("rs4588",     "4",  72608580, "C", "A", "GC",         0.600, 0.520, 0.450, 0.390),
        ("rs2282679",  "4",  72618323, "G", "T", "GC",         0.600, 0.510, 0.440, 0.370),
    ]

    aims_to_insert = []

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        for (rsid, chrom, pos, ref, alt, gene, sas, eur, afr, eas) in AIM_LIST:
            try:
                await asyncio.sleep(0.3)
                url = f"https://rest.ensembl.org/variation/human/{rsid}?content-type=application/json;pops=1"
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    pops = data.get("populations", [])
                    for pop in pops:
                        p_name = pop.get("population", "")
                        if "1000GENOMES:phase_3:SAS" in p_name and pop.get("allele") == alt:
                            sas = pop.get("frequency", sas)
                        elif "1000GENOMES:phase_3:EUR" in p_name and pop.get("allele") == alt:
                            eur = pop.get("frequency", eur)
                        elif "1000GENOMES:phase_3:AFR" in p_name and pop.get("allele") == alt:
                            afr = pop.get("frequency", afr)
                        elif "1000GENOMES:phase_3:EAS" in p_name and pop.get("allele") == alt:
                            eas = pop.get("frequency", eas)

                fst = abs(sas - eur)
                aims_to_insert.append(AncestryAim(
                    rsid=rsid, chromosome=chrom, position=pos,
                    ref=ref, alt=alt, gene_region=gene,
                    sas_af=sas, eur_af=eur, afr_af=afr, eas_af=eas,
                    fst_sas_eur=fst, data_source="Ensembl/1000G"
                ))
                print(f"[1000G] Processed AIM {rsid} (SAS AF: {sas:.3f}, EUR AF: {eur:.3f})")

            except Exception as e:
                print(f"[1000G] Error processing AIM {rsid}: {e}")

    if aims_to_insert:
        print(f"[1000G] Found {len(aims_to_insert)} Ancestry Markers. Inserting into DB...")
        await db.execute(delete(AncestryAim))
        db.add_all(aims_to_insert)
        await db.commit()
        print(f"[1000G] Done. {len(aims_to_insert)} AIMs seeded.")
    else:
        print("[1000G] No AIMs found to insert.")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
async def main():
    parser = argparse.ArgumentParser(description="Prakriti Reference Data Fetcher")
    parser.add_argument("--all", action="store_true", help="Run all tasks")
    parser.add_argument("--task", choices=["cpic", "gnomad", "pharmgkb", "aims"], help="Run specific task")
    args = parser.parse_args()

    if not args.all and not args.task:
        parser.print_help()
        sys.exit(1)

    # Each task gets its own DB session to avoid "connection is closed" errors
    # when tasks run sequentially after long HTTP calls
    if args.all or args.task == "cpic":
        async with SessionLocal() as db:
            await fetch_cpic_guidelines(db)

    if args.all or args.task == "gnomad":
        await fetch_gnomad_frequencies()

    if args.all or args.task == "pharmgkb":
        async with SessionLocal() as db:
            await fetch_pharmgkb_annotations(db)

    if args.all or args.task == "aims":
        async with SessionLocal() as db:
            await fetch_1000g_aims(db)

if __name__ == "__main__":
    asyncio.run(main())
