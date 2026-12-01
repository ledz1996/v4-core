import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpt import *
fault = sys.argv[2] if len(sys.argv) > 2 else None
lc = json.load(open('out/lc_fu2.json')); top = lc['finalized_exec']
hs = [json.loads(l) for l in open(sys.argv[1])]
byn = {int(h['number'], 16): h for h in hs}
if fault == 'mid_header_gasused':
    h = byn[26529000]; h['gasUsed'] = hex(int(h['gasUsed'], 16) + 1)
n = top['block_number']; want = top['block_hash']; found = {}
while n >= 26527059:
    h = byn[n]; hh, nf = header_hash(h); hh = '0x' + hh.hex()
    if hh != want:
        print(json.dumps({'broken_at': n, 'want': want, 'got': hh, 'fault': fault})); sys.exit(0)
    found[n] = hh; want = h['parentHash']; n -= 1
exp = {26527059: '0x9673c97d5f76e94ba107d2b892a34e21f03ace62ae8b6b5a860027d35aad1864', 26527155: '0x5573d4fb9804e52e8d56e9ab2ab26c62644cd3ab132dc3f22e32849c1df27404'}
print(json.dumps({'fault': fault, 'headers_linked': len(found), 'from': top, 'reached': {k: {'hash': found[k], 'equals_cycle40': found[k] == v} for k, v in exp.items()}}, indent=1))
