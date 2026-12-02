#!/bin/bash
# cycle 051: all S1 and B3 series, one at a time (1 request/s, stop on first 429). Run from the work directory.
B=0x20ac670
for sh in S1 B3; do for e in 0 1 2; do for gn in 200000:49152 300000:65536 400000:81920; do
  g=${gn%%:*}; n=${gn##*:}
  f=results/series_${sh}_e${e}_${g}_${n}.json
  if [ -f $f ] && grep -q '"stored"' $f; then echo "skip $f"; continue; fi
  python3 -I harness/series.py tree/out raw results $sh $e $g $n $B > results/log_${sh}_e${e}_${g}_${n}.txt 2>&1
  tail -1 results/log_${sh}_e${e}_${g}_${n}.txt
  if grep -q "RATE LIMITED" results/log_${sh}_e${e}_${g}_${n}.txt; then echo STOP429; exit 3; fi
done; done; done
