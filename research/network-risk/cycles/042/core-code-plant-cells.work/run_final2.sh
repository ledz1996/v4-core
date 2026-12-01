#!/bin/bash
# Second part of the final runs, after the legacy face was added: default compiler profile.
cd "$(dirname "$0")"
until grep -q FINALDONE logs/run_final.log; do sleep 5; done
BIG="--no-block-gas-limit --gas-limit 18446744073709551615"
forge test --root tree-ex --match-path 'test/cycle042/A3NativeFace*' -vv > logs/ex.A3.shared.log 2>&1; echo "A3 shared exit $?"
forge test --root tree-ex --isolate --match-path 'test/cycle042/A3NativeFace*' -vv > logs/ex.A3.isolate.log 2>&1; echo "A3 isolate exit $?"
FOUNDRY_FUZZ_RUNS=20000 forge test --root tree-ex --match-path 'test/cycle042/A3WindowFuzz*' -vv > logs/ex.A3WindowFuzz.shared.log 2>&1; echo "A3 window fuzz exit $?"
ENUM_LEN=4 forge test --root tree-ex $BIG --match-path 'test/cycle042/A3Enum*' -vv > logs/ex.A3Enum.len4.shared.log 2>&1; echo "A3 enum len4 exit $?"
echo PART2DONE
ENUM_LEN=5 forge test --root tree-ex $BIG --match-path 'test/cycle042/A3Enum*' --match-contract 'A3EnumSameUnit|A3EnumTrunc$' -vv > logs/ex.A3Enum.len5.shared.log 2>&1; echo "A3 enum len5 (same unit, truncating) exit $?"
echo PART3DONE
