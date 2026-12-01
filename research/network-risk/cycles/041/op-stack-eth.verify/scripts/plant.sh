#!/bin/bash
# plant.sh <name> <file-rel> <python-replace-old> <python-replace-new>
# Copies ruint-1.20.0 to a scratch dir, replaces one exact string once, builds the harness
# with r20 pointed at the copy, runs the vectors and prints the r20 mismatch count.
set -e
V=$(cd "$(dirname "$0")/.." && pwd); S=${SCRATCH:?}; name=$1
rm -rf $S/plant/$name; mkdir -p $S/plant/$name
cp -r $V/src-crates/ruint-1.20.0 $S/plant/$name/ruint
python3 -I - "$S/plant/$name/ruint/src/$2" "$3" "$4" <<'PY'
import sys; p, o, n = sys.argv[1:]; t = open(p).read(); assert t.count(o) >= 1, "pattern"; open(p, "w").write(t.replace(o, n, 1))
PY
cp -r $V/harness $S/plant/$name/h; rm -rf $S/plant/$name/h/target
sed -i "s#path = \"../src-crates/ruint-1.20.0\"#path = \"$S/plant/$name/ruint\"#; s#\.\./src-crates#$V/src-crates#g" $S/plant/$name/h/Cargo.toml
(cd $S/plant/$name/h && cargo build --release -q 2>&1 | tail -3)
$S/plant/$name/h/target/release/vharness < $V/vec/vectors.txt > $S/plant/$name/out.txt
python3 -I $V/scripts/compare.py $V/vec/vectors.txt $V/vec/expected.go.txt $S/plant/$name/out.txt | sed -n 2p | python3 -c "import sys;t=sys.stdin.read();print('$name', 'CAUGHT' if \"'r20'\" in t else 'MISSED', t[:400])"
