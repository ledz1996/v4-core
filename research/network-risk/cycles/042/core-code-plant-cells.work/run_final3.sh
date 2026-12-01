#!/bin/bash
# Third part of the final runs: A3 enumeration at length 4 (all faces) again after the prefix option was added,
# then length 5 for the unit-equal and the truncating face, split over 16 forge runs by first symbol.
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615"
ENUM_LEN=4 forge test --root tree-ex $BIG --match-path 'test/cycle042/A3Enum*' -vv > logs/ex.A3Enum.len4.shared.log 2>&1; echo "A3 enum len4 exit $?"
FOUNDRY_FUZZ_RUNS=20000 forge test --root tree-ex --match-path 'test/cycle042/A3WindowFuzz*' -vv > logs/ex.A3WindowFuzz.shared.log 2>&1; echo "A3 window fuzz exit $?"
echo LEN4DONE
for p in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  ENUM_LEN=5 ENUM_PREFIX=$p forge test --root tree-ex $BIG --match-path 'test/cycle042/A3Enum*' --match-contract 'A3EnumSameUnit|A3EnumTrunc$' -vv > logs/ex.A3Enum.len5.p$p.log 2>&1; echo "A3 enum len5 prefix $p exit $?"
done
echo LEN5DONE
