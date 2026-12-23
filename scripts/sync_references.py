"""Synchronize or validate curated public reference snapshots offline/online."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from services.reference_sync import (
    DEFAULT_SNAPSHOT,
    diff_snapshots,
    download,
    read_snapshot,
    save_snapshot,
    validate_update,
)


def print_warnings(snapshot) -> int:
    count = 0
    for key, row in sorted(snapshot.variants.items()):
        for msg in row.allele_warnings:
            count += 1
            print(f"WARNING {key} ({row.gene} {row.coordinate}): {msg}")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_SNAPSHOT,
                        help="Destination snapshot JSON path")
    parser.add_argument("--check", action="store_true",
                        help="Validate an existing snapshot offline without calling APIs")
    parser.add_argument("--skip-gnomad", action="store_true",
                        help="Sync Ensembl (1000G Phase 3) and CPIC only")
    parser.add_argument("--strict-alleles", action="store_true",
                        help="Exit non-zero if any panel alt allele has zero observations")
    parser.add_argument("--fail-on-change", action="store_true",
                        help="Exit with code 2 when the synced snapshot differs from the existing file")
    parser.add_argument("--show", action="store_true",
                        help="Print the full validated snapshot JSON")
    args = parser.parse_args()

    if args.check:
        snapshot = read_snapshot(args.out)
        print(f"OK {args.out}")
        print(f"Ensembl {snapshot.ensembl_release} | gnomAD={snapshot.gnomad_included} | "
              f"{len(snapshot.variants)} sites | {len(snapshot.pairs)} CPIC pairs")
        print(f"SHA-256 {snapshot.sha256}")
        warnings = print_warnings(snapshot)
        if args.show:
            print(snapshot.model_dump_json(indent=2))
        return 1 if (args.strict_alleles and warnings) else 0

    previous = read_snapshot(args.out) if args.out.exists() else None
    current = asyncio.run(download(include_gnomad=not args.skip_gnomad))
    changed = False
    if previous is not None:
        validate_update(previous, current)
        summary = diff_snapshots(previous, current)
        changed = any(bool(v) for v in summary.values())
        print("DIFF", json.dumps(summary, sort_keys=True))
    save_snapshot(current, args.out)
    print(f"Ensembl {current.ensembl_release} | gnomAD={current.gnomad_included} | "
          f"{len(current.variants)} sites | {len(current.pairs)} CPIC pairs")
    print(f"SHA-256 {current.sha256}")
    warnings = print_warnings(current)
    if args.show:
        print("SNAPSHOT", current.model_dump_json())
    if args.strict_alleles and warnings:
        return 1
    if args.fail_on_change and changed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
