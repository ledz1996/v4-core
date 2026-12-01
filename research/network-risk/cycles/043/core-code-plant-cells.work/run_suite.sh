#!/bin/bash
# Usage: run_suite.sh <tree> <isolate|shared>
# Runs the whole suite of a private tree (default profile, as the repository configures it) and writes
# logs/<tree>.<mode>.json, .err and .summary. isolate adds --isolate, as the repository's CI does.
cd "$(dirname "$0")"
t=$1; mode=$2; flag=""; [ "$mode" = isolate ] && flag="--isolate"
forge test --root $t $flag --json > logs/$t.$mode.json 2> logs/$t.$mode.err
echo "exit $?" >> logs/$t.$mode.err
python3 summarize.py logs/$t.$mode.json > logs/$t.$mode.summary 2>&1
