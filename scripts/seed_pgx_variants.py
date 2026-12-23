"""Optional PostgreSQL copy of the demo coordinates. The server reads the pinned panel."""
import argparse
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from data.pgx_variants_seed import records, seed_pgx_variants
from db.database import SessionLocal, engine
from services.panel import RESEARCH_SITES


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gene", choices=sorted({s.gene for s in RESEARCH_SITES.values()}))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        for row in records(args.gene):
            print(row)
        return
    try:
        async with SessionLocal() as db:
            print("Rows consistent with local panel", await seed_pgx_variants(db, args.gene))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
