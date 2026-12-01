#!/bin/bash
# Run the cycle 43 exercise files against mutated copies of src/PoolManager.sol, to show the harness sees each line.
# tree-exm-<mutant> = tree-ex2 (src unchanged, cycle043 tests) with src/PoolManager.sol taken from tree-<mutant>.
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615 --memory-limit 8589934592"
for m in m112 m113 m361 m360u; do
  t=tree-exm-$m
  rm -rf $t; cp -a tree-ex2 $t
  cp tree-$m/src/PoolManager.sol $t/src/PoolManager.sol
  cp harness/FeeWorld.sol harness/A3Fee.t.sol harness/A2Rebase.t.sol harness/A2Enum.t.sol harness/Kit43.sol harness/A2World.sol $t/test/cycle043/
  forge build --root $t > logs/$t.build.log 2>&1
  forge test --root $t --match-path 'test/cycle043/A2Rebase.t.sol' > logs/exm.$m.A2Rebase.shared.log 2>&1
  forge test --root $t --isolate --match-path 'test/cycle043/A2Rebase.t.sol' > logs/exm.$m.A2Rebase.isolate.log 2>&1
  ENUM_LEN=2 forge test --root $t $BIG --match-path 'test/cycle043/A2Enum.t.sol' -vv > logs/exm.$m.A2Enum.len2.shared.log 2>&1
  forge test --root $t --match-path 'test/cycle043/A3Fee.t.sol' > logs/exm.$m.A3Fee.shared.log 2>&1
  forge test --root $t --isolate --match-path 'test/cycle043/A3Fee.t.sol' > logs/exm.$m.A3Fee.isolate.log 2>&1
  echo "$m done"
done
echo EXMDONE
