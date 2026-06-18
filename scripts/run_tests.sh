#!/bin/bash
echo "Running Prakriti test suite..."
cd apps/api

mkdir -p reports

python -m pytest tests/ -v --tb=short 2>&1 | tee reports/test_results_$(date +%Y%m%d).txt

echo "Running PharmCAT validation..."
python ../../scripts/validate_against_pharmcat.py

echo "Done."
