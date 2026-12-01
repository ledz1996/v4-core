# From raw files: which case ids were answered (and agreed) per client build.  usage: python3 answered.py <target> <runid>[,<runid>...] <cases.jsonl>
import sys, os, json, glob
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
target, runids, casefile = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
cases = {c['id']: c for c in (json.loads(l) for l in open(casefile))}
def norm(x):
    if 'result' in x and x['result'] is not None:
        return ['return', x['result'][2:]]
    e = x.get('error') or {}
    d = e.get('data')
    if isinstance(d, str) and d.startswith('0x'):
        return ['revert', d[2:]]
    if 'revert' in (e.get('message') or '').lower() or e.get('code') == 3:
        return ['revert', '']
    return ['error', json.dumps(e)[:300]]
per = {}        # client -> {id: [agree, differ]}
allc = {}
diffs = []
blocks = {}
nfiles = 0
for runid in runids:
    for f in sorted(glob.glob(os.path.join(ROOT, 'raw', target, runid, 'batch_*.resp.json'))):
        nfiles += 1
        calls = json.load(open(f.replace('.resp.json', '.calls.json')))
        blocks[calls['block']] = blocks.get(calls['block'], 0) + 1
        try:
            j = json.loads(open(f, 'rb').read())
        except Exception:
            continue
        if not isinstance(j, list):
            continue
        byid = {x.get('id'): x for x in j}
        c1, c2 = (byid.get(900001) or {}).get('result'), (byid.get(900002) or {}).get('result')
        client = str(c1) if c1 == c2 else 'mixed/unknown'
        for c in calls['calls']:
            x = byid.get(c['id'])
            if x is None:
                continue
            g = norm(x)
            if g[0] == 'error':
                continue
            ok = g == cases[c['id']]['expect']
            for key, store in ((client, per), ('ALL', allc)):
                d = store.setdefault(key, {}) if store is per else store
                e = d.setdefault(c['id'], [0, 0])
                e[0 if ok else 1] += 1
            if not ok:
                diffs.append({'id': c['id'], 'fn': c['fn'], 'expect': cases[c['id']]['expect'], 'got': g, 'client': client, 'file': os.path.relpath(f, ROOT)})
out = {'target': target, 'runids': runids, 'raw_files': nfiles, 'distinct_blocks': len(blocks), 'cases_answered': len(allc),
       'answers_agreeing': sum(v[0] for v in allc.values()), 'answers_differing': sum(v[1] for v in allc.values()),
       'answers_per_case_min_median_max': (lambda s: [s[0], s[len(s) // 2], s[-1]] if s else None)(sorted(v[0] + v[1] for v in allc.values())),
       'per_client': {k: {'cases': len(v), 'answers_agree': sum(x[0] for x in v.values()), 'answers_differ': sum(x[1] for x in v.values())} for k, v in per.items()},
       'diffs': diffs[:200], 'answered_ids': sorted(allc), 'answered_ids_per_client': {k: sorted(v) for k, v in per.items()}}
json.dump(out, open(os.path.join(ROOT, 'results', '%s.answered.json' % target), 'w'))
print(json.dumps({k: v for k, v in out.items() if k not in ('diffs', 'answered_ids', 'answered_ids_per_client')}, indent=0)); print('diffs', len(diffs))
