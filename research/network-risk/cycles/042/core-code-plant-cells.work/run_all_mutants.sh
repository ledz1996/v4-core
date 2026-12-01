#!/bin/bash
cd "$(dirname "$0")"
./run_suite.sh tree-base shared
for m in m112 m113 m361 m360u m360i m358 m359 m285; do
  ./run_suite.sh tree-$m isolate
  ./run_suite.sh tree-$m shared
done
echo ALLDONE > logs/mutants.done
