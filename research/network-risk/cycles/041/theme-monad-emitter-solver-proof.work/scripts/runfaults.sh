#!/bin/sh
# usage: runfaults.sh <out.json> ; plants every fault of prove41.FAULTS, one per run; each must come back sat
cd "$(dirname "$0")/.."
for f in $(python3 -I -c "import sys; sys.path.insert(0,'scripts'); import prove41; print(' '.join(prove41.FAULTS))"); do
  timeout 400 python3 -I scripts/prove41.py out/model/dump-h1.json "$1" --timeout 120 --inline96 direct --fault $f
done
