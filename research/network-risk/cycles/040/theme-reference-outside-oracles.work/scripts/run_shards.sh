#!/bin/sh
# usage: run_shards.sh <evm.py or ''> <out prefix> [extra args]; runs 4 shards in parallel and merges them
cd "$(dirname "$0")/.."
EVM="$1"; PFX="$2"; shift 2
for i in 0 1 2 3; do
  if [ -n "$EVM" ]; then python3 scripts/statetests.py --evm "$EVM" --shard $i/4 --out "$PFX.shard$i.json" "$@" > "$PFX.shard$i.log" 2>&1 &
  else python3 scripts/statetests.py --shard $i/4 --out "$PFX.shard$i.json" "$@" > "$PFX.shard$i.log" 2>&1 & fi
done
wait
python3 scripts/merge_shards.py "$PFX"
