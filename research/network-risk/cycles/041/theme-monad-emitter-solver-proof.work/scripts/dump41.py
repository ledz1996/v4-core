"""Cycle 41. Emit whole blocks from the shipped gcc emitter of monad 0.16.7 (cycle 40 mchain40.prepare, read-only
machinery of cycles 27 to 33) and write everything the z3 translator needs and the cycle 40 stream file lacks: the
read-only data bytes behind [0x7000000xx], the entry and terminal virtual stack states, the kept fall-through locations,
the block bytecode and the clang listing lines.
usage: python3 -I dump41.py <out.json> <block> [...]"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC, hx40 as H
term = MC.term; allocdrv = MC.allocdrv
out = json.load(open(sys.argv[1])) if os.path.exists(sys.argv[1]) else {}
for b in [int(x, 16) for x in sys.argv[2:]]:
    t0 = time.time()
    try:
        P = MC.prepare(b, os.path.join(H.W, 'out', 'model', 'tables.json'))
        m = P['rod']; tm = P['tm']; t = P['t']; e = P['e']
        npop = {'JumpI': 2, 'Jump': 1}.get(P['kind'], 0)
        kept = []
        try:
            for el in t['elems'][:len(t['elems']) - npop]:
                d = {k2: v2 for k2, v2 in tm.m.loc(tm.ids[el['id']]).items() if k2 in ('gen', 'avx', 'stack')}
                kept.append({'i': el['i'], 'loc': d, 'lit': el.get('lit')})
        except Exception as ex:
            kept = 'ERR ' + str(ex)[:100]
        keepflag = tm.m.c.read(MC.E + 0x3e0, 1)
        rod = {('%x' % a): bt for a, bt in sorted(m.rod.items())}
        out[hex(b)] = {'equal': P['equal'], 'kind': P['kind'], 'sites': P['per'], 'stream': P['gl'], 'clang': P['cb'], 'rod': rod, 'rodBase': allocdrv.ROD,
                       'e': e, 't': t, 'kept': kept, 'keepFlag': keepflag, 'table': P['table'], 'tables': P['tables'], 'next': P['next'], 'body': P['body'].hex(), 'unbound': P['unbound'],
                       'gp': {str(k): allocdrv.gp_of(k) for k in range(3)}, 'sec': round(time.time() - t0, 1)}
    except Exception as ex:
        import traceback
        out[hex(b)] = {'error': '%s: %s' % (type(ex).__name__, str(ex)[:300]), 'tb': traceback.format_exc()[-600:], 'sec': round(time.time() - t0, 1)}
    print(hex(b), {k: v for k, v in out[hex(b)].items() if k in ('equal', 'kind', 'error', 'sec')}, flush=True)
    json.dump(out, open(sys.argv[1], 'w'), indent=1, default=str)
