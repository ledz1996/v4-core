#!/bin/bash
# run from tree/: each halmos job separately, solver timeout 600 s per assertion query
for f in check_NEG_compress check_compress check_NEG_swapFee check_swapFee check_NEG_mlpt check_mlpt; do
  echo "== halmos --match-contract HalmosSym --function $f --solver-timeout-assertion 600000"
  timeout 2400 halmos --match-contract HalmosSym --function $f --solver-timeout-assertion 600000 2>&1 \
    | grep -E "Counterexample|p_[a-z]+_|\[PASS\]|\[FAIL\]|TIMEOUT|ERROR|Symbolic test result|unknown" | sed 's/\x1b\[[0-9;]*m//g'
done
