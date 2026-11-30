"""Measure the harness with planted faults.
 taint faults  : FAULT in {drop-binop, drop-mstore, drop-copy, drop-tstore, drop-log, no-source}; caught when the perturbation replay
                 (out/perturb-40.json, made by the replica node) contradicts the faulty classification more often than it contradicts the baseline.
 dropped tx    : DROP_TX=n for 12 seeded n; caught when the chain check reports a break or the final words differ from eth_getStorageAt.
 flipped read  : one SLOAD value changed in one trace; caught by the chain check.
Usage: selftest.py <scratch dir>"""
import sys, os, json, subprocess, random
S = sys.argv[1]
P = [r for r in json.load(open('out/perturb-40.json')) if 'variants' in r]
store = json.load(open('raw/storage-O-52640000.json'))
def contradictions(vfile):
    V = {v['id']: v for v in json.load(open(vfile))['versions']}
    under = over = 0
    for r in P:
        v = V.get(r['version'])
        if v is None or v['slot'] != r['slot']: continue
        fine = [r['variants'].get(k) for k in ('xor1', 'plus2^-10', 'xor2^128')]
        anyv = set(r['variants'].values())
        if v['class'] not in ('log',) and r['class'] == 'log' and 'logs' in anyv: under += 1     # taint lost a flow the node shows
        if v['class'] == 'log' and 'logs' not in anyv: over += 1
    return under, over
def run(env, tag):
    e = dict(os.environ); e.update(env)
    subprocess.run([sys.executable, 'scripts/analyze.py', f'{S}/{tag}'], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    s = json.load(open(f'{S}/{tag}-summary.json'))
    V = json.load(open(f'{S}/{tag}-versions.json'))['versions']
    fin = {v['slot']: v['value'] for v in V if v['live']}
    mism = sum(1 for s_, x in fin.items() if store.get(s_, '0x0') != x) + sum(1 for s_, x in store.items() if int(x, 16) and s_ not in fin)
    return s, mism
if __name__ == '__main__':
    mode = sys.argv[2]
    if mode == 'taint':
        base = contradictions('out/taint-versions.json')
        res = {'baseline': {'lostFlow': base[0], 'extraFlow': base[1]}}
        f = sys.argv[3]
        s, mism = run({'FAULT': f}, 'f-' + f)
        u, o = contradictions(f'{S}/f-{f}-versions.json')
        live = s['liveNonzero']; logn = sum(c.get('log', 0) for c in live.values())
        res[f] = {'lostFlow': u, 'extraFlow': o, 'liveLogWords': logn, 'caught': u > base[0] + 3}
        json.dump(res, open(f'out/selftest-taint-{f}.json', 'w'), indent=1); print(json.dumps(res))
    elif mode == 'drop':
        n = int(sys.argv[3])
        s, mism = run({'DROP_TX': str(n)}, f'd-{n}')
        res = {'dropped': n, 'breaks': s['breaks'], 'badLogChecks': s['bad'], 'finalMismatch': mism, 'caught': s['breaks'] > 0 or mism > 0}
        json.dump(res, open(f'out/selftest-drop-{n}.json', 'w')); print(json.dumps(res))
    elif mode == 'pmflip':
        n = int(sys.argv[3])
        s, mism = run({'FAULT': 'flip-pm-sload', 'FLIP_AT': str(n)}, f'p-{n}')
        res = {'pmReadFlippedIn': n, 'breaks': s['breaks'], 'finalMismatch': mism, 'caught': s['breaks'] > 0 or mism > 0}
        json.dump(res, open(f'out/selftest-pmflip-{n}.json', 'w')); print(json.dumps(res))
    elif mode == 'flip':
        n = int(sys.argv[3])
        s, mism = run({'FAULT': 'flip-sload', 'FLIP_AT': str(n)}, f'x-{n}')
        res = {'flippedIn': n, 'breaks': s['breaks'], 'finalMismatch': mism, 'caught': s['breaks'] > 0 or mism > 0}
        json.dump(res, open(f'out/selftest-flip-{n}.json', 'w')); print(json.dumps(res))
