"""Coverage at the granularity this unit uses: one key per (site, divisor limbs, loop index), opcode merged, and for
each key whether outcome 0 and outcome 1 were both seen. usage: fine.py <lib> <cov.json>[,<cov.json>...] [--list]
lib is one of u256-v1.3.2, u256-v1.2.4, ruint-<version>, monad-0.16.7."""
import sys, json, os, collections
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
GO_REACH = {'MulMod', 'umul', 'umulStep', 'umulHop', 'Reciprocal', 'reduce4', 'Mod', 'Div', 'SDiv', 'SMod', 'AddMod', 'AddOverflow', 'udivrem', 'udivremKnuth',
            'udivremBy1', 'udivrem2by1', 'reciprocal2by1', 'subMulTo', 'addTo', 'Mul', 'Sub', 'Neg', 'Sign', 'Lt', 'Gt', 'Eq', 'IsZero', 'IsUint64'}
def sites_of(lib):
    if lib.startswith('u256-'):
        ss = json.load(open(f'{W}/build/{lib}/uint256/sites.json'))
        return {s['id']: {'where': f"{s['file']}:{s['line']}:{s['col']}", 'func': s['func'], 'kind': s['kind'], 'used': s['outUsed'] and s['kind'] != 'mul', 'text': s['text'], 'reach': s['func'] in GO_REACH} for s in ss}
    if lib.startswith('ruint-'):
        ss = json.load(open(f'{W}/build/{lib}-cov/sites.json'))
        return {s['id']: {'where': f"{s['file']}:{s['origLine']}", 'func': s['func'], 'kind': s['kind'], 'used': True, 'text': s['text'], 'reach': True} for s in ss}
    ss = json.load(open(f'{W}/build/monad/inc_cov/sites.json'))
    return {s['id']: {'where': f"uint256.hpp:{s['id']}" if s['id'] < 10000 else 'uint256.hpp knuth_div/udivrem/addmod', 'func': s['func'], 'kind': s['kind'], 'used': True, 'text': s['text'], 'reach': True} for s in ss}
def load(covs):
    agg = collections.defaultdict(lambda: [0, 0]); ops = collections.defaultdict(set)
    for p in covs:
        for s, op, n, i, c0, c1 in json.load(open(p)):
            agg[(s, n, i)][0] += c0; agg[(s, n, i)][1] += c1; ops[(s, n, i)].add(op)
    return agg, ops
def one_sided(lib, covs):
    sites = sites_of(lib); agg, ops = load(covs); out = []
    for k, v in sorted(agg.items()):
        s = sites.get(k[0])
        if s is None or not s['reach'] or not s['used']: continue
        if 0 in v: out.append({'site': k[0], 'n': k[1], 'i': k[2], 'missing': v.index(0), 'runs': sum(v), **{q: s[q] for q in ('where', 'func', 'kind', 'text')}})
    never = sorted(i for i, s in sites.items() if s['reach'] and s['used'] and not any(k[0] == i for k in agg))
    used_keys = [k for k in agg if k[0] in sites and sites[k[0]]['reach'] and sites[k[0]]['used']]
    return {'lib': lib, 'keys': len(used_keys), 'outcomes': 2 * len(used_keys), 'oneSided': out, 'sitesNeverRun': [{'site': i, **{q: sites[i][q] for q in ('where', 'func', 'kind', 'text')}} for i in never]}
if __name__ == '__main__':
    r = one_sided(sys.argv[1], sys.argv[2].split(','))
    print(f"{r['lib']}: {r['keys']} keys, {r['outcomes']} outcomes, {len(r['oneSided'])} never taken, {len(r['sitesNeverRun'])} sites never run")
    if '--list' in sys.argv:
        for o in r['oneSided']: print(f"  site {o['site']} n={o['n']} i={o['i']} never {o['missing']} (runs {o['runs']}) {o['where']} {o['func']} {o['kind']} | {o['text'][:80]}")
        for o in r['sitesNeverRun']: print(f"  never run: site {o['site']} {o['where']} {o['func']} | {o['text'][:80]}")
    if '--json' in sys.argv: json.dump(r, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
