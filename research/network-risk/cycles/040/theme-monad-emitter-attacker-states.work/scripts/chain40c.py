"""Chains of the three attacker calls: per PoolManager frame of interest the ordered compiled blocks from the pyevm.py block
trace, the set the native engine entered (hxfcov), three-engine agreement of the dump, and which blocks are on the cycle 30
list of blocks no sampled mined transaction had entered (inherited index)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, pyrun40 as P, chain40 as C, cases40 as K
W = H.W
ne = json.load(open('/home/user/v4-core/research/network-risk/cycles/030/theme-monad-mined-native-coverage.work/out/notentered-classified.json'))
NE = {int(b['block'], 16): b for b in ne['blocks']}
CASES = {'siteB': (K.siteB(K.L0, -1000), None, H.S_SWAP), 'donate': (K.donate(1, 1), K.POOL_STORAGE, H.S_DONATE),
         'exout-zfo': (K.exout(True, 1000), K.POOL_STORAGE, H.S_SWAP), 'exout-ofz': (K.exout(False, 1000), K.POOL_STORAGE, H.S_SWAP)}
out = {}
for name, (script, storage, sel) in CASES.items():
    cov = os.path.join(W, 'out', 'cov-%s.txt' % name)
    txt = H.run(H.world(storage), H.scen(name, script), 'chain-' + name, cov=cov)
    r = H.parse(txt)[0]; B, hit = C.blocks_from_cov(cov)
    wd = C.py_run(script, storage=storage, blockstarts=set(B))
    nat = H.fields(r['native'])
    bad = C.compare_dump(wd, nat) + C.compare_dump(wd, H.fields(r['interp']))
    pyb = {pc for f, pc, st, mem in wd.btrace}
    fr = [f for f, v in wd.frames.items() if v[0] == H.PM and v[3][:4] == sel][0]
    seq = [pc for f, pc, st, mem in wd.btrace if f == fr]; uniq = list(dict.fromkeys(seq))
    unm = [b for b in uniq if b in NE]
    out[name] = {'hxSame': r['same'], 'pyevmVsHarness': bad, 'tx': nat['tx'][:2], 'steps': [(k, s, o[:140]) for k, s, o, g in nat['steps']],
                 'nativeBlocks': len(hit), 'pyevmBlocks': len(pyb), 'blockSetsEqual': pyb == hit,
                 'frame': fr, 'chain': [hex(b) for b in seq], 'unique': len(uniq),
                 'neverMinedCycle30': [{'block': hex(b), 'class': NE[b]['class'], 'functions': NE[b]['functions'], 'src': NE[b]['src'][:3]} for b in unm]}
    print(name, 'same', r['same'], 'pyevm', bad, 'tx', nat['tx'][:2], 'blocks equal', pyb == hit, 'chain', len(seq), 'unique', len(uniq), 'never mined', [hex(b) for b in unm])
    for k, s, o, g in nat['steps']: print('   ', k, s, o[:130])
json.dump(out, open(os.path.join(W, 'out', 'chains.json'), 'w'), indent=1)
