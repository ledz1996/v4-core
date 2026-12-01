# Rebuild a comparison from the recorded raw files only (raw/<target>/<runid>/batch_*.calls.json + .resp.json).
# usage: python3 summarize_raw.py <target> <runid> <cases.jsonl>
import sys, os, json, glob
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
target, runid, casefile = sys.argv[1:4]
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
agree = differ = rpc_err = 0
answered = {}
cv = {}
diffs = []
blocks = set()
files = sorted(glob.glob(os.path.join(ROOT, 'raw', target, runid, 'batch_*.resp.json')))
for f in files:
    calls = json.load(open(f.replace('.resp.json', '.calls.json')))
    blocks.add(calls['block'])
    try:
        j = json.loads(open(f, 'rb').read())
    except Exception:
        continue
    if not isinstance(j, list):
        continue
    byid = {x.get('id'): x for x in j}
    for k in (900001, 900002):
        v = str((byid.get(k) or {}).get('result'))
        cv[v] = cv.get(v, 0) + 1
    for c in calls['calls']:
        x = byid.get(c['id'])
        if x is None:
            continue
        g = norm(x)
        if g[0] == 'error':
            rpc_err += 1; continue
        answered[c['id']] = answered.get(c['id'], 0) + 1
        if g == cases[c['id']]['expect']:
            agree += 1
        else:
            differ += 1
            diffs.append({'id': c['id'], 'fn': c['fn'], 'expect': cases[c['id']]['expect'], 'got': g, 'file': os.path.basename(f)})
out = {'target': target, 'runid': runid, 'raw_files': len(files), 'blocks': sorted(blocks)[:3] + (['...'] if len(blocks) > 3 else []), 'distinct_blocks': len(blocks),
       'cases_in_file': len(cases), 'cases_answered': len(answered), 'answers_agreeing': agree, 'answers_differing': differ, 'rpc_error_answers': rpc_err,
       'answers_per_answered_case_min_max': [min(answered.values()), max(answered.values())] if answered else None,
       'client_version_answers': cv, 'diffs': diffs[:200], 'unanswered_ids_first': sorted(set(cases) - set(answered))[:5]}
json.dump(out, open(os.path.join(ROOT, 'results', '%s.%s.fromraw.json' % (target, runid)), 'w'), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != 'diffs'}, indent=0)[:1500]); print('diffs', len(diffs), json.dumps(diffs[:3])[:600])
