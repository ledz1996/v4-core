#!/bin/bash
# Instrument one ruint version and build the driver against it. A function that calls a rewritten function from a
# const context no longer compiles; the loop below removes `const` from exactly the functions rustc names (E0015)
# until the build passes. usage: build_rs.sh <version>
set -e
W=$(cd "$(dirname "$0")/.." && pwd); v=$1
python3 $W/scripts/rsinstr.py $W/dl/ruint-$v $W/build/ruint-$v-cov
rm -rf $W/build/rsdriver-$v; mkdir -p $W/build/rsdriver-$v; cp -r $W/scripts/rsdriver/src $W/build/rsdriver-$v/
sed "s#@RUINT@#../ruint-$v-cov#" $W/scripts/rsdriver/Cargo.toml.in > $W/build/rsdriver-$v/Cargo.toml
cd $W/build/rsdriver-$v
for round in $(seq 1 25); do
  CARGO_TARGET_DIR=$W/build/rstarget-$v cargo build --release > $W/build/rsdriver-$v/build.log 2>&1 && break
  python3 - "$W/build/rsdriver-$v/build.log" <<'PY'
import re, sys
log = open(sys.argv[1]).read(); fixed = 0; seen = set()
for m in re.finditer(r'error\[E0015\][^\n]*\n\s*--> ([^:\n]+):(\d+):\d+', log):
    f, ln = m.group(1), int(m.group(2))
    lines = open(f).read().split('\n')
    for k in range(ln - 1, -1, -1):
        if re.search(r'\bconst (unsafe )?fn\b', lines[k]):
            if (f, k) not in seen:
                seen.add((f, k)); lines[k] = re.sub(r'\bconst (unsafe )?fn\b', lambda q: (q.group(1) or '') + 'fn', lines[k]); open(f, 'w').write('\n'.join(lines)); fixed += 1
            break
        if re.search(r'^\s*(pub(\([a-z]+\))? )?(unsafe )?fn\b', lines[k]) or re.search(r'^\s*(pub )?const \w+\s*:', lines[k]): break
print('round: const removed from', fixed, 'functions')
if not fixed: print(log[-3000:]); sys.exit(1)
PY
done
tail -2 $W/build/rsdriver-$v/build.log
cp $W/build/rstarget-$v/release/rsdriver $W/build/rsdriver-$v.bin && echo built $v
