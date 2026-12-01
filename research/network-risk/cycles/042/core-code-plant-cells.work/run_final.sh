#!/bin/bash
# Final runs of the exercise tree under the repository's default compiler profile.
cd "$(dirname "$0")"
BIG="--no-block-gas-limit --gas-limit 18446744073709551615"
forge test --root tree-ex --match-path 'test/cycle042/A3NativeFace*' -vv > logs/ex.A3.shared.log 2>&1; echo "A3 shared exit $?"
forge test --root tree-ex --isolate --match-path 'test/cycle042/A3NativeFace*' -vv > logs/ex.A3.isolate.log 2>&1; echo "A3 isolate exit $?"
FOUNDRY_FUZZ_RUNS=20000 forge test --root tree-ex --match-path 'test/cycle042/A3WindowFuzz*' -vv > logs/ex.A3WindowFuzz.shared.log 2>&1; echo "A3 window fuzz exit $?"
ENUM_LEN=4 forge test --root tree-ex $BIG --match-path 'test/cycle042/A3Enum*' -vv > logs/ex.A3Enum.len4.shared.log 2>&1; echo "A3 enum len4 exit $?"
ENUM_LEN=3 forge test --root tree-ex $BIG --match-path 'test/cycle042/A1Enum*' -vv > logs/ex.A1Enum.len3.shared.log 2>&1; echo "A1 enum len3 exit $?"
echo FINALDONE
