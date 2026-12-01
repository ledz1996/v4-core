# Candidate operand generation (structured search, constructions, small direct z3 queries, z3 Knuth results).
# Output: results/candidates.jsonl  (fn, args as decimal strings, gen, note)
# usage: python3 gen_cases.py <seed> <out.jsonl>
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import srcspec as S, u256go as G
from z3 import *

SEED = int(sys.argv[1]); OUT = sys.argv[2]
rnd = random.Random(SEED)
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, '..', 'results')
M256 = (1 << 256) - 1
M64 = (1 << 64) - 1
Q96 = 1 << 96
U160 = (1 << 160) - 1
U128 = (1 << 128) - 1
MINP, MAXP = S.MIN_SQRT_PRICE, S.MAX_SQRT_PRICE
CASES = []


def add(fn, args, gen, note=''):
    CASES.append({'fn': fn, 'args': [a if isinstance(a, (list, bool)) else str(a) for a in args], 'gen': gen, 'note': note})


def sparse(limbs=4):
    return sum(rnd.choice([0, 0, 1, 2, 1 << 63, M64, M64 - 1, (1 << 63) + 1, (1 << 32), rnd.getrandbits(64), rnd.getrandbits(64),
                           rnd.getrandbits(rnd.randint(1, 64))]) << (64 * i) for i in range(limbs))


def rbits(k):
    return rnd.getrandbits(rnd.randint(1, k))


def anyv():
    k = rnd.random()
    if k < 0.45:
        return sparse(rnd.randint(1, 4))
    if k < 0.75:
        return rbits(256)
    if k < 0.85:
        return (M256 - rbits(130)) & M256
    return rnd.getrandbits(256)


TICKS = [0, 1, -1, 2, -2, 60, -60, 887272, -887272, 887271, -887271, 887220, -887220, 443636, -443636, 443637, -443637,
         221818, -221818] + [1 << i for i in range(20)] + [-(1 << i) for i in range(20)]


def price():
    k = rnd.random()
    if k < 0.2:
        return S.getSqrtPriceAtTick(rnd.choice(TICKS))
    if k < 0.4:
        return S.getSqrtPriceAtTick(rnd.randint(-887272, 887272))
    if k < 0.55:
        return Q96 + rnd.choice([0, 1, -1, rbits(33), -rbits(33), rbits(64), rbits(90)])
    if k < 0.65:
        return rnd.choice([MINP, MINP + 1, MAXP - 1, MAXP, 1 << 64, (1 << 64) - 1, (1 << 64) + 1, 1 << 128, (1 << 128) - 1,
                           (1 << 128) + 1, (1 << 128) + (1 << 64) - 1, (1 << 127) + M64, (1 << 159) + M64])
    if k < 0.8:
        b = rnd.randint(33, 160)
        return max(MINP, min(MAXP, rnd.getrandbits(b) | (1 << (b - 1))))
    v = max(MINP, min(MAXP, sparse(3) & U160))
    return v


def liq():
    return rnd.choice([1, 2, 1000, 10 ** 18, (1 << 32), (1 << 64) - 1, 1 << 64, (1 << 64) + 1, (1 << 96) - 1, 1 << 96, (1 << 96) + 1,
                       1 << 127, U128, U128 - 1, rbits(128), rbits(128), rbits(64), rbits(100), sparse(2), sparse(2)])


def fee():
    return rnd.choice([0, 1, 100, 500, 3000, 10000, 999999, 1000000, 999, 500000, rnd.randint(0, 10 ** 6)])


# ---------------------------------------------------------------------------------------------
# B. FullMath / UnsafeMath direct, structured operands
def fit_muldiv(a, b, d):
    """shrink a until floor(a*b/d) < 2^256 so that the 512-by-256 path is reached instead of the require"""
    if d == 0:
        return a, b, d
    while a * b // d > M256:
        a >>= rnd.randint(1, 16)
    return a, b, d


for i in range(900):
    a, b, d = anyv(), anyv(), anyv()
    if rnd.random() < 0.85:
        a, b, d = fit_muldiv(a, b, d)
    add(rnd.choice(['mulDiv', 'mulDivRoundingUp']), [a, b, d], 'B.free')
