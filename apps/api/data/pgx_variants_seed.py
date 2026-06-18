import sys
import os
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

# Ensure models can be imported if this script is run directly
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.pgx_variant import PgxVariant

PGX_VARIANTS = [
    # --- CYP2C19 ---
    {
        "rsid": "ref_CYP2C19",
        "gene": "CYP2C19",
        "allele_name": "*1",
        "chromosome": "10",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele (wildtype)"
    },
    {
        "rsid": "rs4244285",
        "gene": "CYP2C19",
        "allele_name": "*2",
        "chromosome": "10",
        "position": 94781859,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": "Most common loss-of-function allele globally; frequency in South Asians ~15%, similar to global"
    },
    {
        "rsid": "rs4986893",
        "gene": "CYP2C19",
        "allele_name": "*3",
        "chromosome": "10",
        "position": 94780653,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": "Common in Asian populations; rs4986893 A allele causes premature stop codon"
    },
    {
        "rsid": "rs12248560",
        "gene": "CYP2C19",
        "allele_name": "*17",
        "chromosome": "10",
        "position": 94761900,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "increased_function",
        "population_notes": "Increased transcription; ultra-rapid metabolizer when homozygous"
    },
    {
        "rsid": "rs28399504",
        "gene": "CYP2C19",
        "allele_name": "*4",
        "chromosome": "10",
        "position": 94762706,
        "reference_allele": "A",
        "alternate_allele": "G",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs41291556",
        "gene": "CYP2C19",
        "allele_name": "*8",
        "chromosome": "10",
        "position": 94775416,
        "reference_allele": "T",
        "alternate_allele": "C",
        "functional_status": "no_function",
        "population_notes": ""
    },

    # --- NAT2 ---
    {
        "rsid": "ref_NAT2",
        "gene": "NAT2",
        "allele_name": "*1",
        "chromosome": "8",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele (wildtype, rapid acetylator)"
    },
    {
        "rsid": "rs1801279",
        "gene": "NAT2",
        "allele_name": "191G>A",
        "chromosome": "8",
        "position": 18400194,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": "Particularly common variant in South Asian slow acetylators; critical for isoniazid TB treatment"
    },
    {
        "rsid": "rs1041983",
        "gene": "NAT2",
        "allele_name": "282C>T",
        "chromosome": "8",
        "position": 18400285,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "decreased_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1801280",
        "gene": "NAT2",
        "allele_name": "341T>C",
        "chromosome": "8",
        "position": 18400344,
        "reference_allele": "T",
        "alternate_allele": "C",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1799929",
        "gene": "NAT2",
        "allele_name": "481C>T",
        "chromosome": "8",
        "position": 18400484,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1799930",
        "gene": "NAT2",
        "allele_name": "590G>A",
        "chromosome": "8",
        "position": 18400593,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1208",
        "gene": "NAT2",
        "allele_name": "803A>G",
        "chromosome": "8",
        "position": 18400806,
        "reference_allele": "A",
        "alternate_allele": "G",
        "functional_status": "decreased_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1799931",
        "gene": "NAT2",
        "allele_name": "857G>A",
        "chromosome": "8",
        "position": 18400860,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": "Found at higher frequency in South Asians than European populations"
    },

    # --- HLA-B ---
    {
        "rsid": "ref_HLA-B",
        "gene": "HLA-B",
        "allele_name": "*1",
        "chromosome": "6",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele"
    },
    {
        "rsid": "rs2844682",
        "gene": "HLA-B",
        "allele_name": "proxy_15:02",
        "chromosome": "6",
        "position": 30978371,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "special",
        "population_notes": "Proxy marker for HLA-B*15:02; FDA mandates carbamazepine screening in Asian populations; carrier frequency up to 8% in South Asian populations"
    },

    # --- CYP2D6 ---
    {
        "rsid": "ref_CYP2D6",
        "gene": "CYP2D6",
        "allele_name": "*1",
        "chromosome": "22",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele (wildtype)"
    },
    {
        "rsid": "rs3892097",
        "gene": "CYP2D6",
        "allele_name": "*4",
        "chromosome": "22",
        "position": 42128945,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "no_function",
        "population_notes": "Most common CYP2D6 loss-of-function variant in most populations"
    },
    {
        "rsid": "rs5030655",
        "gene": "CYP2D6",
        "allele_name": "*6",
        "chromosome": "22",
        "position": 42129084,
        "reference_allele": "delA",
        "alternate_allele": "-",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs16947",
        "gene": "CYP2D6",
        "allele_name": "*2",
        "chromosome": "22",
        "position": 42127941,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "normal_function",
        "population_notes": "Reduced activity at rs1135840 combination"
    },
    {
        "rsid": "rs1135840",
        "gene": "CYP2D6",
        "allele_name": "haplotype_marker",
        "chromosome": "22",
        "position": 42126611,
        "reference_allele": "C",
        "alternate_allele": "G",
        "functional_status": "decreased_function",
        "population_notes": "haplotype marker"
    },
    {
        "rsid": "rs28371706",
        "gene": "CYP2D6",
        "allele_name": "*17",
        "chromosome": "22",
        "position": 42129770,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "decreased_function",
        "population_notes": "More common in African/South Asian populations"
    },
    {
        "rsid": "rs769258",
        "gene": "CYP2D6",
        "allele_name": "*35",
        "chromosome": "22",
        "position": 42130761,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "decreased_function",
        "population_notes": ""
    },

    # --- CYP2C9 ---
    {
        "rsid": "ref_CYP2C9",
        "gene": "CYP2C9",
        "allele_name": "*1",
        "chromosome": "10",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele (wildtype)"
    },
    {
        "rsid": "rs1799853",
        "gene": "CYP2C9",
        "allele_name": "*2",
        "chromosome": "10",
        "position": 94942290,
        "reference_allele": "C",
        "alternate_allele": "T",
        "functional_status": "decreased_function",
        "population_notes": "Warfarin reduced metabolism"
    },
    {
        "rsid": "rs1057910",
        "gene": "CYP2C9",
        "allele_name": "*3",
        "chromosome": "10",
        "position": 94981296,
        "reference_allele": "A",
        "alternate_allele": "C",
        "functional_status": "no_function",
        "population_notes": "Strong warfarin sensitivity; present at ~4% frequency in South Asians"
    },

    # --- VKORC1 ---
    {
        "rsid": "ref_VKORC1",
        "gene": "VKORC1",
        "allele_name": "*1",
        "chromosome": "16",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele"
    },
    {
        "rsid": "rs9923231",
        "gene": "VKORC1",
        "allele_name": "-1639G>A",
        "chromosome": "16",
        "position": 31096368,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "special",
        "population_notes": "Warfarin sensitivity haplotype; defines the warfarin dose requirement group"
    },

    # --- TPMT ---
    {
        "rsid": "ref_TPMT",
        "gene": "TPMT",
        "allele_name": "*1",
        "chromosome": "6",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele"
    },
    {
        "rsid": "rs1800462",
        "gene": "TPMT",
        "allele_name": "*2",
        "chromosome": "6",
        "position": 18143724,
        "reference_allele": "G",
        "alternate_allele": "C",
        "functional_status": "no_function",
        "population_notes": ""
    },
    {
        "rsid": "rs1142345",
        "gene": "TPMT",
        "allele_name": "*3C",
        "chromosome": "6",
        "position": 18130687,
        "reference_allele": "A",
        "alternate_allele": "G",
        "functional_status": "no_function",
        "population_notes": "Most common TPMT loss-of-function variant in most populations"
    },
    {
        "rsid": "rs1800460",
        "gene": "TPMT",
        "allele_name": "*3B",
        "chromosome": "6",
        "position": 18138997,
        "reference_allele": "G",
        "alternate_allele": "A",
        "functional_status": "no_function",
        "population_notes": ""
    },

    # --- SLCO1B1 ---
    {
        "rsid": "ref_SLCO1B1",
        "gene": "SLCO1B1",
        "allele_name": "*1",
        "chromosome": "12",
        "position": 0,
        "reference_allele": "WT",
        "alternate_allele": "WT",
        "functional_status": "normal_function",
        "population_notes": "Reference allele"
    },
    {
        "rsid": "rs4149056",
        "gene": "SLCO1B1",
        "allele_name": "*5",
        "chromosome": "12",
        "position": 21178615,
        "reference_allele": "T",
        "alternate_allele": "C",
        "functional_status": "decreased_function",
        "population_notes": "Statin-induced myopathy risk; 521T>C; present at higher frequency in South Asian populations than European"
    }
]

async def seed_pgx_variants(session: AsyncSession):
    """
    Bulk-inserts all PGx variant records into the database.
    Updates any variants that already exist based on their rsid, to ensure coordinates are updated.
    """
    # Get existing rsids
    result = await session.execute(select(PgxVariant.rsid))
    existing_rsids = {row[0] for row in result.all()}

    new_variants = []
    for var_data in PGX_VARIANTS:
        if var_data["rsid"] not in existing_rsids:
            new_variants.append(PgxVariant(**var_data))
        else:
            # Update existing variant
            stmt = select(PgxVariant).where(PgxVariant.rsid == var_data["rsid"])
            existing = (await session.execute(stmt)).scalar_one()
            existing.position = var_data["position"]
            existing.chromosome = var_data["chromosome"]

    if new_variants:
        session.add_all(new_variants)
        
    await session.commit()
    print(f"Successfully seeded/updated PGx variants into the database.")
