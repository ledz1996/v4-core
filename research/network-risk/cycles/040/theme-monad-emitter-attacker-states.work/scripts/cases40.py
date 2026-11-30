"""Scenario scripts for the three attacker calls and the pool state they run on."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F
W = H.W
LO, HI = 26 * 32767, 27 * 32767
PLO, PHI = F.sqrt_at_tick(LO), F.sqrt_at_tick(HI)
L0 = -(-(1 << 256) // (PHI - PLO))            # smallest liquidity whose product with the price difference reaches 2^256
PS = json.load(open(os.path.join(W, 'raw', 'pool-3783-state.json')))
POOL_STORAGE = {int(k, 16): int(v['v'], 16) for k, v in PS['slots'].items()}
PK = H.keyw(0, H.C1, 500, 1); PID = bytes.fromhex(PS['pool'][2:]); PBASE = int(PS['base'], 16)
def pool_model(over=None):
    p = {'price': PS['price'], 'tick': PS['tick'], 'L': PS['L'], 'fee': PS['lpFee'], 'protoFee': PS['protoFee'], 'fg0': PS['fg0'], 'fg1': PS['fg1'],
         'bitmap': {int(k): int(v, 16) for k, v in PS['bitmap'].items()}, 'ticks': {int(k): list(v[:3]) for k, v in PS['ticks'].items()}}
    p.update(over or {}); return p
def siteB(L, amt, fee=3000, ts=32767, lo=LO, hi=HI, start=None):
    k = H.keyw(0, H.C1, fee, ts); i = H.pid(0, H.C1, fee, ts)
    s = H.step(H.PM, H.c_init(k, F.sqrt_at_tick(lo - 1) if start is None else start)) + H.step(H.PM, H.c_mod(k, lo, hi, L)) + H.close(0) + H.close(H.C1)
    s += H.step(H.PM, H.c_swap(k, False, amt, F.MAX_SQRT_PRICE - 1)) + H.close(H.C1) + H.close(0)
    for j in (0, 1, 2, 3): s += H.step(H.PM, H.c_ext(H.pslot(i, j)))
    return s
def siteB_model(L, fee=3000, ts=32767, lo=LO, hi=HI, start=None):
    p0 = F.sqrt_at_tick(lo - 1) if start is None else start
    return {'price': p0, 'tick': F.tick_at_sqrt(p0), 'L': 0, 'fee': fee, 'protoFee': 0, 'fg0': 0, 'fg1': 0,
            'bitmap': bitmap_of([lo, hi], ts), 'ticks': {lo: [L, 0, 0], hi: [-L, 0, 0]}}
def bitmap_of(ticks, ts):
    bm = {}
    for t in ticks:
        c = t // ts; bm[c >> 8] = bm.get(c >> 8, 0) | 1 << (c & 255)
    return bm
def donate(a0, a1):
    s = H.step(H.PM, H.c_donate(PK, a0, a1)) + H.close(0) + H.close(H.C1)
    for j in (0, 1, 2, 3): s += H.step(H.PM, H.c_ext(PBASE + j))
    return s
def exout(zfo, amt, limit=None):
    lim = limit if limit is not None else (F.MIN_SQRT_PRICE + 1 if zfo else F.MAX_SQRT_PRICE - 1)
    s = H.step(H.PM, H.c_swap(PK, zfo, amt, lim)) + H.close(0) + H.close(H.C1) + H.close(0)
    for j in (0, 1, 2, 3): s += H.step(H.PM, H.c_ext(PBASE + j))
    return s
def storage_with(over):
    st = dict(POOL_STORAGE); st.update(over or {}); return st
