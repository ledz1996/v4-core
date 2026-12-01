#!/bin/bash
# Cell unlock-close under A2: scenarios in both modes, then the independent enumeration at length 3 and 4.
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615 --memory-limit 8589934592"
forge build --root tree-ex2 > logs/tree-ex2.build.log 2>&1
forge test --root tree-ex2 --match-path 'test/cycle043/A2Rebase.t.sol' -vv > logs/ex.A2Rebase.shared.log 2>&1; echo "A2Rebase shared exit $?"
forge test --root tree-ex2 --isolate --match-path 'test/cycle043/A2Rebase.t.sol' -vv > logs/ex.A2Rebase.isolate.log 2>&1; echo "A2Rebase isolate exit $?"
mkdir -p logs/a2enum3 logs/a2enum4
for p in $(seq 0 24); do
  ENUM_LEN=3 ENUM_PREFIX=$p forge test --root tree-ex2 $BIG --match-path 'test/cycle043/A2Enum.t.sol' -vv > logs/a2enum3/p$p.log 2>&1 || echo "A2Enum len3 prefix $p exit nonzero"
done
echo LEN3DONE
for p in $(seq 25 649); do
  ENUM_LEN=4 ENUM_PREFIX=$p forge test --root tree-ex2 $BIG --match-path 'test/cycle043/A2Enum.t.sol' -vv > logs/a2enum4/p$p.log 2>&1 || echo "A2Enum len4 prefix $p exit nonzero"
done
echo A2DONE
