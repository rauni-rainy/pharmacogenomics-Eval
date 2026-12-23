"""Offline diagnostic for generated fixtures. No personal file inputs or network."""
import argparse
from services.samples import SAMPLES
from services.analysis_pipeline import demo_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sample", choices=SAMPLES, default="complete", nargs="?")
    print(demo_report(parser.parse_args().sample).model_dump_json(indent=2))
