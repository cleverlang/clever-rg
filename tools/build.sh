#!/usr/bin/env bash
# Builds out/clever-rg: the walker generated, then `clever c --exe` with translation
# validation (CLEVER_TV=strict) and every @noabort(strict) obligation required.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out
python3 tools/gen_walk.py
CLEVER_TV=strict tools/clever.sh c src/main.clvr --require-noabort --exe -o out/clever-rg
echo "out/clever-rg"
