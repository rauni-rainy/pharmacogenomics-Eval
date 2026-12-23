"""Load a reviewed snapshot or reject an absent, changed or corrupt version."""
import asyncio
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from db.database import SessionLocal, engine
from models.evidence_release import EvidenceRelease
from services.evidence import BUNDLED, Catalog


def checked(record):
    if record is None:
        raise ValueError("Evidence missing. Apply migrations and run python -m data.release")
    loaded = Catalog.model_validate(record.payload)
    if loaded.digest != record.digest or loaded.digest != BUNDLED.digest:
        raise ValueError("Evidence digest mismatch. Review the source and publish a new release ID.")
    return loaded


async def read_release(*, seed=False):
    async with SessionLocal.begin() as session:
        if seed:
            await session.execute(insert(EvidenceRelease).values(
                release=BUNDLED.release, digest=BUNDLED.digest, payload=BUNDLED.model_dump()
            ).on_conflict_do_nothing(index_elements=["release"]))
        result = await session.scalar(select(EvidenceRelease).where(
            EvidenceRelease.release == BUNDLED.release
        ))
        return checked(result)


async def main():
    try:
        loaded = await read_release(seed=True)
        print(loaded.release, loaded.digest, len(loaded.topics), "topics")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