for i in range(700):          # 4-limb denominators: Barrett with a per-modulus reciprocal (FullMath L48/L112 from SqrtPriceMath L47/L71)
    d = sparse(4) | (rnd.choice([1, 1 << 63, M64, rnd.getrandbits(64) | 1, 1 << rnd.randint(0, 63)]) << 192)
    if rnd.random() < 0.15:
        d = 1 << rnd.randint(192, 255)
    if rnd.random() < 0.1:
        d = (1 << rnd.randint(192, 255)) + rnd.choice([1, -1, 1 << 64, 1 << 128])
    a, b = anyv(), anyv()
    a, b, d = fit_muldiv(a, b, d)
    add('mulDivRoundingUp', [a, b, d], 'B.barrett4')
for i in range(400):
    add('divRoundingUp', [anyv(), anyv()], 'B.div')
for i in range(150):
    add('divRoundingUp', [rbits(160) << 96, liq()], 'B.div.amt96', 'SqrtPriceMath L104 form')
    add('divRoundingUp', [liq() << 96, anyv()], 'B.div.n1', 'SqrtPriceMath L52 form')
for i in range(250):
    add('simpleMulDiv', [rbits(rnd.choice([64, 128, 200, 256])), 1 << 128, liq()], 'B.simple.fee128', 'Pool L404 form')
    if i < 120:
        add('simpleMulDiv', [anyv(), anyv(), anyv()], 'B.simple.free')
for i in range(250):          # SwapMath L65
    amt = rnd.choice([rbits(255), sparse(4) >> 1, (1 << 255) - 1 - rbits(40), rbits(128), 10 ** 18 * rnd.randint(1, 10 ** 6)])
    f = fee()
    add('mulDiv', [amt, 10 ** 6 - f, 10 ** 6], 'B.F2', 'SwapMath L65 form')
for i in range(250):          # SwapMath L74 / L104
    f = rnd.choice([1, 100, 500, 3000, 10000, 999999, 999, 500000, rnd.randint(0, 10 ** 6 - 1)])
    amt = rnd.choice([rbits(255), sparse(4) >> 1, rbits(128), rbits(200)])
    a, b, d = fit_muldiv(amt, f, 10 ** 6 - f)
    add('mulDivRoundingUp', [a, b, d], 'B.F3', 'SwapMath L74 form')
for i in range(150):
    add('mulDiv', [liq(), rbits(160), Q96], 'B.F7', 'getAmount1Delta form')
    add('mulDiv', [anyv(), liq(), 1 << 128], 'B.F6', 'Position L94 form')
for i in range(300):          # SqrtPriceMath L97 / L105: amount > 2^160-1, Q96, liquidity
    L = liq()
    hi = min(M256, (L << 160) - 1)
    if hi <= U160:
        continue
    amt = rnd.choice([rnd.randint(U160 + 1, hi), min(hi, sparse(4) | (1 << 160)), hi, hi - rbits(64)])
    add(rnd.choice(['mulDiv', 'mulDivRoundingUp']), [amt, Q96, L], 'B.F5', 'SqrtPriceMath L97/L105 form')
