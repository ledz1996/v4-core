"""Block chains: the compiled blocks (913 block offsets of the Monad v0.16.7 compiler, read from the native coverage file the
harness wrote) that the PoolManager frames of the nominal attacker calls pass, from the pyevm.py block trace, compared with
the blocks the native engine entered (hxfcov), and marked with the mined coverage of cycle 30 (inherited, index only)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, pyrun40 as P, nominal40 as N
W = H.W
def blocks_from_cov(fn):
    B = []; hit = set(); 
    for l in open(fn):
        p = l.split()
        if p[0] == 'B': B.append(int(p[2]))
        elif p[0] == 'L' and p[3] == '1' and p[4] == '1': hit.add(int(p[2]))
    return B, {B[i] for i in hit}
if __name__ == '__main__':
    B, hit = blocks_from_cov(os.path.join(W, 'out', 'cov-siteB.txt'))
    print(len(B), len(hit))

def py_run(script, storage=None, blockstarts=None, optrace=False):
    rt = bytes.fromhex(H.RUNTIME)
    return P.run_scenario(H.PM, rt, H.ROUTER, H.C1, H.unlock(script), storage=storage,
                          tok={H.ROUTER: 1 << 250, H.PM: 1 << 200}, bal={H.ROUTER: 1 << 250, H.PM: 1 << 200}, blockstarts=blockstarts, optrace=optrace)
def compare_dump(wd, eng):
    """pyevm world against one engine's parsed harness dump: step outputs, PoolManager storage, logs, balances."""
    bad = []
    hs = [(k, s, o) for k, s, o, g in eng['steps']]; ps = [(k, s, o) for k, n, s, o in wd.steps_out]
    if hs != ps: bad.append(('steps', [x for x in zip(hs, ps) if x[0] != x[1]][:2], len(hs), len(ps)))
    pst = {k[1]: v for k, v in wd.storage.items() if k[0] == H.PM}
    # the harness dumps every slot it holds, zero values included
    if {k: v for k, v in pst.items() if v} != {k: v for k, v in eng['st'].items() if v}: bad.append(('storage',))
    hl = [(int(l[0], 16), [int(t, 16) for t in l[1:-1]], l[-1]) for l in eng['logs']]
    pl = [(a, list(tp), d.hex()) for a, tp, d in wd.loglist]
    if [(a, t) for a, t, d in hl] != [(a, t) for a, t, d in pl]: bad.append(('logs-topics',))
    # the harness prints log data through hex(); compare the data bytes it printed with the same prefix of the reference data
    for (a, t, d), (a2, t2, d2) in zip(hl, pl):
        if d != d2: bad.append(('log-data', d[:40], d2[:40]))
    if eng['tx'][:2] != wd.tx: bad.append(('tx', eng['tx'], wd.tx))
    return bad
if __name__ == '__main__':
    script = N.siteB(N.L0, -1000)
    wd = py_run(script, blockstarts=set(B))
    out = H.run(H.world(), H.scen('siteB', script), 'cmp')
    r = H.parse(out)[0]
    print('hx same', r['same'], 'pyevm vs native', compare_dump(wd, H.fields(r['native'])), 'pyevm vs interp', compare_dump(wd, H.fields(r['interp'])))
    pyb = {pc for f, pc, st, mem in wd.btrace}
    print('pyevm blocks', len(pyb), 'native blocks', len(hit), 'only py', sorted(pyb - hit)[:10], 'only native', sorted(hit - pyb)[:10])
    for f, (ca, caller, val, data, depth) in wd.frames.items():
        if ca == H.PM: print('frame', f, 'depth', depth, data[:4].hex(), 'blocks', len([1 for x in wd.btrace if x[0] == f]))
    import collections
    ne = json.load(open('/home/user/v4-core/research/network-risk/cycles/030/theme-monad-mined-native-coverage.work/out/notentered-classified.json'))
    NE = {int(b['block'], 16): b for b in ne['blocks']}
    code = bytes.fromhex(H.RUNTIME); Bs = sorted(B)
    def ops_of(b):
        e = Bs[Bs.index(b) + 1] if Bs.index(b) + 1 < len(Bs) else len(code); pc = b; out = []
        while pc < e:
            op = code[pc]; out.append(op); pc += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)
        return out
    fr = [f for f, v in wd.frames.items() if v[0] == H.PM and v[3][:4] == H.S_SWAP][0]
    seq = [pc for f, pc, st, mem in wd.btrace if f == fr]
    uniq = list(dict.fromkeys(seq))
    unm = [b for b in uniq if b in NE]
    print('swap frame', fr, 'block entries', len(seq), 'unique', len(uniq), 'never mined (cycle 30 list)', len(unm))
    for b in unm: print(hex(b), NE[b]['class'], NE[b]['functions'], NE[b]['src'][:2], [P.pyevm.OPN.get(o, hex(o)) if hasattr(P.pyevm, 'OPN') else hex(o) for o in ops_of(b) if not (0x5f <= o <= 0x9f or o in (0x50, 0x5b))])
    allops = collections.Counter(o for b in uniq for o in ops_of(b) if not (0x5f <= o <= 0x9f or o in (0x50, 0x5b)))
    print({hex(k): v for k, v in sorted(allops.items())})
