"""H2: mined exact-output swaps replayed with fresh40.py from the transaction's prestate (prestateTracer), compared with the
swap frame's return word and the Swap event the block committed. Only hookless pools with no protocol fee, and only the first
swap of a pool in the transaction (the prestate is the state before the transaction).
usage: python3 -I h2replay.py <h2x file>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from evm import keccak
from rpc40 import R, EP, PM, W
import fresh40 as F
M = (1 << 256) - 1
def w(x): return (x & M).to_bytes(32, 'big')
def s256(x): return x - (1 << 256) if x >> 255 else x
def s24(x): x &= 0xffffff; return x - (1 << 24) if x >> 23 else x
def i128(b): v = int.from_bytes(b, 'big'); return v - (1 << 128) if v >> 127 else v
src = json.load(open(sys.argv[1])); res = []; seen = set()
TSWAP = '0x' + keccak(b'Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)').hex()
for f in src['exactOutputFrames']:
    inp = bytes.fromhex(f['input'][2:]); a = [int.from_bytes(inp[4 + 32 * i:36 + 32 * i], 'big') for i in range(8)]
    c0, c1, fee, ts, hooks, zfo, amt, lim = a[0], a[1], a[2], s24(a[3]), a[4], a[5], s256(a[6]), a[7]
    pid = keccak(inp[4:4 + 160]); rec = {'tx': f['tx'], 'pool': '0x' + pid.hex(), 'hooks': hex(hooks), 'zeroForOne': bool(zfo), 'amountSpecified': amt}
    if hooks != 0 or (f['tx'], pid) in seen or f.get('error'): rec['skipped'] = 'hook pool, repeated pool in the transaction, or failed frame'; res.append(rec); continue
    seen.add((f['tx'], pid))
    ps = R(EP['official'], 'debug_traceTransaction', [f['tx'], {'tracer': 'prestateTracer'}]).get(PM, {}).get('storage', {})
    ps = {int(k, 16): int(v, 16) for k, v in ps.items()}
    base = int.from_bytes(keccak(pid + w(6)), 'big')
    if base not in ps: rec['skipped'] = 'slot0 not in prestate'; res.append(rec); continue
    s0 = ps[base]; pool = {'price': s0 & ((1 << 160) - 1), 'tick': s24(s0 >> 160), 'fee': (s0 >> 208) & 0xffffff, 'protoFee': (s0 >> 184) & 0xffffff,
                           'L': ps.get(base + 3, 0), 'fg0': ps.get(base + 1, 0), 'fg1': ps.get(base + 2, 0), 'bitmap': {}, 'ticks': {}}
    if pool['protoFee']: rec['skipped'] = 'protocol fee set'; res.append(rec); continue
    class BM(dict):
        def get(self, k, d=0):
            return ps.get(int.from_bytes(keccak(w(k) + w(base + 5)), 'big'), 0)
    class TK(dict):
        def __getitem__(self, t):
            if t not in self.keys():
                sl = int.from_bytes(keccak(w(t) + w(base + 4)), 'big'); v = ps.get(sl, 0); net = v >> 128
                dict.__setitem__(self, t, [net - (1 << 128) if net >> 127 else net, ps.get(sl + 1, 0), ps.get(sl + 2, 0)])
            return dict.__getitem__(self, t)
    pool['bitmap'] = BM(); pool['ticks'] = TK()
    try: d0, d1, _ = F.swap(pool, bool(zfo), amt, lim, ts)
    except F.Revert as e: rec['freshRevert'] = str(e); res.append(rec); continue
    out = bytes.fromhex(f['output'][2:]); got = (i128(out[:16]), i128(out[16:32]))
    rc = R(EP['monadinfra'], 'eth_getTransactionReceipt', [f['tx']])
    ev = [l for l in rc['logs'] if l['address'].lower() == PM and l['topics'][0] == TSWAP and l['topics'][1] == '0x' + pid.hex()]
    d = bytes.fromhex(ev[0]['data'][2:]) if ev else b''
    evw = {'amount0': i128(d[16:32]), 'amount1': i128(d[48:64]), 'sqrtPriceX96': int.from_bytes(d[64:96], 'big'), 'liquidity': int.from_bytes(d[96:128], 'big'),
           'tick': s24(int.from_bytes(d[128:160], 'big')), 'fee': int.from_bytes(d[160:192], 'big')} if ev else None
    rec.update(block=int(rc['blockNumber'], 16), blockHash=rc['blockHash'], status=rc['status'], steps=len(pool['steps']),
               stepKinds=[{'reachedTarget': s['next'] == s['target'], 'in': s['in'], 'out': s['out'], 'fee': s['fee']} for s in pool['steps']],
               fresh={'delta': [d0, d1], 'price': pool['price'], 'liquidity': pool['L'], 'tick': pool['tick']}, frameDelta=list(got), event=evw, swapEventsOfPoolInTx=len(ev))
    rec['equal'] = bool(ev) and len(ev) == 1 and got == (d0, d1) and evw['amount0'] == d0 and evw['amount1'] == d1 and evw['sqrtPriceX96'] == pool['price'] and evw['liquidity'] == pool['L'] and evw['tick'] == pool['tick'] and evw['fee'] == pool['fee']
    res.append(rec)
    print(f['tx'][:14], 'zfo', bool(zfo), 'amt', amt, 'steps', rec['steps'], 'equal', rec['equal'], rec['fresh']['delta'], got)
json.dump(res, open(os.path.join(W, 'out', 'h2-exout-replay.json'), 'w'), indent=1)
print('replayed', sum(1 for r in res if 'equal' in r), 'equal', sum(1 for r in res if r.get('equal')), 'skipped', [r.get('skipped') or r.get('freshRevert') for r in res if 'equal' not in r])
