"""List the carry, borrow and condition outcomes of an instrumented uint256 build that a coverage file never took.
usage: covlist.py <sites.json> <cov.json>[,<cov.json>...] [--fine] [--json out.json]
Coarse: one row per site and polarity, summed over opcode and context. Fine: per (site, opcode, divisor limbs, loop index)."""
import sys, json, collections
OPS = {1: 'MULMOD', 2: 'ADDMOD', 3: 'DIV', 4: 'SDIV', 5: 'MOD', 6: 'SMOD', 7: 'MUL'}
REACH = {'MulMod', 'umul', 'umulStep', 'umulHop', 'Reciprocal', 'reduce4', 'Mod', 'Div', 'SDiv', 'SMod', 'AddMod', 'AddOverflow', 'udivrem', 'udivremKnuth',
         'udivremBy1', 'udivrem2by1', 'reciprocal2by1', 'subMulTo', 'addTo', 'Mul', 'Sub', 'Neg', 'Sign', 'Lt', 'Gt', 'Eq', 'IsZero', 'IsUint64', 'Set', 'Clear', 'SetOne', 'SetUint64', 'Clone'}
def load(sites_path, cov_paths):
    sites = {s['id']: s for s in json.load(open(sites_path))}
    fine = collections.defaultdict(lambda: [0, 0])
    for p in cov_paths:
        for s, op, d, i, c0, c1 in json.load(open(p)):
            fine[(s, op, d, i)][0] += c0; fine[(s, op, d, i)][1] += c1
    return sites, fine
def coarse(sites, fine):
    c = {i: [0, 0] for i, s in sites.items() if s['func'] in REACH}
    for (s, op, d, i), (c0, c1) in fine.items():
        if s in c: c[s][0] += c0; c[s][1] += c1
    return c
if __name__ == '__main__':
    sites, fine = load(sys.argv[1], sys.argv[2].split(','))
    c = coarse(sites, fine)
    rows = []
    for i, (c0, c1) in sorted(c.items()):
        s = sites[i]
        for pol, n in ((0, c0), (1, c1)):
            if n == 0: rows.append({'site': i, 'kind': s['kind'], 'func': s['func'], 'file': s['file'], 'line': s['line'], 'col': s['col'], 'outUsed': s['outUsed'], 'polarity': pol, 'siteRuns': c0 + c1, 'text': s['text']})
    never = [r for r in rows if r['siteRuns'] == 0]; one = [r for r in rows if r['siteRuns'] > 0]
    print(f"sites in reachable functions: {len(c)}; outcomes: {2 * len(c)}; taken: {2 * len(c) - len(rows)}; not taken: {len(rows)} (site never run: {len(never) // 2} sites; one side only: {len(one)})")
    byf = collections.Counter((r['func'], r['kind']) for r in one)
    print('one side only, by function and kind:', dict(byf))
    if '--fine' in sys.argv:
        fr = []
        for (s, op, d, i), (c0, c1) in sorted(fine.items()):
            if s in c and (c0 == 0 or c1 == 0):
                fr.append({'site': s, 'op': OPS.get(op, op), 'dLen': d, 'limb': i, 'missing': 0 if c0 == 0 else 1, 'runs': c0 + c1, 'func': sites[s]['func'], 'line': sites[s]['line'], 'kind': sites[s]['kind'], 'outUsed': sites[s]['outUsed']})
        print('fine keys seen:', len(fine), 'with one side only:', len(fr))
    if '--json' in sys.argv:
        json.dump({'coarse': rows, 'fine': fr if '--fine' in sys.argv else None}, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
    if '--show' in sys.argv:
        for r in one: print(f"  {r['file']}:{r['line']}:{r['col']} {r['func']} {r['kind']} never {r['polarity']} (runs {r['siteRuns']}, outUsed {r['outUsed']}) | {r['text'][:90]}")
        print('never run sites:', sorted({(r['func'], r['line']) for r in never}))
