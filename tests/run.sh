#!/usr/bin/env bash
# The gate: everything that must hold before a commit.
#   tests/run.sh [--full]     (--full: 300 fixture trees and every pattern of tests/diff.py)
# Heavy steps (proofs, the strict build, the differential test) hold the host lock through
# cleverlang's tools/heavy.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
HEAVY=${HEAVY:-../cleverlang/tools/heavy.sh}
full=0; [[ ${1:-} == --full ]] && full=1
mkdir -p out

echo "== the generated walker is current"
cp src/walk.clvr out/walk.before
python3 tools/gen_walk.py
cmp -s out/walk.before src/walk.clvr || { echo "src/walk.clvr was not what tools/gen_walk.py writes (now regenerated)"; exit 1; }

echo "== laws (proof by bv, the Clever kernel)"
laws=0
for f in core/lines.clvr core/glob.clvr; do
  "$HEAVY" tools/prove.sh "$f" "out/$(basename "$f" .clvr).proofs.json" > out/prove.log 2>&1 || true
  grep -E '^(proven|FAILED)' out/prove.log | sed 's/^/   /'
  if grep -q FAILED out/prove.log || ! grep -q '^proven' out/prove.log; then echo "a law of $f is not proven"; exit 1; fi
  laws=$((laws + $(grep -c '^proven' out/prove.log)))
done
echo "   $laws laws proven"

echo "== @noabort(strict) under CLEVER_TV=strict, trap sites"
CLEVER_TV=strict tools/clever.sh c core/testapi.clvr --require-noabort -o out/testapi.c
tools/clever.sh header core/testapi.clvr -o out/testapi.h
CLEVER_TV=strict "$HEAVY" tools/clever.sh c src/main.clvr --require-noabort --exe -o out/clever-rg
sites=$(tools/clever.sh checks src/main.clvr --target c 2>&1 | grep ' in ' | grep -cE 'in rg::(searchRange|nextMatchLine|lineAlone|fileOf)|in rgcore::' || true)
if [[ $sites != 0 ]]; then echo "$sites trap sites in the cores"; exit 1; fi
echo "   every @noabort(strict) obligation holds; no trap site in the cores (rgcore, the search task)"

echo "== unit tests"
clang -O2 -w -I out tests/core/unit.c out/testapi.c -o out/unit
python3 tests/core/unit.py out/unit 20000

echo "== against ripgrep ($(rg --version | head -1))"
if [[ $full == 1 ]]; then "$HEAVY" python3 tests/diff.py; else "$HEAVY" python3 tests/diff.py --quick; fi
echo "== all passed"
