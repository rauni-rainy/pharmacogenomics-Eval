"""Export exactly the same synthetic inputs served by the web app."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from services.samples import SAMPLES, sample_text


def export(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for key in SAMPLES:
        for fmt in ("vcf", "tsv"):
            path = folder / f"synthetic-{key}.{fmt}"
            content = sample_text(key, fmt)
            if path.exists():
                if path.read_text(encoding="utf-8") != content:
                    raise FileExistsError(f"Refusing to replace a different file at {path}")
            else:
                with path.open("x", encoding="utf-8", newline="\n") as out:
                    out.write(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=Path("demo-inputs"), type=Path)
    export(parser.parse_args().out)
