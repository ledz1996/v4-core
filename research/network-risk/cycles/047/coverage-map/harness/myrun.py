# usage: python3 -I myrun.py <tree> <results.json> <debug|default> [dry|run] [ids,comma] [modes: noiso,iso]
import json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from myspec import M
ORIG = '/home/user/v4-core/src'
TREE, OUT, PROFILE = sys.argv[1], sys.argv[2], sys.argv[3]
MODE = sys.argv[4] if len(sys.argv) > 4 else 'run'
ONLY = set(sys.argv[5].split(',')) if len(sys.argv) > 5 and sys.argv[5] else None
MODES = sys.argv[6].split(',') if len(sys.argv) > 6 else ['noiso', 'iso']
RELATION = 'test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation'
LOGDIR = os.path.join(os.path.dirname(os.path.abspath(OUT)), '..', 'logs', 'mutants'); os.makedirs(LOGDIR, exist_ok=True)

def build(m):
    lines = open(os.path.join(ORIG, m['file'])).read().split('\n')
    hits = [i for i, l in enumerate(lines) if m['anchor'] in l]
    if len(hits) <= m['nth']: raise RuntimeError('anchor %r nth %d not found in %s' % (m['anchor'], m['nth'], m['file']))
    base = hits[m['nth']]; nl = list(lines); o, n = [], []
    for off, old, rep in m['edits']:
        i = base + off; ol = lines[i]
        if old is None: nl[i] = ''
        else:
            if old not in ol: raise RuntimeError('old %r not in %s:%d' % (old, m['file'], i + 1))
            nl[i] = ol.replace(old, rep, 1)
        o.append(ol.strip()); n.append(nl[i].strip())
    return base + 1, '\n'.join(nl), ' \\n '.join(o), (' \\n '.join(n) if any(n) else '(line(s) deleted)')

def run(iso):
    env = dict(os.environ); env['FOUNDRY_FUZZ_RUNS'] = '1000'; env['FOUNDRY_FUZZ_SEED'] = '0x4444'
    if PROFILE == 'debug': env['FOUNDRY_PROFILE'] = 'debug'
    cmd = ['forge', 'test', '--fail-fast', '--no-match-test', RELATION] + (['--isolate'] if iso else [])
    t = time.time()
    try:
        r = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True, timeout=2400); out = r.stdout + r.stderr; rc = r.returncode
    except subprocess.TimeoutExpired:
        out, rc = 'TIMEOUT', -9
    dt = time.time() - t
    if 'Compiler run failed' in out or ('Error' in out and 'Suite result' not in out and 'FAIL' not in out and out != 'TIMEOUT'):
        st = 'invalid'
    elif out == 'TIMEOUT': st = 'timeout'
    elif rc == 0 and 'Suite result: FAILED' not in out: st = 'survived'
    else: st = 'killed'
    killers = []
    for mm in re.finditer(r'\[FAIL[^\n]*?\]\s+(\w+)\(', out):
        if mm.group(1) not in killers: killers.append(mm.group(1))
    if st == 'killed' and not killers:
        for mm in re.finditer(r'FAIL[^\n]*?(setUp|test\w+)', out):
            if mm.group(1) not in killers: killers.append(mm.group(1))
    npass = sum(int(x) for x in re.findall(r'Suite result: \w+\. (\d+) passed', out))
    pre = ('FOUNDRY_PROFILE=debug ' if PROFILE == 'debug' else '') + 'FOUNDRY_FUZZ_RUNS=1000 FOUNDRY_FUZZ_SEED=0x4444 '
    return dict(status=st, killers=killers[:3], tests_passed_before_stop=npass, secs=round(dt, 1), cmd=pre + ' '.join(cmd)), out

res = json.load(open(OUT)) if os.path.exists(OUT) else {}
for idx, m in enumerate(M):
    mid = 'K%03d' % (idx + 1)
    line, text, o, n = build(m)
    if MODE == 'dry':
        print(mid, m['draft_id'], m['cat'], m['file'], line, m['iso'], '|', o[:80], '=>', n[:80]); continue
    if ONLY and mid not in ONLY: continue
    e = res.get(mid, dict(id=mid, draft_id=m['draft_id'], category=m['cat'], file='src/' + m['file'], line=line, original=o, mutated=n, note=m['note'], runs={}))
    p = os.path.join(TREE, 'src', m['file']); orig_text = open(os.path.join(ORIG, m['file'])).read()
    for mode in MODES:
        iso = mode == 'iso'
        if iso and not m['iso']: continue
        key = PROFILE + '_' + mode
        if key in e['runs']: continue
        open(p, 'w').write(text)
        try: r, out = run(iso)
        finally: open(p, 'w').write(orig_text)
        e['runs'][key] = r; res[mid] = e
        open(os.path.join(LOGDIR, '%s_%s.log' % (mid, key)), 'w').write(out[-5000:])
        json.dump(res, open(OUT, 'w'), indent=1)
        print(mid, m['cat'], m['file'], line, key, r['status'], r['killers'][:2], r['secs'], flush=True)
# restore check
for m in M:
    a = open(os.path.join(ORIG, m['file'])).read(); b = open(os.path.join(TREE, 'src', m['file'])).read()
    assert a == b, 'tree not restored: ' + m['file']
