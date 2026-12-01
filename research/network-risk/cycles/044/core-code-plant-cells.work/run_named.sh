#!/bin/bash
# The test named in prereg.json for each mutant, alone, with --isolate and without. Output: logs/named.<mutant>.<mode>.log
cd "$(dirname "$0")"
run() { # mutant contract test
  for mode in isolate shared; do
    flag=""; [ "$mode" = isolate ] && flag="--isolate"
    forge test --root tree-$1 $flag --match-contract "^$2\$" --match-test "^$3" > logs/named.$1.$mode.log 2>&1
    echo "$1 $mode $2.$3: $(grep -cE '^\[PASS' logs/named.$1.$mode.log) pass, $(grep -E '^\[FAIL' logs/named.$1.$mode.log | sort -u | wc -l) fail $(grep -E '^\[FAIL' logs/named.$1.$mode.log | sort -u | head -1 | cut -c1-90)"
  done
}
run m112 PoolManagerTest test_take_failsWithNoLiquidity
run m112inv PoolManagerTest test_take_failsWithNoLiquidity
run m113 SyncTest test_settle_withStartingBalance
run m361 SyncTest test_settle_twice_doesNotApplyDelta
run m360u SyncTest test_settle_payOnBehalf
run m360i SyncTest test_settle_payOnBehalf
run m358 SyncTest test_settle_balanceInPool_shouldNotApplyDelta
run m359 SyncTest test_settle_balanceInPool_shouldNotApplyDelta
run m285 SyncTest test_sync_balanceIsNonzero
