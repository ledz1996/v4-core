#!/bin/bash
# Usage: finalize.sh <tag>. Snapshots the census outputs (complete block records only), runs the analysis, the literal
# census with its planted fault, the parent link check, writes out/coverage.json, builds the research file and validates it.
W=$(dirname $(dirname $(realpath $0))); cd $W; tag=$1; S=out/snap-$tag; rm -rf $S; mkdir -p $S
for d in out/run-old? out/run-shufA? out/run-shufBa? out/run-shufC? out/run-rec?; do
  [ -f $d/c41.txt ] || continue
  python3 - $d/c41.txt $S/$(basename $d).txt <<'P'
import sys
# keep only blocks whose record is complete (ends with its H line); a block's lines are written in one piece
src, dst = sys.argv[1], sys.argv[2]
data = open(src, 'rb').read(); cut = data.rfind(b'\nH ')
if cut < 0: open(dst, 'wb').write(b''); sys.exit()
end = data.find(b'\n', cut + 1)
open(dst, 'wb').write(data[:end + 1] if end >= 0 else data[:cut + 1])
P
done
python3 scripts/analyse.py out/an-$tag.json $S/*.txt > out/an-$tag.log 2>&1 || { echo analyse failed; tail -5 out/an-$tag.log; exit 1; }
python3 scripts/litcensus.py out/lit-$tag.json ../../040/theme-producer-evidence-substitutes.work/out/mega-classified.json $S/*.txt > out/lit-$tag.log 2>&1
LFAULT=1 python3 scripts/litcensus.py out/lit-fault.json - $S/*.txt > /dev/null 2>&1
python3 scripts/analyse.py out/an-zero23678.json out/run-zero23678/c41.txt > out/an-zero23678.log 2>&1
python3 scripts/megalink.py out/megalink-$tag.json $S/*.txt > out/megalink-$tag.log 2>&1
python3 - $tag <<'P'
import json, glob, os, sys
runs = []
for d in sorted(glob.glob('out/run-*')):
    r = {'run': os.path.basename(d)}
    for k in ('client-before.json', 'client-after.json'):
        try: r[k[:-5]] = json.load(open(d + '/' + k))['result']
        except Exception: r[k[:-5]] = None
    try:
        st = [json.loads(l)['status'] for l in open(d + '/results.jsonl')]
        r['results'] = {s: st.count(s) for s in set(st)}
    except Exception: pass
    f = 'out/snap-%s/%s.txt' % (sys.argv[1], os.path.basename(d))
    if os.path.exists(f): r['blockRecords'] = sum(1 for l in open(f) if l.startswith('H '))
    runs.append(r)
json.dump({'tag': sys.argv[1], 'runs': runs, 'kinds': {'old and shufA': '22892: bit0, bit255, plus1, minus1; 22921: bit0, bit255, plus1; 23678: bit0, bit255, plus1; no cap',
           'shufBa': '22892: plus1, minus1, bit255; 22921: bit0, bit255; 23678: bit0; no cap', 'shufC': 'as shufBa with a cap of 16 planted executions per site and block', 'rec': 'recorder only, no plants (C41_CAP=0)'},
           'order': 'run-old: the 2,816 lowest block numbers of the inherited list, in three interleaved parts; shuf: the other blocks of raw/mega-pm-all.blocks.txt shuffled with random.Random(4141)'}, open('out/coverage.json', 'w'), indent=1)
P
python3 scripts/build_research.py out/an-$tag.json out/lit-$tag.json out/megalink-$tag.json && python3 /home/user/v4-core/research/network-risk/tools/validate.py research /home/user/v4-core/research/network-risk/cycles/041/high-throughput.research.json
