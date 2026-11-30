"""Scenarios of a native exact-output batch whose swap step halted with no gas left under the 30,000,000 gas the script gives a
step (exact-input control swaps of about 2^126 units that walk about 2,800 empty bitmap words): rerun with a step gas of
4,000,000,000 and compare with fresh40.py again. usage: python3 -I natrecheck.py <nat json>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, cases40 as K
d = json.load(open(sys.argv[1])); res = {'file': os.path.basename(sys.argv[1]), 'mismatches': len(d['mismatches']), 'haltedNoGas': 0, 'rerun': 0, 'rerunEqualFresh': 0, 'rerunEnginesSame': 0, 'other': [], 'maxSteps': 0, 'maxGas': 0}
todo = []
for m in d['mismatches']:
    if m['kind'] == 'native differs from fresh arithmetic' and len(m['diffs']) == 1 and m['diffs'][0].startswith("('swap status', 'halt', True"): res['haltedNoGas'] += 1; todo.append(m)
    else: res['other'].append({k: m[k] for k in ('i', 'tag', 'kind')} | {'diffs': m.get('diffs')})
for k in range(0, len(todo), 100):
    part = todo[k:k + 100]; scs = []; meta = []
    for m in part:
        sc = bytearray.fromhex(m['script']); sc[52:60] = (4_000_000_000).to_bytes(8, 'big')
        inp = bytes(sc[64:64 + int.from_bytes(sc[60:64], 'big')])
        zfo = bool(int.from_bytes(inp[4 + 160:4 + 192], 'big')); amt = int.from_bytes(inp[4 + 192:4 + 224], 'big'); amt = amt - (1 << 256) if amt >> 255 else amt; lim = int.from_bytes(inp[4 + 224:4 + 256], 'big')
        scs.append(H.scen('g%d' % m['i'], bytes(sc))); meta.append((zfo, amt, lim))
    out = H.parse(H.run(H.world(K.POOL_STORAGE), ''.join(scs), 'recheck-%d' % k))
    for r, (zfo, amt, lim) in zip(out, meta):
        nat = H.fields(r['native']); sw = [s for s in nat['steps'] if s[0] == 'step'][0]; pool = K.pool_model()
        try:
            d0, d1, _ = F.swap(pool, zfo, amt, lim, 1); exp = '%064x' % (((d0 & ((1 << 128) - 1)) << 128) | (d1 & ((1 << 128) - 1))); ok = True
        except F.Revert: ok = False; exp = None
        ext = [s for s in nat['steps'] if s[0] == 'step'][1:]
        want = [pool['price'] | ((pool['tick'] & 0xffffff) << 160) | (pool['fee'] << 208), pool['fg0'], pool['fg1'], pool['L']] if ok else None
        eq = (sw[1] == 'success') == ok and (not ok or (sw[2] == exp and all(e[2] == '%064x' % wv for e, wv in zip(ext, want))))
        res['rerun'] += 1; res['rerunEqualFresh'] += int(eq); res['rerunEnginesSame'] += int(r['same'])
        res['maxSteps'] = max(res['maxSteps'], len(pool.get('steps', []))); res['maxGas'] = max(res['maxGas'], 4_000_000_000 - sw[3])
json.dump(res, open(sys.argv[1].replace('.json', '-recheck.json'), 'w'), indent=1); print(res)
