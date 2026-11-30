"""Final tables of cycle 40 for the HyperEVM unit, from the outputs of analyze.py, value.py, perturb.py."""
import json, collections
V = json.load(open('out/taint-versions.json'))['versions']
def cls(v):
    c = v['class']
    return 'confirmed' if c == 'log' else ('never-read' if c == 'never-read' else 'bound-only')
live = [v for v in V if v['live'] and v['origin'] == 'written' and int(v['value'], 16)]
ever = [v for v in V if v['origin'] == 'written']
def tab(vs):
    t = collections.defaultdict(collections.Counter)
    for v in vs: t[v['kind'][0]][cls(v)] += 1; t['ALL'][cls(v)] += 1
    return {k: {'confirmed': c['confirmed'], 'boundOnly': c['bound-only'], 'neverRead': c['never-read'], 'total': sum(c.values())} for k, c in sorted(t.items())}
# where the confirming log was emitted
src = collections.Counter()
for v in live:
    if v['class'] == 'log': src['PoolManager log' if v['pmlog'] else 'log of another contract only'] += 1
val = json.load(open('out/value.json'))['summary']
main = {}
for r in val['currencies']:
    if r['currency'] in ('0x5555555555555555555555555555555555555555', '0x0000000000000000000000000000000000000000', '0xb88339cb7199b77e23db6e890353e22632ba630f', '0x0ff7a742b035504118a9d435c8264619a8428e1c'):
        d = r['decimals']; f = lambda x: round(x / 10 ** d, 6)
        main[r['symbol']] = {'address': r['currency'], 'balance': f(r['balO']), 'principalAll': f(r.get('principal_all', 0)), 'principalWhereLiquidityWordUnconfirmed': f(r.get('principal_liqWordUnconfirmed', 0)),
                             'feesOwedAll': f(r.get('fees_all', 0)), 'claimsAll': f(r.get('claims_all', 0)), 'claimsUnconfirmed': f(r.get('claims_unconfirmed', 0))}
out = {'liveNonzero': tab(live), 'everWritten': tab(ever), 'liveConfirmedBy': dict(src), 'versionsTotal': len(V), 'positions': {k: val[k] for k in ('positionsLive', 'positionsLiqWordConfirmed', 'positionsAllDepsConfirmed')},
       'pools': val['pools'], 'currencies': len(val['currencies']), 'mainCurrencies': main}
json.dump(out, open('out/result.json', 'w'), indent=1); print(json.dumps(out, indent=1))
