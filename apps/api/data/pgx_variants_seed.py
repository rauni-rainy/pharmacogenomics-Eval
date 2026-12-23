"""Versioned demonstration coordinates. No star or function is guessed."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from models.pgx_variant import PgxVariant
from services.panel import RESEARCH_SITES


def records(gene=None):
    rows = [dict(
        gene=s.gene, rsid=k, chromosome=s.chrom, position=s.pos,
        reference_allele=s.ref, alternate_allele=s.alt,
        allele_name="unassigned", functional_status="unassigned",
        population_notes="panel-2.0 demo coordinate only, GRCh38",
    ) for k, s in RESEARCH_SITES.items() if gene is None or gene == s.gene]
    if not rows:
        raise ValueError("Unknown gene or fixture-only marker")
    return rows


async def seed_pgx_variants(session, gene=None):
    rows = records(gene)
    # Never overwrite an existing curated mapping or clear unrelated genes.
    async with session.begin():
        await session.execute(insert(PgxVariant).values(rows).on_conflict_do_nothing(index_elements=["rsid"]))
        stored = (await session.execute(select(PgxVariant).where(
            PgxVariant.rsid.in_([r["rsid"] for r in rows])))).scalars().all()
        for row in stored:
            s = RESEARCH_SITES[row.rsid]
            if (row.gene, row.chromosome, row.position, row.reference_allele, row.alternate_allele) != tuple(s):
                raise ValueError(f"Existing coordinate conflict for {row.rsid}")
        if len(stored) != len(rows):
            raise ValueError("Incomplete panel")
    return len(rows)
