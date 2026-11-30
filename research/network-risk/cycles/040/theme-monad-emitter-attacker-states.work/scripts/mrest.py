"""Whole-block streams from the shipped emitter for blocks given on the command line (no execution): equal to the clang
listing or not, or the emit kind that is not wired in this unit. Also writes the stream text of every block that emits.
usage: python3 -I mrest.py <out.json> <block> [...]"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC, hx40 as H
out = {}
for b in [int(x, 16) for x in sys.argv[2:]]:
    t0 = time.time()
    try:
        P = MC.prepare(b, os.path.join(H.W, 'out', 'model', 'tables.json'))
        out[hex(b)] = {'equal': P['equal'], 'gccLines': P['gccLines'], 'clangLines': P['clangLines'], 'kind': P['kind'], 'sites': [x for x in P['per'] if x[2]], 'stream': P['gl'], 'sec': round(time.time() - t0, 1)}
    except Exception as e:
        out[hex(b)] = {'error': '%s: %s' % (type(e).__name__, str(e)[:160]), 'sec': round(time.time() - t0, 1)}
    print(hex(b), {k: v for k, v in out[hex(b)].items() if k not in ('stream', 'sites')}, flush=True)
    json.dump(out, open(sys.argv[1], 'w'), indent=1)
