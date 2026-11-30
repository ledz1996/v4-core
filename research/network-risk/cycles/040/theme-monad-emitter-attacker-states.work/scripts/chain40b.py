import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, pyrun40 as P, nominal40 as N, chain40 as C
B, hit = C.blocks_from_cov(os.path.join(H.W, 'out', 'cov-siteB.txt'))
ne = json.load(open('/home/user/v4-core/research/network-risk/cycles/030/theme-monad-mined-native-coverage.work/out/notentered-classified.json'))
NE = {int(b['block'], 16): b for b in ne['blocks']}
wd = C.py_run(N.siteB(N.L0, -1000), blockstarts=set(B))
fr = [f for f, v in wd.frames.items() if v[0] == H.PM and v[3][:4] == H.S_SWAP][0]
seq = [(pc, st) for f, pc, st, mem in wd.btrace if f == fr]
idx = [i for i, (pc, st) in enumerate(seq) if pc == 0x5860]
print('entries of 0x5860', idx)
jm = json.load(open('/home/user/v4-core/research/network-risk/opcodes/jumpmap.json'))
print(jm.keys())
src = {}
for k in jm:
    if isinstance(jm[k], list):
        for e in jm[k]:
            if isinstance(e, dict) and 'pc' in e: src[e['pc']] = '%s:%s' % (e['src']['file'].split('/')[-1], e['src']['line'])
for i in range(idx[0] - 12, idx[0] + 14):
    pc, st = seq[i]
    print(i, hex(pc), 'NEVER-MINED' if pc in NE else '', 'depth', len(st), [hex(x)[:20] for x in st[-4:]])
