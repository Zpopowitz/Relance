#!/usr/bin/env bash
# Fetch the read-only Grokathon schools dataset into data/grokathon/.
# The clone is gitignored. Do not commit raw source files.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/data/grokathon"

if [[ -d "$DEST/.git" ]]; then
  echo "data/grokathon already present; pulling latest."
  git -C "$DEST" pull --ff-only || true
  exit 0
fi

mkdir -p "$ROOT/data"
git clone --depth 1 --filter=blob:none --sparse https://github.com/Enlaye/Grokathon.git "$DEST"
git -C "$DEST" sparse-checkout set data/schools
echo "Fetched schools data into $DEST/data/schools"
