#!/bin/sh
# negative controls of z3_cmp.py (quick layout sample of the named section): each run must report sat > 0
cd "$(dirname "$0")/.."
for pair in signed:LT unsigned:SLT swapped:GT droplimb:LT skipcarry:LT imm32:LT zfabove:LT eqlimb:EQ nonegate:ISZERO xorzero:flag-survival; do
  n=${pair%%:*}; s=${pair##*:}
  echo "== negctl $n ($s)"
  python3 -I harness/z3_cmp.py --negctl $n --only $s --quick 2>&1 | grep -E "^TOTAL|FAIL" | head -3 | cut -c1-420
done
