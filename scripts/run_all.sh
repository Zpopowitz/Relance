#!/usr/bin/env bash
# Build every Relance stage the config's files can support.
#   bash scripts/run_all.sh
#   bash scripts/run_all.sh --config examples/sample_district/district.yaml --out /tmp/relance-sample
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
CONFIG="config/bps.yaml"
OUT="output"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    *) echo "Unknown argument: $1"; exit 1 ;;
  esac
done
python -m relance run --config "$CONFIG" --out "$OUT"
