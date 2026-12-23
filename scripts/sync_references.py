"""Refresh the two public indexes together or retain the previous snapshot."""
import argparse
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from services.reference_sync import DEFAULT, download, read_snapshot, save, validate_update


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--show", action="store_true", help="Print the filtered public snapshot")
    args = parser.parse_args()
    data = asyncio.run(download())
    if DEFAULT.exists():
        previous = read_snapshot()
        validate_update(previous, data)
        keys = [k for k, v in data.variants.items() if v != previous.variants[k]]
        print("Changed variant rows", keys)
        print("Changed CPIC entries", sum(a != b for a,b in zip(previous.pairs, data.pairs, strict=True)))
    save(data, args.out)
    print(f"Ensembl {data.ensembl_release}, {len(data.variants)} sites, {len(data.pairs)} CPIC lookups")
    print("Snapshot SHA-256", data.sha256)
    if args.show:
        print("SNAPSHOT", data.model_dump_json())


if __name__ == "__main__":
    main()
