"""For every fault of a library that a vector file passed (mutate.py output), look for operands in a candidate pool
that catch it. A fault forces outcome f at key (site, n, i); only a vector on which the unmodified build takes the
other outcome at that key can show it. Step 1 runs the counting build over the pool in chunks and collects up to K
vectors per key and outcome. Step 2 runs each faulty build on its candidates and keeps the first vector whose word
differs from the expected word. usage: kill.py <lib> <mut.json> <pool.txt> <pool.exp> <out.json> [--chunks 40] [--k 40] [--skip kill.json[,kill.json]]"""
import sys, os, json, subprocess, tempfile, collections, concurrent.futures as cf
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate
lib, mutf, pool, poolexp, out = sys.argv[1:6]
opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
chunks, K = int(opt('--chunks', '40')), int(opt('--k', '40'))
mut = json.load(open(mutf)); surv = [r for r in mut['records'] if not r['caught']]
if '--skip' in sys.argv:  # faults an earlier pool already caught
    done = set()
    for f in opt('--skip', '').split(','):
        done |= {(r['site'], r['n'], r['i'], r['force']) for r in json.load(open(f))['records'] if r['result'] == 'caught'}
    surv = [r for r in surv if (r['site'], r['n'], r['i'], r['force']) not in done]
lines = open(pool).read().split('\n'); exp = open(poolexp).read().split('\n')
if lines and lines[-1] == '': lines.pop()
tmp = tempfile.mkdtemp(dir=f'{W}/build/mtmp'); size = (len(lines) + chunks - 1) // chunks
cands = collections.defaultdict(list)
def chunk(c):
    part = lines[c * size:(c + 1) * size]
    if not part: return []
    f = os.path.join(tmp, f'c{c}.txt'); n = os.path.join(tmp, f'c{c}.new'); open(f, 'w').write('\n'.join(part) + '\n')
    subprocess.run([mutate.binary(lib), '-in', f, '-new', n], check=True, capture_output=True)
    r = [(int(a[1]), int(a[3]), int(a[4]), int(a[5]), c * size + int(a[0])) for a in (l.split() for l in open(n)) if len(a) == 6]
    os.remove(f); os.remove(n); return r
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(chunk, range(chunks)):
        for s, n, i, p, li in r:
            if len(cands[(s, n, i, p)]) < K: cands[(s, n, i, p)].append(li)
def attack(r):
    key = (r['site'], r['n'], r['i'], 1 - r['force']); c = cands.get(key, [])
    rec = {k: r[k] for k in ('site', 'n', 'i', 'force', 'where', 'func', 'kind', 'text', 'taken')}; rec['candidates'] = len(c)
    if not c: rec['result'] = 'no pool vector takes the other outcome'; return rec
    f = os.path.join(tmp, f"m{r['site']}_{r['n']}_{r['i']}_{r['force']}.txt"); res = f + '.res'
    open(f, 'w').write('\n'.join(lines[li] for li in c) + '\n')
    try:
        p = subprocess.run([mutate.binary(lib), '-in', f, '-res', res, '-fault', f"{r['site']}:{r['force']}:{r['n']}:{r['i']}"], capture_output=True, timeout=30)
        got = open(res).read().split('\n') if p.returncode == 0 else None
    except subprocess.TimeoutExpired:
        got = None
    if got is None:
        rec['result'] = 'caught'; rec['how'] = 'crash or no end'; rec['vector'] = lines[c[0]]; rec['candidateVectors'] = [lines[li] for li in c[:3]]
    else:
        d = [q for q, li in enumerate(c) if got[q] != exp[li]]
        if d: rec['result'] = 'caught'; rec['how'] = 'word'; rec['vector'] = lines[c[d[0]]]; rec['got'] = got[d[0]]; rec['want'] = exp[c[d[0]]]; rec['catching'] = len(d)
        else: rec['result'] = 'other outcome taken, no word differs'; rec['example'] = lines[c[0]]
    for x in (f, res):
        if os.path.exists(x): os.remove(x)
    return rec
with cf.ThreadPoolExecutor(4) as ex: recs = list(ex.map(attack, surv))
os.rmdir(tmp)
cnt = collections.Counter(r['result'] for r in recs)
json.dump({'lib': lib, 'pool': pool, 'passedBefore': len(surv), 'summary': dict(cnt), 'records': recs}, open(out, 'w'), indent=1)
print(lib, 'faults that passed before:', len(surv), dict(cnt))
