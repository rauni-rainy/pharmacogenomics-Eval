#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../apps/api"
python -m pytest tests -q
