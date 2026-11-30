import sys, json
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from rpc import rpc
TR = open(__file__.rsplit('/', 1)[0] + '/lit_tracer.js').read()
bn = int(sys.argv[2]); url = sys.argv[1]
for fault in ('false', 'true'):
    r = rpc(url, 'debug_traceBlockByNumber', [hex(bn), {"tracer": TR.replace('FAULTPUSH13', fault), "timeout": "300s"}], 400, 1)
    tot = {'n': 0, 'resync': 0, 'mism': 0, 'chk': 0, 'keys': 0, 'wide': 0, 'ad': 0, 'err': 0}
    cl = {}
    for t in r:
        x = t.get('result')
        if not isinstance(x, dict): tot['err'] += 1; print(json.dumps(t)[:300]); continue
        for k in ('n', 'resync', 'mism', 'chk'): tot[k] += x[k]
        tot['keys'] += len(x['m']); tot['ad'] += len(x['ad'])
        for k, v in x['m'].items():
            a, pc, w, c = k.split(':'); cl[w + ':' + c] = cl.get(w + ':' + c, 0) + v[0]
    print(url, bn, 'fault', fault, len(r), tot, cl)
