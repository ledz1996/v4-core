"""Run pyevm.py (or a copy named with --evm) on the old VM tests of ethereum/legacytests (Constantinople/VMTests).
Each file gives raw bytecode in exec.code and, when the run must succeed, the full expected storage in post and the
expected return data in out. A file without post states that the run must end in an exceptional halt or run out of gas.
pyevm.py has no gas, so a test that fails only through gas shows up as a difference and is triaged afterwards."""
import json, os, sys, argparse, hashlib, collections, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..'); OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
def load_evm(path):
    sys.path.insert(0, OPD); spec = importlib.util.spec_from_file_location('pyevm_under_test', path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
def num(x): return int(x, 16)
def run_file(evm, path, max_steps):
    j = json.load(open(path)); name = next(iter(j)); t = j[name]; ex = t['exec']
    rec = {'test': name}
    if t.get('callcreates'): return {**rec, 'status': 'skip', 'why': 'test records calls instead of running them'}
    codes = {}; bal = {}; st = {}
    for a, acc in t['pre'].items():
        ai = num(a); codes[ai] = bytes.fromhex(acc['code'][2:]); bal[ai] = num(acc['balance'])
        for k, v in acc['storage'].items(): st[(ai, num(k))] = num(v)
    me = num(ex['address']); codes[me] = bytes.fromhex(ex['code'][2:])
    w = evm.World(codes, bal); w.storage = st; w.max_steps = max_steps
    try:
        try: ok, ret = w.run(me, me, num(ex['caller']), num(ex['value']), bytes.fromhex(ex['data'][2:]), False, 0)
        except evm.Halt as e: ok, ret = False, b''; rec['halt'] = str(e)
    except NotImplementedError as e: return {**rec, 'status': 'skip', 'why': 'reference cannot run it: ' + str(e).split(' at pc')[0]}
    except TimeoutError: return {**rec, 'status': 'skip', 'why': 'reference cannot run it: step limit', 'expectsFailure': 'post' not in t}
    rec['ops'] = sorted(w.ops); rec['expectsFailure'] = 'post' not in t; rec['gasGiven'] = ex['gas']
    if 'post' not in t:
        rec['status'] = 'pass' if not ok else 'diff'
        if ok: rec['diffs'] = [{'expected': 'exceptional halt or out of gas', 'got': 'success'}]
        return rec
    diffs = []
    if not ok: diffs.append({'expected': 'success', 'got': 'halt: ' + rec.get('halt', 'revert')})
    else:
        got = {}
        for (a, k), v in w.storage.items():
            if v: got.setdefault(a, {})[k] = v
        for a, acc in t['post'].items():
            exp = {num(k): num(v) for k, v in acc['storage'].items() if num(v)}; g = got.get(num(a), {})
            for k in sorted(set(exp) | set(g)):
                if exp.get(k, 0) != g.get(k, 0): diffs.append({'account': a, 'slot': hex(k), 'expected': hex(exp.get(k, 0)), 'got': hex(g.get(k, 0))})
        for a in got:
            if f'0x{a:040x}' not in t['post']: diffs.append({'account': f'0x{a:040x}', 'expected': 'no storage', 'got': 'storage'})
        if ret != bytes.fromhex(t['out'][2:]): diffs.append({'what': 'return data', 'expected': t['out'], 'got': '0x' + ret.hex()})
    rec['status'] = 'diff' if diffs else 'pass'
    if diffs: rec['diffs'] = diffs
    return rec
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--evm', default=os.path.join(OPD, 'pyevm.py')); ap.add_argument('--out', required=True); ap.add_argument('--max-steps', type=int, default=300_000)
    a = ap.parse_args(); evm = load_evm(a.evm); recs = []
    for r in json.load(open(os.path.join(W, 'out/fetch-legacy-vm.json'))):
        if r['http'] != 200: continue
        rec = run_file(evm, os.path.join(W, r['path']), a.max_steps); rec['dir'] = r['dir']; rec['file'] = r['name']; recs.append(rec)
    c = collections.Counter(r['status'] for r in recs)
    summ = {'evm': os.path.relpath(a.evm, W), 'evmSha256': hashlib.sha256(open(a.evm, 'rb').read()).hexdigest(), 'files': len(recs), 'status': dict(c),
            'skipReasons': dict(collections.Counter(r['why'] for r in recs if r['status'] == 'skip')),
            'perDir': {d: dict(collections.Counter(r['status'] for r in recs if r['dir'] == d)) for d in sorted({r['dir'] for r in recs})}}
    json.dump({'summary': summ, 'records': recs}, open(a.out, 'w')); print(json.dumps(summ, indent=1))
    for r in recs:
        if r['status'] == 'diff': print(r['dir'], r['file'], r.get('gasGiven'), json.dumps(r['diffs'])[:260])
if __name__ == '__main__': main()
