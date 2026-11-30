"""Run the review's reference interpreter (tools/opdiff/pyevm.py, or a copy of it named with --evm) on the
Ethereum project's state tests and compare the storage it leaves with the storage the test authors wrote down.

Inputs, both from ethereum/legacytests (fetched by fetch_fillers.py):
  filler  src/LegacyTests/Cancun/GeneralStateTestsFiller/<dir>/<name>Filler.{yml,json}  -> the "expect" section (expected storage)
  filled  Cancun/GeneralStateTests/<dir>/<name>.json                                    -> pre-state with compiled code, transaction data, gas, value
The filler says what must come out. The filled file supplies the bytecode the Ethereum project's own
toolchain compiled from the filler, so no compiler is needed here.

pyevm.py has no gas. A test whose expected storage depends on gas cannot pass and is reported as a
difference like any other; triage of differences is a separate step (triage.py)."""
import json, os, sys, re, argparse, hashlib, importlib.util, threading
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
OPD = os.path.join(W, '..', '..', '..', 'tools', 'opdiff')
FORKS = ['Frontier', 'Homestead', 'EIP150', 'EIP158', 'Byzantium', 'Constantinople', 'ConstantinopleFix', 'Istanbul', 'Berlin', 'London', 'Merge', 'Shanghai', 'Cancun', 'Prague']
ALIAS = {'Paris': 'Merge'}


