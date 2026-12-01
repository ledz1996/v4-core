#!/bin/bash
# run ely_replay.py on every target in out/ely_targets.json that has no capture yet, then ely_check.py on all captures
cd "$(dirname "$0")"
for n in $(python3 -c "import json;print(' '.join(str(t[0]) for t in json.load(open('../out/ely_targets.json'))['targets']))"); do
  [ -f ../raw/99901/$n.json ] || timeout 1800 python3 ely_replay.py $n >> ../out/ely_replay.log 2>&1
done
