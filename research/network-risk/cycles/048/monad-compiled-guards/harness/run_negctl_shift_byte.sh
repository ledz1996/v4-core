#!/bin/sh
# negative controls of z3_shift_byte.py: each run must report sat > 0
cd "$(dirname "$0")/.."
for pair in bound:bounded_rax carry:literal_shift fill:literal_shift word:general_shift signedshr:general_shift countlive:general_shift norestore:general_shift avxmask:avx_shift byteswap:byte bytehigh:byte; do
  n=${pair%%:*}; s=${pair##*:}
  echo "== negctl $n ($s)"
  python3 -I harness/z3_shift_byte.py --negctl $n --only $s 2>&1 | grep -E "^TOTAL|FAIL" | head -3 | cut -c1-400
done