def load_evm(path):
    sys.path.insert(0, OPD)
    spec = importlib.util.spec_from_file_location('pyevm_under_test', path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def num(x):
    if isinstance(x, int): return x
    x = str(x).strip().replace('_', '')
    if x == '': return 0
    if x.lower().startswith('0x') or x.lower().startswith('-0x'): return int(x, 16)
    if re.fullmatch(r'[0-9a-fA-F]+', x) and re.search(r'[a-fA-F]', x): return int(x, 16)  # bare hex such as fa11ed; the filled pre-state of MCOPY_memory_expansion_cost shows 0xfa11ed for it
    return int(x)


def addr(x):
    x = str(x).strip().lower()
    if x.startswith('0x'): x = x[2:]
    return int(x, 16)


def net_matches(spec, fork='Cancun'):
    """'>=Cancun', 'Cancun', '<Berlin', '>=Istanbul<London' ..."""
    spec = spec.strip(); fi = FORKS.index(fork)
    parts = re.findall(r'(>=|<=|>|<)?\s*([A-Za-z0-9]+)', spec)
    if not parts: return False
    for opr, name in parts:
        name = ALIAS.get(name, name)
        if name not in FORKS: return None
        i = FORKS.index(name)
        ok = {'': fi == i, '>=': fi >= i, '<=': fi <= i, '>': fi > i, '<': fi < i}[opr or '']
        if not ok: return False
    return True


def idx_matches(sel, i, labels):
    """sel: -1, an int, ':label x', 'a-b', or a list of those. labels: index -> label of the filled test."""
    if isinstance(sel, list): return any(idx_matches(s, i, labels) for s in sel)
    if isinstance(sel, int): return sel == -1 or sel == i
    s = str(sel).strip()
    if s.startswith(':label'): return labels.get(i) == s.split(None, 1)[1].strip() if len(s.split(None, 1)) > 1 else False
    m = re.fullmatch(r'(\d+)-(\d+)', s)
    if m: return int(m.group(1)) <= i <= int(m.group(2))
    try: v = int(s, 0)
    except ValueError: raise ValueError(f'index selector {sel!r}')
    return v == -1 or v == i


def read_filler(path):
    txt = open(path, encoding='utf-8').read()
    if path.endswith('.json'):
        d = json.loads(txt)
    else:
        import yaml
        d = yaml.load(txt, Loader=yaml.BaseLoader)  # every scalar stays a string: no octal or boolean guessing
    name = next(k for k in d if not k.startswith('//'))
    return name, d[name]


def expected_for(filler, d, g, v, labels):
    """Expected storage per account for one (data, gas, value) index triple under Cancun. Returns list of dicts (one per matching expect entry)."""
    out = []
    for e in filler.get('expect', []):
        nets = e.get('network', [])
        if isinstance(nets, str): nets = [nets]
        ms = [net_matches(n) for n in nets]
        if None in ms: raise ValueError(f'network {nets}')
        if not any(ms): continue
        ix = e.get('indexes', {}) or {}
        if not (idx_matches(ix.get('data', -1), d, labels) and idx_matches(ix.get('gas', -1), g, labels) and idx_matches(ix.get('value', -1), v, labels)): continue
        res = {}
        for a, body in (e.get('result') or {}).items():
            if not isinstance(body, dict): continue
            ent = {}
            if 'storage' in body:
                st = body['storage'] or {}
                ent['storage'] = {num(k): num(val) for k, val in st.items() if str(val).strip().upper() != 'ANY'}
                ent['any'] = [num(k) for k, val in st.items() if str(val).strip().upper() == 'ANY']
            if 'shouldnotexist' in body: ent['shouldnotexist'] = True
            res[addr(a)] = ent
        out.append({'result': res, 'expectException': e.get('expectException')})
    return out


class Unsupported(Exception):
    pass


def run_one(evm, pre, tx, d, g, v, max_steps):
    codes = {}; bal = {}; world_storage = {}
    for a, acc in pre.items():
        ai = addr(a); codes[ai] = bytes.fromhex(acc['code'][2:]); bal[ai] = num(acc['balance'])
        for k, val in acc.get('storage', {}).items(): world_storage[(ai, num(k))] = num(val)
    if not tx.get('to'): raise Unsupported('contract creation transaction')
    w = evm.World(codes, bal); w.storage = world_storage; w.max_steps = max_steps
    sender = addr(tx['sender']); to = addr(tx['to'])
    data = bytes.fromhex(tx['data'][d][2:]); value = num(tx['value'][v])
    try:
        ok, ret = w.call(sender, to, value, data, False, 0)
    except NotImplementedError as e:
        raise Unsupported(str(e).split(' at pc')[0])
    except TimeoutError:
        raise Unsupported('step limit')
    except RecursionError:
        raise Unsupported('python recursion limit')
    st = {}
    for (a, k), val in w.storage.items():
        if val: st.setdefault(a, {})[k] = val
    return ok, st, w


def process(evm, filler_path, filled_path, max_steps, want_ops=False):
    """Yields one record per (data, gas, value) case of the Cancun post section."""
    fname, filler = read_filler(filler_path)
    filled = json.load(open(filled_path)); tname = next(iter(filled)); t = filled[tname]
    labels = {int(k): str(v).replace(':label', '').strip() for k, v in (t.get('_info', {}).get('labels') or {}).items()}
    tx = t['transaction']
    for p in t['post'].get('Cancun', []):
        ix = p['indexes']; d, g, v = ix['data'], ix['gas'], ix['value']
        rec = {'test': tname, 'd': d, 'g': g, 'v': v, 'label': labels.get(d)}
        if p.get('expectException'):
            rec['status'] = 'skip'; rec['why'] = 'transaction is invalid by design (' + p['expectException'] + ')'; yield rec; continue
        fillerNote = None
        try:
            exps = expected_for(filler, d, g, v, labels)
        except ValueError as e:
            exps = []; fillerNote = f'filler not understood: {e}'
        if not exps and fillerNote is None: fillerNote = 'no expect entry of the filler covers this case under Cancun'
        try:
            ok, st, w = run_one(evm, t['pre'], tx, d, g, v, max_steps)
        except Unsupported as e:
            rec['status'] = 'skip'; rec['why'] = 'reference cannot run it: ' + str(e); yield rec; continue
        # full storage of every account, for the comparison with the execution specification (compare_spec.py)
        rec['storage'] = {f'{a:040x}': {hex(k): hex(val) for k, val in sorted(m.items())} for a, m in sorted(st.items())}
        rec['topLevelOk'] = ok; rec['ops'] = sorted(w.ops)
        if fillerNote:
            rec['status'] = 'skip'; rec['why'] = fillerNote; yield rec; continue
        diffs = []; checked = 0
        for e in exps:
            for a, ent in e['result'].items():
                if 'storage' not in ent: continue
                checked += 1
                got = dict(st.get(a, {})); exp = {k: val for k, val in ent['storage'].items() if val}
                for k in ent['any']: got.pop(k, None)
                if got != exp:
                    for k in sorted(set(got) | set(exp)):
                        if got.get(k, 0) != exp.get(k, 0): diffs.append({'account': f'{a:040x}', 'slot': hex(k), 'expected': hex(exp.get(k, 0)), 'got': hex(got.get(k, 0))})
        rec['accountsChecked'] = checked
        if checked == 0: rec['status'] = 'skip'; rec['why'] = 'expect entry states no storage'
        elif diffs: rec['status'] = 'diff'; rec['diffs'] = diffs; rec['gasLimit'] = tx['gasLimit'][g]
        else: rec['status'] = 'pass'
        yield rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--evm', default=os.path.join(OPD, 'pyevm.py'))
    ap.add_argument('--out', required=True)
    ap.add_argument('--max-steps', type=int, default=500_000)
    ap.add_argument('--only', default=None, help='substring of dir/name')
    ap.add_argument('--exact', default=None, help='dir/name of one file')
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--shard', default='0/1', help='i/n: take every n-th file starting at i')
    a = ap.parse_args()
    si, sn = map(int, a.shard.split('/')); import time
    evm = load_evm(a.evm)
    idx = json.load(open(os.path.join(W, 'out/fetch-index.json')))
    by = {}
    for r in idx:
        if r['http'] == 200: by.setdefault((r['dir'], r['base']), {})[r['kind']] = r
    recs = []; files = 0; nofiles = []
    for fi, ((d, b), k) in enumerate(sorted(by.items())):
        if fi % sn != si: continue
        if a.only and a.only not in f'{d}/{b}': continue
        if a.exact and a.exact != f'{d}/{b}': continue
        if 'filler-legacy' not in k or 'filled-legacy' not in k: nofiles.append(f'{d}/{b}'); continue
        files += 1; t0 = time.time(); n0 = len(recs)
        try:
            for rec in process(evm, os.path.join(W, k['filler-legacy']['path']), os.path.join(W, k['filled-legacy']['path']), a.max_steps):
                rec['dir'] = d; rec['file'] = b; recs.append(rec)
        except Exception as e:  # loader failure: counted, never silently dropped
            recs.append({'dir': d, 'file': b, 'status': 'skip', 'why': f'loader error: {type(e).__name__}: {e}'[:300]})
        if time.time() - t0 > 5: print(f'slow {d}/{b} {time.time() - t0:.0f}s {len(recs) - n0} cases', file=sys.stderr, flush=True)
    import collections
    c = collections.Counter(r['status'] for r in recs)
    summ = {'evm': os.path.relpath(a.evm, W), 'evmSha256': hashlib.sha256(open(a.evm, 'rb').read()).hexdigest(), 'files': files, 'cases': len(recs), 'status': dict(c),
            'skipReasons': dict(collections.Counter(re.sub(r'0x[0-9a-f]+', 'N', r['why'])[:90] for r in recs if r['status'] == 'skip').most_common()),
            'perDir': {d: dict(collections.Counter(r['status'] for r in recs if r['dir'] == d)) for d in sorted({r['dir'] for r in recs})}}
    json.dump({'summary': summ, 'records': recs}, open(a.out, 'w'))
    if not a.quiet: print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    sys.setrecursionlimit(20000); threading.stack_size(512 * 1024 * 1024)
    t = threading.Thread(target=main); t.start(); t.join()
