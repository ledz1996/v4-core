import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from spec import M
ORIG = '/home/user/v4-core/src'
TREE = sys.argv[1]            # e.g. tree2
OUT = sys.argv[2]             # results json
PROFILE = sys.argv[3]         # debug | default
MODE = sys.argv[4] if len(sys.argv) > 4 else 'both'   # both | dry | only-iso
ONLY = set(sys.argv[5].split(',')) if len(sys.argv) > 5 else None
RELATION = 'test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation'

def build(m):
    p = os.path.join(ORIG, m['file'])
    lines = open(p).read().split('\n')
    hits = [i for i, l in enumerate(lines) if m['anchor'] in l]
    if len(hits) <= m['nth']:
        raise RuntimeError('anchor not found %s %r nth %d (hits %d)' % (m['file'], m['anchor'], m['nth'], len(hits)))
    base = hits[m['nth']]
    orig, new = [], []
    nl = list(lines)
    for off, old, rep in m['edits']:
        i = base + off
        ol = lines[i]
        if old is None:
            nl[i] = ''
        else:
            if old not in ol:
                raise RuntimeError('old %r not in line %d of %s: %r' % (old, i + 1, m['file'], ol))
            nl[i] = ol.replace(old, rep, 1)
        orig.append(ol.strip()); new.append(nl[i].strip())
    return base + 1, '\n'.join(nl), ' \\n '.join(orig), ' \\n '.join(new) if any(new) else '(line(s) deleted)'

def run(iso):
    env = dict(os.environ)
    if PROFILE == 'debug':
        env['FOUNDRY_PROFILE'] = 'debug'
        env['FOUNDRY_FUZZ_RUNS'] = '1000'
    cmd = ['forge', 'test', '--no-match-test', RELATION] + (['--isolate'] if iso else [])
    t = time.time()
    try:
        r = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True, timeout=1500)
        out = r.stdout + r.stderr; rc = r.returncode
    except subprocess.TimeoutExpired as e:
        out = 'TIMEOUT'; rc = -9
    dt = time.time() - t
    if 'Compiler run failed' in out or re.search(r'^Error', out, re.M) and 'Tests passed' not in out and 'Suite result' not in out:
        status = 'invalid'
    elif out == 'TIMEOUT':
        status = 'killed(timeout)'
    elif rc == 0:
        status = 'survived'
    else:
        status = 'killed'
    names = []
    for mm in re.finditer(r'\[FAIL[^\n]*?\]\s+(\w+)\(', out):
        if mm.group(1) not in names: names.append(mm.group(1))
    if status == 'killed' and not names:
        for mm in re.finditer(r'FAIL[^\n]*?(test\w+)', out):
            if mm.group(1) not in names: names.append(mm.group(1))
    return dict(status=status, killers=names[:3], n_failed=len(names), secs=round(dt, 1),
                cmd=('FOUNDRY_PROFILE=%s ' % PROFILE if PROFILE == 'debug' else '') + ('FOUNDRY_FUZZ_RUNS=1000 ' if PROFILE == 'debug' else '') + ' '.join(cmd)), out

SKIP=set(open(os.path.join(os.path.dirname(__file__),'skip_ids.txt')).read().split()) if os.path.exists(os.path.join(os.path.dirname(__file__),'skip_ids.txt')) else set()
results = json.load(open(OUT)) if os.path.exists(OUT) else {}
ORDER={'a':0,'e':1,'b':2,'c':3,'d':4}
for idx, m in sorted(enumerate(M), key=lambda t:(ORDER[t[1]['cat']],t[0])):
    mid = 'M%03d' % (idx + 1)
    line, text, orig, new = build(m)
    if MODE == 'dry':
        print(mid, m['cat'], m['file'], line, '|', orig[:90], '=>', new[:90]); continue
    if ONLY and mid not in ONLY: continue
    if mid in SKIP: continue
    entry = results.get(mid, dict(id=mid, category=m['cat'], file='src/' + m['file'], line=line, original=orig, mutated=new, note=m['note']))
    p = os.path.join(TREE, 'src', m['file'])
    orig_text = open(os.path.join(ORIG, m['file'])).read()
    modes = [('noiso', False)] + ([('iso', True)] if m['iso'] else [])
    if MODE == 'only-iso': modes = [x for x in modes if x[0] == 'iso']
    for name, iso in modes:
        key = PROFILE + '_' + name
        if key in entry.get('runs', {}): continue
        open(p, 'w').write(text)
        try:
            res, out = run(iso)
        finally:
            open(p, 'w').write(orig_text)
        entry.setdefault('runs', {})[key] = res
        open(os.path.join(os.path.dirname(OUT) or '.', 'logs', '%s_%s.log' % (mid, key)), 'w').write(out[-6000:])
        print(mid, m['cat'], m['file'], line, key, res['status'], res['killers'], res['secs'], flush=True)
        results[mid] = entry
        json.dump(results, open(OUT, 'w'), indent=1)
