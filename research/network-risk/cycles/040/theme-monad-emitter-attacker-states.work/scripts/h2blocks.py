"""Which compiled blocks the mined exact-output swap frames passed (pyevm.py block trace of the frame on its prestate; the
frame's return word must equal the mined one), against the blocks of this unit's exact-output attacker chains. Blocks that
the exact-output chains pass and exact-input swaps in the same pool and direction do not are the exact-output arm."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, pyrun40 as P, chain40 as C, cases40 as K, fresh40 as F
from rpc40 import R, EP, PM, W
B, _ = C.blocks_from_cov(os.path.join(W, 'out', 'cov-siteB.txt')); BS = set(B)
def frame_blocks(script, storage, sel=H.S_SWAP):
    wd = C.py_run(script, storage=storage, blockstarts=BS)
    fr = [f for f, v in wd.frames.items() if v[0] == H.PM and v[3][:4] == sel][0]
    return [pc for f, pc, st, mem in wd.btrace if f == fr]
ch = {}
for zfo in (True, False):
    xo = frame_blocks(K.exout(zfo, 1000), K.POOL_STORAGE); xi = frame_blocks(K.exout(zfo, -1000), K.POOL_STORAGE)
    ch[zfo] = {'out': xo, 'in': xi, 'arm': [b for b in dict.fromkeys(xo) if b not in set(xi)]}
    print('zeroForOne', zfo, 'exact-output chain', len(xo), 'unique', len(set(xo)), 'exact-input unique', len(set(xi)), 'arm blocks', [hex(b) for b in ch[zfo]['arm']])
src = json.load(open(os.path.join(W, 'raw', 'h2x-s4040.json'))); rep = {r['tx'] + str(r['zeroForOne']): r for r in json.load(open(os.path.join(W, 'out', 'h2-exout-replay.json')))}
rt = bytes.fromhex(H.RUNTIME); LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23
out = {'armBlocks': {str(z): [hex(b) for b in ch[z]['arm']] for z in ch}, 'mined': []}
covered = {True: set(), False: set()}
for f in src['exactOutputFrames']:
    inp = bytes.fromhex(f['input'][2:]); zfo = bool(int.from_bytes(inp[4 + 160:4 + 192], 'big'))
    r = rep.get(f['tx'] + str(zfo))
    if not r or not r.get('equal'): continue
    ps = R(EP['official'], 'debug_traceTransaction', [f['tx'], {'tracer': 'prestateTracer'}]).get(PM, {}).get('storage', {})
    wd = P.PW(H.PM, rt, 0, 0, storage={int(k, 16): int(v, 16) for k, v in ps.items()}); wd.blockstarts = BS
    wd.transient[(H.PM, LOCK)] = 1
    ok, ret = wd.call(int(f['from'], 16), H.PM, 0, inp, False, 0)
    blocks = [pc for fno, pc, st, mem in wd.btrace]
    same = ok and ret.hex() == f['output'][2:]
    arm = set(ch[zfo]['arm']); cov = arm & set(blocks)
    if same: covered[zfo] |= cov
    out['mined'].append({'tx': f['tx'], 'block': r['block'], 'zeroForOne': zfo, 'pyevmReturnEqualsMined': same, 'blocks': len(set(blocks)),
                         'armBlocksCovered': len(cov), 'armBlocks': len(arm), 'chainBlocksCovered': len(set(ch[zfo]['out']) & set(blocks)), 'chainBlocks': len(set(ch[zfo]['out']))})
    print(f['tx'][:14], 'zfo', zfo, 'pyevm equals mined output', same, 'arm blocks covered', len(cov), 'of', len(arm), 'chain blocks covered', len(set(ch[zfo]['out']) & set(blocks)), 'of', len(set(ch[zfo]['out'])))
out['armCoveredByMined'] = {str(z): {'covered': len(covered[z]), 'of': len(ch[z]['arm']), 'missing': [hex(b) for b in ch[z]['arm'] if b not in covered[z]]} for z in ch}
json.dump(out, open(os.path.join(W, 'out', 'h2-exout-blocks.json'), 'w'), indent=1); print(out['armCoveredByMined'])
