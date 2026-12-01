#!/bin/bash
# sequential: wait for noiso coverage, then isolate coverage, then debug mutant sweep (one forge at a time)
W=/home/user/v4-core/research/network-risk/cycles/047/coverage-map
until [ -f $W/results/lcov_noiso.info ] || ! pgrep -f "forge coverage" >/dev/null; do sleep 5; done
sleep 3
cd $W/tree && { time forge coverage --ir-minimum --report lcov --isolate --no-match-test test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation > $W/logs/cov_iso.log 2>&1 ; } 2> $W/logs/cov_iso.time
mv $W/tree/lcov.info $W/results/lcov_iso.info
echo COVERAGE_DONE
cd $W/harness && python3 -I myrun.py ../tree2 ../results/mutants_debug.json debug run "" noiso,iso > $W/logs/sweep_debug.log 2>&1
echo SWEEP_DONE
