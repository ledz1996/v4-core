#!/bin/bash
# every 10 minutes run tip20.py on Tempo captures that have no tip20 file yet (proof window is about 5,000 blocks)
cd "$(dirname "$0")"
for i in $(seq 1 "$1"); do
  for f in ../raw/4217/[0-9]*.json; do n=$(basename $f .json); [ -f ../raw/4217/tip20_$n.json ] || timeout 300 python3 tip20.py $f >> ../out/tip20.log 2>&1; done
  sleep 600
done
