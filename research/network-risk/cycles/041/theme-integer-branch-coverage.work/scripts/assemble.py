"""Collect, per library, what happened to every fault the old battery passed, and write the new vector file.
A vector enters the file when it caught a fault that the old battery passed, or when it takes an outcome that the old
battery never took (whether or not a word differs under the fault). Lines keep their source tag.
usage: assemble.py <out vectors.txt> <out summary.json> <lib>=<mut.json>:<kill.json>[,<kill.json>...] ..."""
import sys, json, collections
outv, outs = sys.argv[1], sys.argv[2]; vectors = collections.OrderedDict(); summary = {}
for spec in sys.argv[3:]:
    lib, rest = spec.split('=', 1); mutf, kills = rest.split(':', 1)
    mut = json.load(open(mutf)); recs = {}
    for r in mut['records']:
        if not r['caught']: recs[(r['site'], r['n'], r['i'], r['force'])] = {**{k: r[k] for k in ('site', 'n', 'i', 'force', 'where', 'func', 'kind', 'text', 'taken')}, 'result': 'no pool vector takes the other outcome', 'candidates': 0}
    for kf in kills.split(','):
        for r in json.load(open(kf))['records']:
            k = (r['site'], r['n'], r['i'], r['force'])
            if k not in recs or recs[k]['result'] == 'caught': continue
            if r['result'] == 'caught' or (r['result'].startswith('other outcome') and recs[k]['result'].startswith('no pool')):
                recs[k].update({q: r[q] for q in r if q not in ('site', 'n', 'i', 'force')})
    for k, r in recs.items():
        never_before = r['taken'][1 - r['force']] == 0
        r['otherOutcomeNeverTakenByOldBattery'] = never_before
        v = r.get('vector') if r['result'] == 'caught' else (r.get('example') if never_before else None)
        if v: vectors.setdefault(v, []).append(f"{lib} {r['where']} n={r['n']} i={r['i']} force={r['force']} {'caught' if r['result'] == 'caught' else 'outcome newly taken'}")
    c = collections.Counter(r['result'] for r in recs.values())
    summary[lib] = {'faultsPlanted': mut['faults'], 'caughtByOldBattery': mut['caught'], 'passedByOldBattery': mut['passed'], 'afterPoolSearch': dict(c), 'records': list(recs.values())}
with open(outv, 'w') as f:
    for v in vectors: f.write(v + '\n')
json.dump({'vectors': len(vectors), 'why': {v: w for v, w in vectors.items()}, 'libs': summary}, open(outs, 'w'), indent=1)
print(len(vectors), 'vectors;', {l: s['afterPoolSearch'] for l, s in summary.items()})
