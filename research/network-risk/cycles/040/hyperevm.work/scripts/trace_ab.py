"""Compare replica A and replica B traces. For transactions whose digest differs, fetch the B trace, check that it equals the A trace
after removing REVERT steps that only B reports, and write a merged trace (B steps, A exit flags) to raw/trace-M."""
import sys, gzip, json, hashlib, os
sys.path.insert(0, 'scripts')
from rpc import *
tr = open('scripts/ctrace.js').read()
a = json.load(open('raw/trace-index-A.json')); b = json.load(open('raw/trace-index-B.json'))
d = [h for h in a if a[h].get('sha256') != b[h].get('sha256')]
os.makedirs('raw/trace-B', exist_ok=True); os.makedirs('raw/trace-M', exist_ok=True)
rep = []; ok = 0
for h in d:
    p = f'raw/trace-B/{h}.txt.gz'
    if os.path.exists(p): bt = gzip.open(p, 'rt').read()
    else:
        bt = call('B', 'debug_traceTransaction', [h, {'tracer': tr, 'timeout': '300s'}], 300)
        with gzip.open(p, 'wt') as f: f.write(bt)
    assert hashlib.sha256(bt.encode()).hexdigest() == b[h]['sha256']
    at = gzip.open(f'raw/trace/{h}.txt.gz', 'rt').read().split(' '); bl = bt.split(' ')
    m = []; i = 0; flags = 0
    for j, t in enumerate(bl):
        if t.startswith('fd(') and j + 1 < len(bl) and bl[j + 1] == '!' and (i >= len(at) or at[i] != t):
            m.append(t); continue
        if at[i] != t:
            assert at[i][0] == '<' and t[0] == '<' and at[i].split(':')[0] == t.split(':')[0], (h, at[i], t)
            m.append(at[i]); flags += 1
        else: m.append(t)
        i += 1
    assert i == len(at)
    with gzip.open(f'raw/trace-M/{h}.txt.gz', 'wt') as f: f.write(' '.join(m))
    same = flags == 0; ok += same
    rep.append({'tx': h, 'extraRevertSteps': len(m) - len(at), 'exitFlagDifferences': flags, 'equalAfterRemovingRevertSteps': same})
out = {'identical': len(a) - len(d), 'differing': len(d), 'differingEqualAfterNormalisation': ok, 'detail': rep,
       'note': 'replica B (revm 29) reports the REVERT step to the tracer before the fault callback, replica A (revm 43) reports only the fault callback; one CREATE2 exit flag differs in 0xb0afec13'}
json.dump(out, open('out/trace-AB-compare.json', 'w'), indent=1); print(out['identical'], out['differing'], ok)
