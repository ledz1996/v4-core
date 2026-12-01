#!/bin/bash
# FEES=1 variant (block base fee and original fee fields, coinbase set, ArbSys arbBlockNumber stub) on every target,
# failures of the plain run first; one anvil at a time on port 8602
cd "$(dirname "$0")"
for n in 14152601 14152672 14152703 14153708 12725202 $(python3 -c "import json;print(' '.join(str(t[0]) for t in json.load(open('../out/ely_targets.json'))['targets']))"); do
  [ -f ../raw/99901-fees/$n.json ] || FEES=1 timeout 1800 python3 ely_replay.py $n 8602 >> ../out/ely_replay_fees.log 2>&1
done
