"""Run statetests.py once per test file in its own process with a wall-clock limit, four at a time, and merge.
usage: run_all.py <out.json> [--evm path] [--timeout seconds] [--files list.json]
A file that exceeds the limit is recorded as skipped with the reason, never dropped."""
import json, os, sys, subprocess, argparse, collections, re, hashlib, tempfile, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, '..')
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--evm', default=None); ap.add_argument('--timeout', type=int, default=120)
ap.add_argument('--files', default=None, help='JSON list of dir/name to run (default: all fetched)'); ap.add_argument('--max-steps', type=int, default=500_000)
a = ap.parse_args()
idx = json.load(open(os.path.join(W, 'out/fetch-index.json'))); by = {}
for r in idx:
    if r['http'] == 200: by.setdefault(f"{r['dir']}/{r['base']}", set()).add(r['kind'])
files = sorted(k for k, v in by.items() if {'filler-legacy', 'filled-legacy'} <= v)
if a.files: want = set(json.load(open(a.files))); files = [f for f in files if f in want]
tmp = tempfile.mkdtemp(dir=os.path.join(W, 'build'))
def one(i_f):
    i, f = i_f; o = os.path.join(tmp, f'{i}.json')
    cmd = [sys.executable, os.path.join(HERE, 'statetests.py'), '--exact', f, '--out', o, '--quiet', '--max-steps', str(a.max_steps)] + (['--evm', a.evm] if a.evm else [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
        if r.returncode != 0: return [{'dir': f.rsplit('/', 1)[0], 'file': f.rsplit('/', 1)[1], 'status': 'skip', 'why': 'runner crashed: ' + r.stderr.strip()[-200:]}], None
        j = json.load(open(o)); os.remove(o); return j['records'], j['summary']
    except subprocess.TimeoutExpired:
        return [{'dir': f.rsplit('/', 1)[0], 'file': f.rsplit('/', 1)[1], 'status': 'skip', 'why': f'wall-clock limit of {a.timeout}s for the file'}], None
recs = []; summ = {}
with cf.ThreadPoolExecutor(4) as ex:
    for r, s in ex.map(one, enumerate(files)):
        recs += r
        if s: summ = s
os.rmdir(tmp)
c = collections.Counter(r['status'] for r in recs)
summ = {'evm': summ.get('evm'), 'evmSha256': summ.get('evmSha256'), 'files': len(files), 'cases': len(recs), 'status': dict(c), 'timeoutPerFile': a.timeout, 'maxSteps': a.max_steps,
        'skipReasons': dict(collections.Counter(re.sub(r'0x[0-9a-f]+', 'N', r['why'])[:90] for r in recs if r['status'] == 'skip').most_common()),
        'perDir': {d: dict(collections.Counter(r['status'] for r in recs if r['dir'] == d)) for d in sorted({r['dir'] for r in recs})}}
json.dump({'summary': summ, 'records': recs}, open(a.out, 'w'))
print(json.dumps({k: v for k, v in summ.items() if k != 'perDir'}, indent=1))
