#!/bin/bash
# Cell settle-subtraction under A3: scenarios in both modes, then the enumeration.
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615 --memory-limit 8589934592"
forge test --root tree-ex --match-path 'test/cycle043/A3Fee.t.sol' -vv > logs/ex.A3Fee.shared.log 2>&1; echo "A3Fee shared exit $?"
forge test --root tree-ex --isolate --match-path 'test/cycle043/A3Fee.t.sol' -vv > logs/ex.A3Fee.isolate.log 2>&1; echo "A3Fee isolate exit $?"
ENUM_LEN=4 forge test --root tree-ex $BIG --match-path 'test/cycle043/A3FeeEnum.t.sol' -vv > logs/ex.A3FeeEnum.len4.shared.log 2>&1; echo "A3FeeEnum len4 exit $?"
ENUM_LEN=4 ENUM_NOFORCE=1 forge test --root tree-ex $BIG --match-path 'test/cycle043/A3FeeEnum.t.sol' -vv > logs/ex.A3FeeEnum.len4.noforce.shared.log 2>&1; echo "A3FeeEnum len4 noforce exit $?"
for p in 0 1 2 3 4 5 6 7 8 9 10 11 12; do
  ENUM_LEN=5 ENUM_PREFIX=$p forge test --root tree-ex $BIG --match-path 'test/cycle043/A3FeeEnum.t.sol' -vv > logs/ex.A3FeeEnum.len5.p$p.log 2>&1; echo "A3FeeEnum len5 prefix $p exit $?"
done
echo A3DONE