for i in range(700):          # SqrtPriceMath L47: mulDivRoundingUp(n1, P, n1 + amount*P)
    L = liq(); P = price(); n1 = L << 96
    k = rnd.random()
    if k < 0.5:
        target = sparse(4) | (rnd.choice([1, 1 << 63, M64, rnd.getrandbits(64)]) << rnd.choice([64, 128, 192, 192, 192]))
    elif k < 0.7:
        target = 1 << rnd.randint(100, 255)
    elif k < 0.85:
        target = M256 - rbits(rnd.choice([8, 64, 128, 192]))
    else:
        target = n1 + rbits(250)
    if target <= n1:
        continue
    amount = (target - n1) // P
    if amount == 0 or amount * P > M256 or n1 + amount * P > M256:
        continue
    add('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount, True], 'B.F4', 'denominator n1+amount*P near %d bits' % target.bit_length())
for j in range(192, 256):     # exact power-of-two denominators through the caller: P = 2^k, n1 + amount*P = 2^j
    for k in (33, 40, 96):
        L = rnd.getrandbits(j - 96 - 1) | 1 if j - 96 - 1 > 0 else 1
        L = min(L, U128)
        n1 = L << 96
        if (1 << j) <= n1:
            continue
        amount = ((1 << j) - n1) >> k
        if amount << k != (1 << j) - n1 or amount == 0:
            continue
        add('getNextSqrtPriceFromAmount0RoundingUp', [1 << k, L, amount, True], 'B.F4.pow2', 'denominator = 2^%d' % j)

# ---------------------------------------------------------------------------------------------
# C. Barrett with m = 2^256-1 (FullMath L24): direct z3 on the predicates under the caller forms
def z3_barrett_max(form, want_add_m, want_sub1, seed):
    s = Solver(); s.set('timeout', 20000); s.set('random_seed', seed)
    if form == 'F1':        # a = L<<96, b = B-A < 2^160
        L = BitVec('L', 128); b = BitVec('b', 160)
        bc = rnd.getrandbits(159) | (1 << 158) | 1
        X = ZeroExt(128, Concat(ZeroExt(160, L) * BitVecVal(bc, 288), BitVecVal(0, 96)))
        vars_ = {'L': L}; extra = {'b': bc}
    elif form == 'F5':      # a = amount (uint256), b = 2^96
        amt = BitVec('amt', 256)
        X = ZeroExt(160, Concat(amt, BitVecVal(0, 96)))
        s.add(UGT(amt, BitVecVal(U160, 256)))
        vars_ = {'amt': amt}; extra = {}
    elif form == 'F6':      # a = feeGrowth delta (uint256), b = liquidity const
        a = BitVec('a', 256)
        lc = rnd.getrandbits(128) | (1 << 127) | 1
        X = ZeroExt(256, a) * BitVecVal(lc, 512)
        vars_ = {'a': a}; extra = {'liq': lc}
    xl = Extract(255, 0, X); xh = Extract(511, 256, X)
    limb4 = Extract(319, 256, X)
    add_m = And(limb4 == 0, xh != 0)
    ssum = ZeroExt(1, xl) + ZeroExt(1, xh)
    sub1 = UGE(ssum, BitVecVal(M256, 257))
    s.add(add_m if want_add_m else Not(add_m), sub1 if want_sub1 else Not(sub1), xh != 0)
    if s.check() != sat:
        return None
    mod = s.model()
    out = {k: mod.eval(v, model_completion=True).as_long() for k, v in vars_.items()}
    out.update(extra)
    return out


for form in ('F1', 'F5', 'F6'):
    for want_add_m in (False, True):
        for want_sub1 in (False, True):
            for rep in range(3):
                r = z3_barrett_max(form, want_add_m, want_sub1, rnd.randint(1, 1 << 30))
                note = 'z3: m=2^256-1 add_m=%s extra_sub=%s' % (want_add_m, want_sub1)
                if r is None:
                    CASES.append({'fn': None, 'gen': 'C.z3.barrettmax.%s' % form, 'note': note + ' -> no model (unsat/timeout)'})
                    continue
                if form == 'F1':
                    # choose B > b within the price range; getAmount0Delta(A=B-b, B, L, roundUp) reaches mulmod(L<<96, b, not(0))
                    B = min(MAXP, r['b'] + MINP + rnd.getrandbits(100))
                    if B - r['b'] < MINP:
                        continue
                    add('getAmount0Delta', [B - r['b'], B, r['L'], rnd.random() < .5], 'C.z3.barrettmax.F1', note)
                    add('mulDiv', [r['L'] << 96, r['b'], M256], 'C.z3.barrettmax.F1', note + ' (direct, denominator max)')
                elif form == 'F5':
                    add('mulDiv', [r['amt'], Q96, M256], 'C.z3.barrettmax.F5', note)
                    L = U128
                    if r['amt'] * Q96 // L <= M256:
                        add('mulDivRoundingUp', [r['amt'], Q96, L], 'C.z3.barrettmax.F5', note + ' (liquidity max)')
                else:
                    add('mulDiv', [r['a'], r['liq'], 1 << 128], 'C.z3.barrettmax.F6', note)
                    add('mulDiv', [r['a'], r['liq'], M256], 'C.z3.barrettmax.F6', note + ' (direct, denominator max)')

# ---------------------------------------------------------------------------------------------
# D. caller level
for i in range(900):
    A, B = price(), price()
    add('getAmount0Delta', [A, B, liq(), rnd.random() < .5], 'D.amount0')
for i in range(300):
    add('getAmount1Delta', [price(), price(), liq(), rnd.random() < .5], 'D.amount1')
for i in range(150):
    L = rnd.choice([liq(), -liq(), -(1 << 127), (1 << 127) - 1, -1, 1, 0])
    L = max(-(1 << 127), min((1 << 127) - 1, L))
    add('getAmount0DeltaSigned', [price(), price(), L], 'D.amount0signed')
    add('getAmount1DeltaSigned', [price(), price(), L], 'D.amount1signed')
for i in range(500):
    P = price(); L = liq(); n1 = L << 96
    k = rnd.random()
    if k < 0.35:
        amount = rbits(rnd.choice([32, 64, 96, 128, 160]))
        addf = True
    elif k < 0.55:              # amount*P overflows or n1+product overflows: fallback path L52
        amount = rnd.choice([(M256 // P) + rbits(32) + 1, (M256 - n1) // P + rnd.randint(0, 3), rbits(256), M256 // P])
        addf = True
    else:                       # remove: need n1 > amount*P
        if n1 // P == 0:
            continue
        amount = rnd.choice([rnd.randint(1, max(1, n1 // P)), max(1, n1 // P - rbits(20)), max(1, (n1 - 1) // P), 1])
        addf = False
    add('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount & M256, addf], 'D.next0')
for i in range(500):
    P = price(); L = liq()
    amount = rnd.choice([rbits(96), rbits(160), U160, U160 + 1, U160 + rbits(64) + 1, rbits(200), rbits(256), (P * L) >> 96,
                         max(0, ((P * L) >> 96) - rbits(16))])
    add('getNextSqrtPriceFromAmount1RoundingDown', [P, L, amount & M256, rnd.random() < .5], 'D.next1')
for i in range(120):
    add('getNextSqrtPriceFromInput', [price(), liq(), rbits(rnd.choice([64, 128, 200])), rnd.random() < .5], 'D.nextIn')
    add('getNextSqrtPriceFromOutput', [price(), liq(), rbits(rnd.choice([32, 64, 128])), rnd.random() < .5], 'D.nextOut')
add('getNextSqrtPriceFromAmount1RoundingDown', [Q96, 0, 1000, False], 'J.zero', 'README fact: liquidity 0 remove')
add('getNextSqrtPriceFromAmount1RoundingDown', [Q96, 0, 1000, True], 'J.zero', 'liquidity 0 add: Panic 0x12')
add('getNextSqrtPriceFromInput', [0, 1, 1, True], 'J.zero'); add('getNextSqrtPriceFromInput', [Q96, 0, 1, True], 'J.zero')
for i in range(1200):
    cur, tgt = price(), price()
    cur = max(MINP, min(MAXP, cur)); tgt = max(MINP, min(MAXP, tgt))
    L = liq(); f = fee()
    k = rnd.random()
    if k < 0.3:
        rem = -rbits(rnd.choice([40, 64, 100, 128, 160, 200, 255]))
    elif k < 0.6:
        rem = rbits(rnd.choice([40, 64, 100, 128, 160, 200, 255]))
        if f == 10 ** 6:
            f = 999999
    elif k < 0.8:               # sized against the amount needed to reach the target
        need0 = S.wrap(S.getAmount0Delta, tgt, cur, L, True)
        need = need0[1][0] if need0[0] == 'return' else 1 << 100
        rem = -max(1, need * 10 ** 6 // max(1, 10 ** 6 - f) + rnd.randint(-3, 3)) if f < 10 ** 6 else -max(1, need)
    else:
        rem = rnd.choice([-1, 1, -(1 << 255), (1 << 255) - 1, -((1 << 255) - 1), -10 ** 18, 10 ** 18])
        if rem > 0 and f == 10 ** 6:
            f = 999999
    if rem == 0:
        rem = -1
    add('computeSwapStep', [cur, tgt, L, rem, f], 'D.swapstep')
# bor memo sequences inside one call: [2^256-1, den(4 limbs), den, 2^256-1] with den sharing limbs with 2^256-1
for i in range(260):
    L = rnd.choice([U128, U128 - rbits(64), (1 << 127) + rbits(100), rbits(128) | (1 << 127)])
    n1 = L << 96
    cur = rnd.choice([Q96, Q96 + rbits(33), S.getSqrtPriceAtTick(rnd.randint(-200000, 400000)), (1 << 128) + rbits(100), price()])
    cur = max(MINP + 10, min(MAXP, cur))
    pat = rnd.choice(['top1', 'low3ones', 'near_max', 'top_limb_eq', 'low_limb_eq', 'rand4'])
    if pat == 'near_max':
        target = M256 - rbits(rnd.choice([1, 8, 60, 64, 128]))
    elif pat == 'top_limb_eq':
        target = (M64 << 192) | rnd.getrandbits(192)
    elif pat == 'low_limb_eq':
        target = (rnd.getrandbits(191) | (1 << 190)) << 64 | M64
    elif pat == 'low3ones':
        target = (rnd.getrandbits(64) | 1 << 62) << 192 | ((1 << 192) - 1)
    elif pat == 'top1':
        target = (1 << 192) | rnd.getrandbits(192)
    else:
        target = rnd.getrandbits(256) | (1 << 255)
    if target <= n1:
        continue
    amount = (target - n1) // cur
    if amount == 0 or amount * cur > M256:
        continue
    f = rnd.choice([0, 100, 3000])
    rem = -(amount * 10 ** 6 // (10 ** 6 - f) + rnd.randint(0, 2))
    if -rem >= 1 << 255:
        continue
    add('computeSwapStep', [cur, MINP, L, rem, f], 'D.swapstep.memo', 'denominator pattern %s' % pat)
    add('getNextSqrtPriceFromAmount0RoundingUp', [cur, L, amount, True], 'D.next0.memo', 'denominator pattern %s' % pat)

# ---------------------------------------------------------------------------------------------
# E. TickMath.getSqrtPriceAtTick: op-level scan of every positive tick for the DIV(2^256-1, price) branches,
#    and of every tick spacing for Pool.tickSpacingToMaxLiquidityPerTick; then pick ticks per branch signature.
def ratio_q128(abs_tick):
    price_ = S._K[0] if abs_tick & 1 else 1 << 128
    for i in range(1, 20):
        if abs_tick & (1 << i):
            price_ = (price_ * S._K[i]) >> 128
    return price_


scan = {}
if os.environ.get('SKIP_SCAN') != '1':
    for t in range(1, 887273):
        G.TAGS = set()
        q = G.div(G.to_limbs(M256), G.to_limbs(ratio_q128(t)), 'v132')
        sig = frozenset(x for x in G.TAGS if x.startswith('knuth') or x.startswith('2by1') or x.startswith('udivrem.d') or x.startswith('udivrem.shift'))
        G.TAGS = None
        assert G.to_int(q) == M256 // ratio_q128(t), t
        scan.setdefault(sig, []).append(t)
    json.dump({'signatures': [{'tags': sorted(k), 'count': len(v), 'first': v[:5]} for k, v in scan.items()],
               'ticks_scanned': 887272, 'port_vs_exact_mismatch': 0},
              open(os.path.join(RES, 'tick_div_scan.json'), 'w'), indent=1)
    for sig, ts in scan.items():
        rare = any('add_back' in x or 'overflow' in x for x in sig)
        pick = ts if (rare and len(ts) <= 60) else rnd.sample(ts, min(len(ts), 60 if rare else 10))
        for t in pick:
            add('getSqrtPriceAtTick', [t], 'E.tickscan', ','.join(sorted(x for x in sig if 'knuth' in x)))
    sp = {}
    for ts_ in range(1, 32768):
        G.TAGS = set()
        a_ = G.sdiv(G.to_limbs((-887272) & M256), G.to_limbs(ts_), 'v132')
        b_ = G.smod(G.to_limbs((-887272) & M256), G.to_limbs(ts_), 'v132')
        c_ = G.sdiv(G.to_limbs(887272), G.to_limbs(ts_), 'v132')
        nt = (G.to_int(c_) - (G.to_int(a_) - (1 if G.to_int(b_) >> 255 else 0)) + 1) & M256
        d_ = G.div(G.to_limbs(U128), G.to_limbs(nt), 'v132')
        sig = frozenset(G.TAGS)
        G.TAGS = None
        assert G.to_int(d_) == S.tickSpacingToMaxLiquidityPerTick(ts_), ts_
        sp.setdefault(sig, []).append(ts_)
    json.dump({'signatures': [{'tags': sorted(k), 'count': len(v), 'first': v[:5]} for k, v in sp.items()],
               'spacings_scanned': 32767, 'port_vs_exact_mismatch': 0},
              open(os.path.join(RES, 'tickspacing_scan.json'), 'w'), indent=1)
    for sig, ts in sp.items():
        for t in rnd.sample(ts, min(len(ts), 12)):
            add('tickSpacingToMaxLiquidityPerTick', [t], 'E.spacingscan')
for t in TICKS + [887273, -887273, 8388607, -8388608] + [rnd.randint(-887272, 887272) for _ in range(150)]:
    add('getSqrtPriceAtTick', [t], 'E.ticks')
for ts_ in [1, 2, 10, 60, 200, 32767, 32766, 16384, 887, 8872]:
    add('tickSpacingToMaxLiquidityPerTick', [ts_], 'E.spacing')
    add('maxUsableTick', [ts_], 'E.usable'); add('minUsableTick', [ts_], 'E.usable')
for _ in range(60):
    ts_ = rnd.randint(1, 32767)
    add('maxUsableTick', [ts_], 'E.usable'); add('minUsableTick', [ts_], 'E.usable')

# F. getTickAtSqrtPrice
for _ in range(220):
    t = rnd.choice(TICKS[:19] + [rnd.randint(-887272, 887271)])
    t = max(-887272, min(887271, t))
    p = S.getSqrtPriceAtTick(t)
    for dlt in (-1, 0, 1):
        add('getTickAtSqrtPrice', [p + dlt], 'F.tickat.boundary')
for _ in range(200):
    add('getTickAtSqrtPrice', [rnd.randint(MINP, MAXP - 1)], 'F.tickat.random')
    add('getTickAtSqrtPrice', [rnd.getrandbits(rnd.randint(33, 160))], 'F.tickat.bits')
for p in (MINP - 1, MINP, MAXP - 1, MAXP, 0, U160, Q96, 1 << 64, 1 << 128, (1 << 128) - 1):
    add('getTickAtSqrtPrice', [p], 'F.tickat.edge')

# ---------------------------------------------------------------------------------------------
# G. TickBitmap: compress via direct z3 on the uint256 branch predicates (ticks int24, spacing 1..32767)
def z3_compress(tick_sign, relation, rem_zero, seed):
    s = Solver(); s.set('timeout', 10000); s.set('random_seed', seed)
    t = BitVec('t', 32); sp_ = BitVec('sp', 32)
    s.add(sp_ >= 1, sp_ <= 32767, t >= -887273, t <= 887272)
    at = If(t < 0, -t, t)
    s.add(t < 0 if tick_sign < 0 else (t > 0 if tick_sign > 0 else t == 0))
    if relation == 'lt':
        s.add(ULT(at, sp_))
    elif relation == 'eq':
        s.add(at == sp_)
    else:
        s.add(UGT(at, sp_))
    if tick_sign != 0:
        s.add((URem(at, sp_) == 0) if rem_zero else (URem(at, sp_) != 0))
    if s.check() != sat:
        return None
    m = s.model()
    tv = m.eval(t, model_completion=True).as_signed_long(); sv = m.eval(sp_, model_completion=True).as_long()
    return tv, sv


for tick_sign in (-1, 0, 1):
    for relation in ('lt', 'eq', 'gt'):
        for rem_zero in (True, False):
            for rep in range(4):
                r = z3_compress(tick_sign, relation, rem_zero, rnd.randint(1, 1 << 30))
                if r:
                    add('compress', [r[0], r[1]], 'G.z3.compress', 'sign=%d |tick| %s spacing rem_zero=%s' % (tick_sign, relation, rem_zero))
for _ in range(250):
    add('compress', [rnd.randint(-887273, 887272), rnd.randint(1, 32767)], 'G.compress.random')
for t in (-887272, -887273, 887272, -1, 0, 1, -8388608, 8388607):
    for sp_ in (1, 2, 60, 32767, 0, -1, -60):
        add('compress', [t, sp_], 'G.compress.edge')
for t in list(range(-520, 520, 7)) + [-887272, 887272, -8388608, 8388607] + [rnd.randint(-(1 << 23), (1 << 23) - 1) for _ in range(120)]:
    add('position', [t], 'G.position')
for bp in range(256):           # every shift amount 0..255 through shl(bitPos,1), max >> (255-bitPos), ~((1<<bitPos)-1)
    sp_ = rnd.choice([1, 1, 10, 60, 200])
    base = rnd.choice([0, 256, -256, -512, 2560])
    tick = (base + bp) * sp_
    flips = [tick, (base + rnd.randint(0, 255)) * sp_, (base + rnd.randint(0, 255)) * sp_]
    add('flipThenNext', [flips, sp_, tick + rnd.randint(0, sp_ - 1), True], 'G.flip.sweep', 'bitPos %d' % bp)
    add('flipThenNext', [flips, sp_, (base + rnd.randint(0, 255)) * sp_ - 1, False], 'G.flip.sweep', 'bitPos %d' % bp)
for _ in range(150):
    sp_ = rnd.choice([1, 2, 10, 60, 200, 32767, rnd.randint(1, 32767)])
    lim = 887272 // sp_
    flips = [rnd.randint(-lim, lim) * sp_ for _ in range(rnd.randint(0, 6))]
    tick = rnd.randint(-887272, 887272)
    add('flipThenNext', [flips, sp_, tick, rnd.random() < .5], 'G.flip.random')
add('flipThenNext', [[61], 60, 0, True], 'G.flip.misaligned', 'TickMisaligned revert')

# H. BitMath
for k in range(256):
    add('mostSignificantBit', [1 << k], 'H.msb.pow2')
    add('leastSignificantBit', [1 << k], 'H.lsb.pow2')
    if k % 3 == 0:
        add('mostSignificantBit', [(1 << k) | rbits(k) if k else 1], 'H.msb.rand')
        add('leastSignificantBit', [((rnd.getrandbits(256) | 1) << k) & M256], 'H.lsb.rand')
        add('mostSignificantBit', [(1 << (k + 1)) - 1], 'H.msb.ones')
add('mostSignificantBit', [0], 'J.zero'); add('leastSignificantBit', [0], 'J.zero')

# I. sign extension, arithmetic shifts, packing
for _ in range(150):
    add('slot0Tick', [rnd.choice([rnd.getrandbits(256), sparse(4), (rnd.getrandbits(72) << 184) | (rnd.choice([0x7fffff, 0x800000, 0xffffff, 0, 1, 0xf27618, 0x0d89e8]) << 160) | rnd.getrandbits(160)])], 'I.slot0tick')
I128MIN, I128MAX = -(1 << 127), (1 << 127) - 1
E128 = [0, 1, -1, I128MAX, I128MIN, I128MIN + 1, I128MAX - 1, 1 << 64, -(1 << 64), (1 << 64) - 1, -(1 << 63), 1 << 126, -(1 << 126)]
for _ in range(220):
    x = rnd.choice([0, 1, U128, U128 - 1, 1 << 127, rbits(128), sparse(2)])
    y = rnd.choice(E128 + [rbits(127), -rbits(127), -x, -x - 1, U128 - x if U128 - x <= I128MAX else I128MAX, 1 - x])
    y = max(I128MIN, min(I128MAX, y))
    add('addDelta', [x, y], 'I.addDelta')


def bd():
    a0 = rnd.choice(E128 + [rbits(127), -rbits(127)]); a1 = rnd.choice(E128 + [rbits(127), -rbits(127)])
    return S.toBalanceDeltaRaw(max(I128MIN, min(I128MAX, a0)), max(I128MIN, min(I128MAX, a1)))


for _ in range(220):
    add('balanceDeltaAdd', [bd(), bd()], 'I.bdAdd'); add('balanceDeltaSub', [bd(), bd()], 'I.bdSub')
for _ in range(80):
    a0 = max(I128MIN, min(I128MAX, rnd.choice(E128 + [rbits(127), -rbits(127)])))
    a1 = max(I128MIN, min(I128MAX, rnd.choice(E128 + [rbits(127), -rbits(127)])))
    add('toBalanceDeltaRaw', [a0, a1], 'I.toBD'); add('toBeforeSwapDeltaRaw', [a0, a1], 'I.toBSD')
    v = bd()
    add('balanceDeltaAmount0', [v], 'I.bd0'); add('balanceDeltaAmount1', [v], 'I.bd1')
    add('beforeSwapSpecified', [v], 'I.bs0'); add('beforeSwapUnspecified', [v], 'I.bs1')
for _ in range(150):
    a, b = rnd.choice([rbits(160), U160, 0, 1, Q96]), rnd.choice([rbits(160), U160, 0, 1, Q96])
    add('absDiff', [a, b], 'I.absDiff')
    add('absDiff', [a, a], 'I.absDiff')
for v in [0, 1, I128MAX, I128MAX + 1, U128, U128 + 1, U160, U160 + 1, (1 << 255) - 1, 1 << 255, M256, rbits(256), rbits(128)]:
    add('toInt128FromUint256', [v], 'I.cast'); add('toInt256', [v], 'I.cast'); add('toUint128FromUint256', [v], 'I.cast'); add('toUint160', [v], 'I.cast')
for v in [0, 1, -1, I128MAX, I128MIN, I128MAX + 1, I128MIN - 1, (1 << 255) - 1, -(1 << 255)]:
    add('toInt128FromInt256', [v], 'I.cast')
for v in E128:
    add('toUint128FromInt128', [v], 'I.cast')
for _ in range(100):
    add('calculateSwapFee', [rnd.choice([0, 1, 1000, 4095, 4096 + 5, 65535, rnd.randint(0, 65535)]), rnd.choice([0, 1, 3000, 10 ** 6, 10 ** 6 - 1, 16777215, rnd.randint(0, 16777215)])], 'I.swapfee')
for _ in range(60):
    add('getSqrtPriceTarget', [rnd.random() < .5, rbits(160), rbits(160)], 'I.target')

# J. division by zero and friends (EVM-defined results)
for x in (0, 1, 7, M256, 1 << 255):
    add('divRoundingUp', [x, 0], 'J.zero'); add('divRoundingUp', [0, x], 'J.zero'); add('divRoundingUp', [x, x], 'J.eq')
    add('simpleMulDiv', [x, x, 0], 'J.zero'); add('mulDiv', [x, x, 0], 'J.zero'); add('mulDivRoundingUp', [x, 1, 0], 'J.zero')
    add('mulDiv', [x, 1, x], 'J.eq'); add('mulDiv', [x, x, 1], 'J.one'); add('mulDiv', [x, M256, M256], 'J.max')
    add('mulDivRoundingUp', [x, M256, M256], 'J.max'); add('mulDiv', [M256, M256, x], 'J.max'); add('mulDivRoundingUp', [M256, M256, M256], 'J.max')
add('mulDiv', [M256, M256, M256], 'J.max'); add('mulDiv', [M256, M256 - 1, M256], 'J.max'); add('mulDivRoundingUp', [M256, M256 - 1, M256], 'J.max')
add('mulDivRoundingUp', [M256, M256 - 1, M256 - 1], 'J.max'); add('mulDiv', [1 << 255, 2, 1], 'J.overflow'); add('mulDiv', [1 << 128, 1 << 128, 1], 'J.overflow')

with open(OUT, 'w') as f:
    for c in CASES:
        f.write(json.dumps(c) + '\n')
from collections import Counter
print(json.dumps(Counter(c['gen'] for c in CASES).most_common(), indent=0)[:3000])
print('total', len(CASES), 'no-model notes', sum(1 for c in CASES if c['fn'] is None))
