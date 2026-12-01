#!/bin/bash
# usage: campaign.sh <label> <MODEL> <PFEE> <seed> <runs> <depth> [--isolate]
cd "$(dirname "$0")/../tree"
rm -rf cache/invariant
label=$1; shift
export MODEL=$1 PFEE=$2 FOUNDRY_INVARIANT_RUNS=$4 FOUNDRY_INVARIANT_DEPTH=$5
seed=$3; iso=$6
start=$(date +%s)
forge test --match-test invariant_all --fuzz-seed $seed $iso -vv > ../logs/$label.log 2>&1
rc=$?
echo "$label model=$MODEL pfee=$PFEE seed=$seed runs=$4 depth=$5 iso=${iso:-none} rc=$rc secs=$(( $(date +%s)-start )) $(grep -E "^\[(PASS|FAIL)" ../logs/$label.log | head -1)"
