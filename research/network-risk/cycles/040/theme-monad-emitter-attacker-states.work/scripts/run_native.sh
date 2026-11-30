#!/bin/bash
# 20,000 end-to-end scenarios per path through Monad's interpreter and native compiler (hxf), seeds fixed.
cd "$(dirname "$0")/.."
for k in siteB donate exout; do
  python3 -I scripts/nat40.py $k 20000 6100 > out/native/nat-$k-s6100.log 2>&1
done
