#!/bin/bash
# Runs the baseline and the nine mutants, two trees at a time.
cd "$(dirname "$0")"
printf "%s\n" tree-base tree-m112 tree-m112inv tree-m113 tree-m361 tree-m360u tree-m360i tree-m358 tree-m359 tree-m285 | xargs -P 2 -n 1 ./run_tree.sh
echo ALLDONE > logs/mutants.done
