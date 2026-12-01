#!/bin/bash
# Cell settle-subtraction under A3, enumeration continued: length 4 without forced sends (13 slices), length 5 (169 slices).
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615 --memory-limit 8589934592"
forge build --root tree-ex > logs/tree-ex.build2.log 2>&1
mkdir -p logs/a3enum4nf logs/a3enum5
for p in $(seq 0 12); do
  ENUM_LEN=4 ENUM_NOFORCE=1 ENUM_PREFIX=$p forge test --root tree-ex $BIG --match-path 'test/cycle043/A3FeeEnum.t.sol' -vv > logs/a3enum4nf/p$p.log 2>&1 || echo "A3FeeEnum len4 noforce prefix $p exit nonzero"
done
echo LEN4NFDONE
for p in $(seq 13 181); do
  ENUM_LEN=5 ENUM_PREFIX=$p forge test --root tree-ex $BIG --match-path 'test/cycle043/A3FeeEnum.t.sol' -vv > logs/a3enum5/p$p.log 2>&1 || echo "A3FeeEnum len5 prefix $p exit nonzero"
done
echo A3BDONE
