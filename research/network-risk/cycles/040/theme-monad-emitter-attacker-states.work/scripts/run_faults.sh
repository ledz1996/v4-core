#!/bin/bash
# planted faults for the two model chains; each run uses the fixed seed 4900 / 5900
cd "$(dirname "$0")/.."
for f in wide-high-limb-dropped q96-as-q95 rounding-inverted mulmod-literal-cross-term-dropped stale-entry-slot wide-top-limb-always-zero; do
  python3 -I scripts/mB.py 400 4900 $f > out/model/mB-$f.log 2>&1
done
for f in feegrowth-quotient-128-bits sstore-value-is-quotient-only shift-128-takes-one-limb stale-entry-slot sload-key-high-limb-dropped; do
  python3 -I scripts/mD.py 400 5900 $f > out/model/mD-$f.log 2>&1
done
