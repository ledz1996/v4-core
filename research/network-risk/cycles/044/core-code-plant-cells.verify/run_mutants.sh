#!/bin/sh
# Runs the verifier tests (vtest/) on every mutant tree, without --isolate.
cd "$(dirname "$0")"
mkdir -p logs
for m in "$@"; do
  FOUNDRY_TEST=vtest forge test --root mut/$m --no-match-contract CheatSemantics -vv > logs/$m.vtest.log 2>&1
  echo "== $m"; grep "^\[PASS\]\|^\[FAIL\|Compiler run failed" logs/$m.vtest.log | cut -c1-260 | sort | uniq
done
