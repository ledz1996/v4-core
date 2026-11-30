"""The one mined ModifyLiquidity with |liquidityDelta| >= 2^96 since block 125,426,597 (tx 0x0d7438ab...): its PoolManager
modifyLiquidity frame run in pyevm.py on the transaction's prestate; return word against the mined one and against
fresh40.py; compiled blocks entered against the cycle 30 list of blocks no sampled mined transaction had entered."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, pyrun40 as P, chain40 as C, fresh40 as F
from rpc40 import R, EP, PM, W
tx = json.load(open(os.path.join(W, 'raw', 'tx-0x0d7438ab15.json')))
fr = [f for f in tx['pmFrames'] if f['input'].startswith('0x5a6bcfda')][0]
B, _ = C.blocks_from_cov(os.path.join(W, 'out', 'cov-siteB.txt'))
ne = json.load(open('/home/user/v4-core/research/network-risk/cycles/030/theme-monad-mined-native-coverage.work/out/notentered-classified.json'))
NE = {int(b['block'], 16): b for b in ne['blocks']}
h = '0x0d7438ab1568e91273806caf55d9683c960f773ac76dbfcf467c5e4da13d9125'
ps = R(EP['official'], 'debug_traceTransaction', [h, {'tracer': 'prestateTracer'}]).get(PM, {}).get('storage', {})
wd = P.PW(H.PM, bytes.fromhex(H.RUNTIME), 0, 0, storage={int(k, 16): int(v, 16) for k, v in ps.items()}); wd.blockstarts = set(B)
wd.transient[(H.PM, 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23)] = 1
inp = bytes.fromhex(fr['input'][2:]); ok, ret = wd.call(int(fr['from'], 16), H.PM, 0, inp, False, 0)
blocks = list(dict.fromkeys(pc for f, pc, st, mem in wd.btrace)); newly = [b for b in blocks if b in NE]
lo, hi, L = 760950, 887220, 3340265053676744585543341880047909
a0 = F.amount0_delta(F.sqrt_at_tick(lo), F.sqrt_at_tick(hi), L, True)
prod = (L << 96) * (F.sqrt_at_tick(hi) - F.sqrt_at_tick(lo))
out = {'tx': h, 'block': tx['official']['block'], 'pyevmReturnEqualsMined': ok and ret.hex() == fr['output'][2:], 'minedReturn': fr['output'][:130],
       'freshAmount0': a0, 'minedAmount0': (1 << 128) - int(fr['output'][2:34], 16), 'freshEqualsMined': (1 << 128) - int(fr['output'][2:34], 16) == a0,
       'productLog2': prod.bit_length(), 'blocksEntered': len(blocks), 'enteredBlocksOnCycle30NeverMinedList': [{'block': hex(b), 'functions': NE[b]['functions'], 'src': NE[b]['src'][:2]} for b in newly],
       'entered0x5860': 0x5860 in blocks}
json.dump(out, open(os.path.join(W, 'out', 'h2-bigliquidity.json'), 'w'), indent=1); print(json.dumps(out, indent=0))
