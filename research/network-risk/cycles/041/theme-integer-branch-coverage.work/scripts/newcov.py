"""Outcomes (site, divisor limbs, digit and limb context, 0 or 1) that a vector file takes in a counting build and
the old battery did not, and what is still never taken after both. For holiman/uint256 the digit-keyed builds
(build/u256j-*) are used here. usage: newcov.py <vectors.txt> <out.json>"""
import sys, os, json, subprocess, collections
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fine, mutate
vec, out = sys.argv[1], sys.argv[2]; res = {}
for lib in ('u256-v1.3.2', 'u256-v1.2.4', 'ruint-1.18.0', 'ruint-1.19.0', 'ruint-1.20.0', 'ruint-1.20.1', 'ruint-1.21.1', 'monad-0.16.7'):
    isu = lib.startswith('u256-'); b = f'{W}/build/u256j-{lib[5:]}/driver.bin' if isu else mutate.binary(lib)
    base = f'{W}/out/covj-{lib}-battery.json' if isu else f'{W}/out/cov-{lib}-battery.json'
    covn = f'{W}/out/covnew-{lib}.json'
    subprocess.run([b, '-in', vec, '-cov', covn], check=True, capture_output=True)
    sites = fine.sites_of(lib); old, _ = fine.load([base]); new, _ = fine.load([covn]); both, _ = fine.load([base, covn])
    ok = lambda s: s in sites and sites[s]['reach'] and sites[s]['used'] and sites[s]['kind'] not in ('mul',)
    def outcomes(agg): return {(k[0], k[1], k[2], p) for k, v in agg.items() if ok(k[0]) for p in (0, 1) if v[p]}
    o_old, o_new = outcomes(old), outcomes(new); keys = {k for k in both if ok(k[0])}
    newly = sorted(o_new - o_old)
    never = sorted((k[0], k[1], k[2], p) for k in keys for p in (0, 1) if (k[0], k[1], k[2], p) not in (o_old | o_new))
    desc = lambda t: {'site': t[0], 'n': t[1], 'ctx': t[2], 'outcome': t[3], 'where': sites[t[0]]['where'], 'func': sites[t[0]]['func'], 'text': sites[t[0]]['text'][:90]}
    res[lib] = {'keysOldBattery': len({k for k in old if ok(k[0])}), 'outcomesTakenByOldBattery': len(o_old), 'outcomesTakenByNewVectors': len(o_new), 'newlyTaken': len(newly),
                'keysAfterBoth': len(keys), 'neverTakenAfterBoth': len(never), 'newlyTakenList': [desc(t) for t in newly], 'neverTakenList': [desc(t) for t in never]}
    print(f"{lib}: old battery takes {len(o_old)} outcomes on {res[lib]['keysOldBattery']} keys; new vectors take {len(o_new)}; newly taken {len(newly)}; never taken after both {len(never)} of {2 * len(keys)}")
json.dump(res, open(out, 'w'), indent=1)
