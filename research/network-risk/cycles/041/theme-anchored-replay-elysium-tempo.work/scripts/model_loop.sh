#!/bin/bash
# every 10 minutes run the source-level model (model/replay.py) on Tempo captures it has not seen, inside the proof window
cd "$(dirname "$0")/model"
for i in $(seq 1 "$1"); do
  for f in ../../raw/4217/[0-9]*.json; do n=$(basename $f .json); [ -d ../../raw/model/4217/c41-$n ] || timeout 300 python3 replay.py 4217 $n --tag c41 > /dev/null 2>> ../../out/model_loop.err; done
  sleep 600
done
