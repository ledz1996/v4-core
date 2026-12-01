#!/bin/sh
# verify (and reduce) every transition file of a directory once; results appended to <dir>/verdicts.jsonl.
# A file whose replay needs a slot outside the watch set cannot be decided: its verdict line (range, missing slot) is kept
# and the capture file, which still holds every blind proof, is removed to save space; its sha256 is logged first.
D="$1"; cd "$(dirname "$0")/.."
touch "$D/verdicts.jsonl" "$D/removed.sha256"
for f in "$D"/3*.json; do
  [ -e "$f" ] || continue
  b=$(basename "$f")
  grep -q "\"file\": \"$b\"" "$D/verdicts.jsonl" || python3 scripts/arcverify.py --reduce "$f" >> "$D/verdicts.jsonl"
  if grep "\"file\": \"$b\"" "$D/verdicts.jsonl" | grep -q '"incomplete"'; then sha256sum "$f" >> "$D/removed.sha256"; rm -f "$f"; fi
done
