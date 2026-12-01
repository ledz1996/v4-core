"""Plant one fault per (site, divisor limbs, loop index, forced outcome) in a counting build and run a vector file
through it. A fault forces one carry, borrow or condition to a constant in one context; forcing a carry to 0 is a
dropped carry, forcing an add-back test to false is a skipped add-back, forcing a digit test is a digit off by one.
A fault is caught when at least one output word differs from the expected file, or the run crashes or does not end.
usage: mutate.py <lib> <vectors.txt> <expected.txt> <out.json> [--keys cov.json[,cov.json]] [--only faults.json] [--timeout s]
The keys come from the coverage files given (default: the lib's battery coverage). Output: one record per fault."""
import sys, os, json, subprocess, tempfile, concurrent.futures as cf
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fine
def binary(lib):
    if lib.startswith('u256-'): return f'{W}/build/{lib}/driver.bin'  # faults keyed by (site, divisor limbs, limb index); the u256j builds add the digit position and are used for the coverage listing only
    if lib.startswith('ruint-'): return f"{W}/build/rsdriver-{lib[6:]}.bin"
    return f'{W}/build/{lib}.bin'
def run_fault(lib, vec, exp_lines, fault, timeout):
    s, n, i, f = fault
    with tempfile.NamedTemporaryFile(dir=f'{W}/build/mtmp', suffix='.res', delete=False) as t: res = t.name
    try:
        p = subprocess.run([binary(lib), '-in', vec, '-res', res, '-fault', f'{s}:{f}:{n}:{i}'], capture_output=True, timeout=timeout)
        if p.returncode != 0: return {'caught': True, 'how': 'no end' if p.returncode == 3 else 'crash', 'differing': None}
        got = open(res).read().split('\n')
        d = [k for k, (a, b) in enumerate(zip(got, exp_lines)) if a != b]
        return {'caught': bool(d), 'how': 'word' if d else None, 'differing': len(d), 'first': d[:3]}
    except subprocess.TimeoutExpired:
        return {'caught': True, 'how': 'no end', 'differing': None}
    finally:
        if os.path.exists(res): os.remove(res)
if __name__ == '__main__':
    lib, vec, expf, out = sys.argv[1:5]
    opt = lambda k, d=None: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    covs = opt('--keys', f'{W}/out/cov-{lib}-battery.json').split(','); timeout = float(opt('--timeout', '60'))
    sites = fine.sites_of(lib); agg, _ = fine.load(covs); exp_lines = open(expf).read().split('\n')
    if opt('--only'):
        faults = [tuple(x) for x in json.load(open(opt('--only')))]
    else:
        faults = [(k[0], k[1], k[2], f) for k in sorted(agg) if k[0] in sites and sites[k[0]]['reach'] and sites[k[0]]['used'] and sites[k[0]]['kind'] not in ('mul', 'count') for f in (0, 1)]
    def one(ft):
        r = run_fault(lib, vec, exp_lines, ft, timeout); s = sites[ft[0]]
        return {'site': ft[0], 'n': ft[1], 'i': ft[2], 'force': ft[3], 'where': s['where'], 'func': s['func'], 'kind': s['kind'], 'text': s['text'][:100],
                'taken': agg.get((ft[0], ft[1], ft[2]), [0, 0]), **r}
    with cf.ThreadPoolExecutor(4) as ex: recs = list(ex.map(one, faults))
    caught = sum(r['caught'] for r in recs)
    json.dump({'lib': lib, 'vectors': vec, 'faults': len(recs), 'caught': caught, 'passed': len(recs) - caught, 'records': recs}, open(out, 'w'), indent=1)
    print(f"{lib}: {len(recs)} faults planted, {caught} caught, {len(recs) - caught} passed ({os.path.basename(vec)})")
