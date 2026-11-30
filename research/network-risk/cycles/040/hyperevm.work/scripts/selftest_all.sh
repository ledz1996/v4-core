#!/bin/sh
# planted faults; four at a time. $1 = scratch dir
S=$1
for f in drop-binop drop-mstore drop-copy drop-tstore drop-log no-source; do echo "taint $f"; done > $S/jobs.txt
for n in 130 525 845 1004 1156 1427 1878 2146 2373 2609 2721 2722; do echo "drop $n"; done >> $S/jobs.txt
for n in 5 700 1500 2500; do echo "flip $n"; done >> $S/jobs.txt
xargs -P 4 -L 1 python3 scripts/selftest.py $S < $S/jobs.txt > out/selftest.log 2>&1
