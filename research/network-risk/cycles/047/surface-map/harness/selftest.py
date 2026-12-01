#!/usr/bin/env python3
"""Differential self-test of SrcProbe against the python reference model, with negative controls.
python3 -I selftest.py --rpc http://127.0.0.1:18547 [--n 400] [--seed 47]
"""
import sys, os, json, random, argparse, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('probe', os.path.join(HERE, 'probe.py'))
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)

from decimal import Decimal
ap = argparse.ArgumentParser()
ap.add_argument('--rpc', default='http://127.0.0.1:18547')
ap.add_argument('--addr', default=P.PROBE_ADDR)
ap.add_argument('--n', type=int, default=300)
ap.add_argument('--seed', type=int, default=47)
args = ap.parse_args()
rnd = random.Random(args.seed)
code = open(os.path.join(P.RES, 'SrcProbe.runtime.hex')).read().strip()
if not code.startswith('0x'): code = '0x' + code
pr = P.Probe(args.rpc, args.addr, code)


# ---- generators
def u(bits):
    r = rnd.random()
    if r < 0.15: return rnd.choice([0, 1, 2, (1 << bits) - 1, (1 << bits) - 2, 1 << (bits - 1), (1 << (bits - 1)) - 1, (1 << (bits // 2)), (1 << (bits // 2)) - 1])
    k = rnd.randint(1, bits)
    return rnd.getrandbits(k)


def i(bits):
    v = u(bits)
    if bits > 1 and rnd.random() < 0.5: v = -(v >> 1) if rnd.random() < .5 else -v
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return max(lo, min(hi, v))


def sqrtp():
    r = rnd.random()
    if r < 0.1: return rnd.choice([P.MIN_SQRT, P.MAX_SQRT, P.MIN_SQRT + 1, P.MAX_SQRT - 1, P.Q96, 1, 0, (1 << 160) - 1])
    if r < 0.6:  # valid price from tick
        return int(P.ref_sqrt_at_tick_exact(rnd.randint(P.MIN_TICK, P.MAX_TICK)))
    return rnd.getrandbits(rnd.randint(33, 160))


def liq(): return u(128)


def fee(): return rnd.choice([0, 1, 100, 500, 3000, 10000, 999999, 1000000, rnd.randint(0, 1000000)])


def wrap(f):
    def g(*a):
        try:
            return ('ok', f(*a))
        except (P.Rev, ZeroDivisionError):
            return ('revert', None)
    return g


def m_(x, bits): return x & ((1 << bits) - 1)


def tupl(x): return list(x) if isinstance(x, (tuple, list)) else [x]


# name, sig, outs, gen, ref
def mk_cases():
    C = []

    def add(sig, outs, gen, ref): C.append((sig, outs, gen, wrap(ref)))
    U = 'uint256'
    add('mulDiv(uint256,uint256,uint256)', [U], lambda: (u(256), u(256), u(256)), lambda a, b, d: [P.ref_mulDiv(a, b, d)])
    add('mulDivRoundingUp(uint256,uint256,uint256)', [U], lambda: (u(256), u(256), u(256)), lambda a, b, d: [P.ref_mulDivUp(a, b, d)])
    g4 = lambda: (sqrtp(), liq(), u(rnd.choice([8, 64, 128, 200, 256])), rnd.random() < .5)
    add('getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)', ['uint160'], g4, lambda s, l, a, ad: [P.ref_next0(s, l, a, ad)])
    add('getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)', ['uint160'], g4, lambda s, l, a, ad: [P.ref_next1(s, l, a, ad)])
    add('getNextSqrtPriceFromInput(uint160,uint128,uint256,bool)', ['uint160'], g4, lambda s, l, a, z: [P.ref_input(s, l, a, z)])
    add('getNextSqrtPriceFromOutput(uint160,uint128,uint256,bool)', ['uint160'], g4, lambda s, l, a, z: [P.ref_output(s, l, a, z)])
    g_ab = lambda: (sqrtp(), sqrtp(), liq(), rnd.random() < .5)
    add('getAmount0Delta(uint160,uint160,uint128,bool)', [U], g_ab, lambda a, b, l, r: [P.ref_a0(a, b, l, r)])
    add('getAmount1Delta(uint160,uint160,uint128,bool)', [U], g_ab, lambda a, b, l, r: [P.ref_a1(a, b, l, r)])
    add('absDiff(uint160,uint160)', [U], lambda: (sqrtp(), sqrtp()), lambda a, b: [abs(a - b)])
    g_abl = lambda: (sqrtp(), sqrtp(), i(128))
    add('getAmount0DeltaSigned(uint160,uint160,int128)', ['int256'], g_abl, lambda a, b, l: [_signed(P.ref_a0, a, b, l)])
    add('getAmount1DeltaSigned(uint160,uint160,int128)', ['int256'], g_abl, lambda a, b, l: [_signed(P.ref_a1, a, b, l)])
    g_step = lambda: (sqrtp(), sqrtp(), liq(), rnd.choice([i(256), -i(128), i(128)]), fee())
    add('computeSwapStep(uint160,uint160,uint128,int256,uint24)', ['uint160', U, U, U], g_step, lambda c, t, l, r, f: list(P.ref_step(c, t, l, r, f)))
    add('getSqrtPriceTarget(bool,uint160,uint160)', ['uint160'], lambda: (rnd.random() < .5, sqrtp(), sqrtp()), lambda z, n, l: [P.ref_target(z, n, l)])
    add('mostSignificantBit(uint256)', ['uint8'], lambda: (u(256),), lambda x: [P.msb(x)] if x else _rev())
    add('leastSignificantBit(uint256)', ['uint8'], lambda: (u(256),), lambda x: [P.lsb(x)] if x else _rev())
    add('compress(int24,int24)', ['int24'], lambda: (i(24), rnd.choice([1, 2, 3, 10, 60, 200, 32767, rnd.randint(1, 32767)])), lambda t, s: [t // s])
    add('position(int24)', ['int16', 'uint8'], lambda: (i(24),), lambda t: [s16(t >> 8), t & 255])
    add('addDelta(uint128,int128)', ['uint128'], lambda: (u(128), i(128)), lambda x, y: [x + y] if 0 <= x + y < (1 << 128) else _rev())
    add('divRoundingUp(uint256,uint256)', [U], lambda: (u(256), u(256)), lambda x, y: [(x // y) + (1 if x % y else 0)] if y else [0])
    add('simpleMulDiv(uint256,uint256,uint256)', [U], lambda: (u(256), u(256), u(256)), lambda a, b, d: [((a * b) % P.M256) // d] if d else [0])
    add('toUint160(uint256)', ['uint160'], lambda: (u(256),), lambda x: [x] if x < 1 << 160 else _rev())
    add('toUint128FromUint256(uint256)', ['uint128'], lambda: (u(256),), lambda x: [x] if x < 1 << 128 else _rev())
    add('toUint128FromInt128(int128)', ['uint128'], lambda: (i(128),), lambda x: [x] if x >= 0 else _rev())
    add('toInt128FromInt256(int256)', ['int128'], lambda: (i(256),), lambda x: [x] if -(1 << 127) <= x < (1 << 127) else _rev())
    add('toInt256(uint256)', ['int256'], lambda: (u(256),), lambda x: [x] if x < 1 << 255 else _rev())
    add('toInt128FromUint256(uint256)', ['int128'], lambda: (u(256),), lambda x: [x] if x < 1 << 127 else _rev())
    add('getZeroForOneFee(uint24)', ['uint16'], lambda: (u(24),), lambda s: [s & 0xfff])
    add('getOneForZeroFee(uint24)', ['uint16'], lambda: (u(24),), lambda s: [s >> 12])
    add('isValidProtocolFee(uint24)', ['bool'], lambda: (rnd.choice([u(24), (rnd.randint(0, 1100) << 12) | rnd.randint(0, 1100)]),), lambda s: [(s & 0xfff) <= 1000 and (s >> 12) <= 1000])
    add('calculateSwapFee(uint16,uint24)', ['uint24'], lambda: (rnd.choice([rnd.randint(0, 1000), u(16)]), rnd.choice([fee(), u(24)])), lambda p, l: [P.ref_calcSwapFee(p & 0xfff, l)])
    add('isDynamicFee(uint24)', ['bool'], lambda: (rnd.choice([0x800000, u(24)]),), lambda s: [s == 0x800000])
    add('isValidLPFee(uint24)', ['bool'], lambda: (rnd.choice([fee(), u(24)]),), lambda s: [s <= 1000000])
    add('validateLPFee(uint24)', [], lambda: (rnd.choice([fee(), u(24)]),), lambda s: [] if s <= 1000000 else _rev())
    add('getInitialLPFee(uint24)', ['uint24'], lambda: (rnd.choice([fee(), u(24), 0x800000]),), lambda s: [0] if s == 0x800000 else ([s] if s <= 1000000 else _rev()))
    add('isOverride(uint24)', ['bool'], lambda: (u(24),), lambda s: [bool(s & 0x400000)])
    add('removeOverrideFlag(uint24)', ['uint24'], lambda: (u(24),), lambda s: [s & 0xBFFFFF])
    add('removeOverrideFlagAndValidate(uint24)', ['uint24'], lambda: (rnd.choice([fee() | 0x400000, fee(), u(24)]),), lambda s: [s & 0xBFFFFF] if (s & 0xBFFFFF) <= 1000000 else _rev())
    add('tickSpacingToMaxLiquidityPerTick(int24)', ['uint128'], lambda: (rnd.choice([1, 2, 10, 60, 200, 32767, rnd.randint(1, 32767)]),), lambda s: [P.ref_maxliq(s)])
    add('maxUsableTick(int24)', ['int24'], lambda: (rnd.randint(1, 32767),), lambda s: [(P.MAX_TICK // s) * s])
    add('minUsableTick(int24)', ['int24'], lambda: (rnd.randint(1, 32767),), lambda s: [-((-P.MIN_TICK) // s) * s])
    add('toBalanceDeltaRaw(int128,int128)', ['int256'], lambda: (i(128), i(128)), lambda a, b: [P.bd_s(P.bd(a, b))])
    g_bd = lambda: (P.bd_s(P.bd(i(128), i(128))), P.bd_s(P.bd(i(128), i(128))))
    add('balanceDeltaAdd(int256,int256)', ['int256'], g_bd, lambda a, b: _bd_op(a, b, 1))
    add('balanceDeltaSub(int256,int256)', ['int256'], g_bd, lambda a, b: _bd_op(a, b, -1))
    add('balanceDeltaAmount0(int256)', ['int128'], lambda: (i(256),), lambda d: [P.bd_a0(d)])
    add('balanceDeltaAmount1(int256)', ['int128'], lambda: (i(256),), lambda d: [P.bd_a1(d)])
    add('toBeforeSwapDeltaRaw(int128,int128)', ['int256'], lambda: (i(128), i(128)), lambda a, b: [P.bd_s(P.bd(a, b))])
    add('beforeSwapSpecified(int256)', ['int128'], lambda: (i(256),), lambda d: [P.bd_a0(d)])
    add('beforeSwapUnspecified(int256)', ['int128'], lambda: (i(256),), lambda d: [P.bd_a1(d)])
    B32 = lambda: rnd.getrandbits(256)
    add('slot0SqrtPriceX96(bytes32)', ['uint160'], lambda: (B32(),), lambda p: [p & P.M160])
    add('slot0Tick(bytes32)', ['int24'], lambda: (B32(),), lambda p: [P.s24(p >> 160)])
    add('slot0ProtocolFee(bytes32)', ['uint24'], lambda: (B32(),), lambda p: [(p >> 184) & 0xffffff])
    add('slot0LpFee(bytes32)', ['uint24'], lambda: (B32(),), lambda p: [(p >> 208) & 0xffffff])
    add('slot0SetSqrtPriceX96(bytes32,uint160)', ['bytes32'], lambda: (B32(), u(160)), lambda p, v: [(((p & ~P.M160) | (v & P.M160)) % P.M256).to_bytes(32,'big')])
    add('slot0SetTick(bytes32,int24)', ['bytes32'], lambda: (B32(), i(24)), lambda p, v: [(((p & ~(0xffffff << 160)) | ((v & 0xffffff) << 160)) % P.M256).to_bytes(32,'big')])
    add('slot0SetProtocolFee(bytes32,uint24)', ['bytes32'], lambda: (B32(), u(24)), lambda p, v: [(((p & ~(0xffffff << 184)) | ((v & 0xffffff) << 184)) % P.M256).to_bytes(32,'big')])
    add('slot0SetLpFee(bytes32,uint24)', ['bytes32'], lambda: (B32(), u(24)), lambda p, v: [(((p & ~(0xffffff << 208)) | ((v & 0xffffff) << 208)) % P.M256).to_bytes(32,'big')])
    add('calculatePositionKey(address,int24,int24,bytes32)', ['bytes32'], lambda: (rnd.getrandbits(160), i(24), i(24), B32()),
        lambda o, lo, hi, s: [P.keccak256(o.to_bytes(20, 'big') + (lo % (1 << 24)).to_bytes(3, 'big') + (hi % (1 << 24)).to_bytes(3, 'big') + s.to_bytes(32, 'big'))])
    add('computeDeltaSlot(address,address)', ['bytes32'], lambda: (rnd.getrandbits(160), rnd.getrandbits(160)),
        lambda t, c: [P.keccak256(t.to_bytes(32, 'big') + c.to_bytes(32, 'big'))])
    add('currencyToId(address)', ['uint256'], lambda: (rnd.getrandbits(160),), lambda c: [c])
    add('currencyFromId(uint256)', ['address'], lambda: (rnd.choice([u(256), rnd.getrandbits(160)]),), lambda x: [x & P.M160])
    add('hasPermission(address,uint160)', ['bool'], lambda: (rnd.getrandbits(160), 1 << rnd.randint(0, 13)), lambda h, f: [bool(h & f)])
    add('isValidHookAddress(address,uint24)', ['bool'], lambda: (rnd.choice([0, rnd.getrandbits(160), rnd.getrandbits(160) & ~0x3fff]), rnd.choice([0x800000, 3000, u(24)])), lambda h, f: [_valid_hook(h, f)])
    return C


def _rev(): raise P.Rev


def _div0(): raise P.Rev


def s16(x):
    x &= 0xffff
    return x - 65536 if x >> 15 else x


def _signed(fn, a, b, l):
    if l < 0:
        return fn(a, b, -l, False)
    r = fn(a, b, l, True)
    return -r


def _bd_op(a, b, sg):
    a0, a1, b0, b1 = P.bd_a0(a), P.bd_a1(a), P.bd_a0(b), P.bd_a1(b)
    r0, r1 = a0 + sg * b0, a1 + sg * b1
    lim = lambda x: -(1 << 127) <= x < (1 << 127)
    if not (lim(r0) and lim(r1)): raise P.Rev
    return [P.bd_s(P.bd(r0, r1))]


def _valid_hook(h, fee):
    f = lambda m: bool(h & m)
    if not f(1 << 7) and f(1 << 3): return False
    if not f(1 << 6) and f(1 << 2): return False
    if not f(1 << 10) and f(1 << 1): return False
    if not f(1 << 8) and f(1 << 0): return False
    if h == 0: return fee != 0x800000
    return (h & 0x3fff) > 0 or fee == 0x800000


def run_case(sig, outs, gen, ref, n, mutate=None):
    items, argl = [], []
    for _ in range(n):
        a = gen()
        # keep arguments inside ABI types
        argl.append(a)
        items.append((sig, list(a), outs))
    res = pr.batch(items)
    bad = []
    stats = {'ok': 0, 'revert': 0}
    for a, (kind, val) in zip(argl, res):
        exp = ref(*a)
        if exp[0] == 'ok':
            ev = exp[1]
            if kind != 'ok' or val != ev:
                bad.append((a, exp, (kind, val)))
            else:
                stats['ok'] += 1
        else:
            if kind != 'revert':
                bad.append((a, exp, (kind, val)))
            else:
                stats['revert'] += 1
    return len(items), stats, bad


def const_checks(report):
    """TickMath Q128 table, recomputed from Decimal, vs the literals in src/libraries/TickMath.sol; plus a planted-fault control."""
    import re
    src = open(os.path.join(HERE, '..', 'tree', 'src', 'libraries', 'TickMath.sol')).read()
    lits = [int(x, 16) for x in re.findall(r"price \* (0x[0-9a-f]+)\) >> 128", src)]
    lits.insert(0, int(re.search(r"price = absTick & 0x1 != 0 \? (0x[0-9a-f]+)", src).group(1), 16))
    exp = [int((Decimal(2) ** 128) / (Decimal('1.0001') ** (Decimal(2) ** i / 2)) + Decimal('0.5')) for i in range(20)]
    diffs = [i for i in range(20) if lits[i] != exp[i]]
    mut = list(lits); mut[7] ^= 1
    ctl = [i for i in range(20) if mut[i] != exp[i]]
    report['TickMathConstants'] = {'count': len(lits), 'mismatching_indices': diffs, 'negative_control_flipped_bit_in_idx7_detected': ctl == [7]}
    print('TickMathConstants', report['TickMathConstants'])
    return len(diffs) + (0 if ctl == [7] else 1)


def controls(report):
    """Negative controls: the same differential, but with a planted fault in the REFERENCE side. Each must report >0 mismatches."""
    C = {c[0]: c for c in mk_cases()}
    faults = {
        'mulDiv(uint256,uint256,uint256)': lambda a, b, d: [P.ref_mulDiv(a, b, d) + (1 if (a * b) % d else 0)] if d and a * b // d < P.M256 - 1 else [P.ref_mulDiv(a, b, d)],
        'getAmount1Delta(uint160,uint160,uint128,bool)': lambda a, b, l, r: [P.ref_a1(a, b, l, not r)],
        'compress(int24,int24)': lambda t, s: [int(t / s)],
        'getSqrtPriceTarget(bool,uint160,uint160)': lambda z, n, l: [max(n, l)],
        'addDelta(uint128,int128)': lambda x, y: [x + y] if -1 < x + y < (1 << 129) else _rev(),
        'calculateSwapFee(uint16,uint24)': lambda p, l: [(p & 0xfff) + l],
        'slot0Tick(bytes32)': lambda p: [(p >> 160) & 0xffffff],
        'mostSignificantBit(uint256)': lambda x: [P.lsb(x)] if x else _rev(),
        'balanceDeltaAmount1(int256)': lambda d: [d & ((1 << 128) - 1)],
        'computeSwapStep(uint160,uint160,uint128,int256,uint24)': lambda c, t, l, r, f: list(P.ref_step(c, t, l, r, f)[:3]) + [0],
    }
    out = {}
    for sig, fr in faults.items():
        _, outs, gen, _r = C[sig]
        n, stats, bad = run_case(sig, outs, gen, wrap(fr), args.n)
        out[sig] = {'n': n, 'planted_fault_mismatches': len(bad)}
        print('CONTROL', sig, 'planted-fault mismatches:', len(bad))
    report['negative_controls'] = out
    return sum(1 for v in out.values() if v['planted_fault_mismatches'] == 0)


def bit_checks(report):
    """Exhaustive over single bits and neighbours: msb/lsb for 2^k, 2^k-1, 2^k+1, 3*2^k, all-ones shifted; 256 positions each."""
    xs = []
    for k in range(256):
        for v in (1 << k, (1 << k) - 1, (1 << k) + 1, (3 << k) % P.M256, ((1 << 256) - 1) >> k, ((1 << 256) - (1 << k)) % P.M256):
            if v: xs.append(v)
    xs = sorted(set(xs))
    bad = 0
    for sig, f in (('mostSignificantBit(uint256)', P.msb), ('leastSignificantBit(uint256)', P.lsb)):
        res = pr.batch([(sig, [x], ['uint8']) for x in xs])
        for x, (k, v) in zip(xs, res):
            if k != 'ok' or v[0] != f(x): bad += 1
    report['BitMath_exhaustive'] = {'values_each': len(xs), 'mismatches': bad}
    print('BitMath_exhaustive', report['BitMath_exhaustive'])
    return bad


def main():
    report = {'seed': args.seed, 'rpc': args.rpc, 'addr': args.addr, 'cases': {}, 'total_calls': 0}
    allbad = 0
    for sig, outs, gen, ref in mk_cases():
        n, stats, bad = run_case(sig, outs, gen, ref, args.n)
        report['cases'][sig] = {'n': n, **stats, 'mismatches': len(bad)}
        if bad:
            report['cases'][sig]['first_mismatch'] = [str(x) for x in bad[0]]
            for b_ in bad[:3]: print('   MISMATCH', b_)
        allbad += len(bad)
        print(f"{sig:80s} n={n:4d} ok={stats['ok']:4d} rev={stats['revert']:4d} mismatches={len(bad)}")
    # ---- TickMath properties (independent of any table algorithm)
    tm_bad = tm_checks(report)
    # ---- TickBitmap model
    tb_bad = tb_checks(report)
    # ---- parse* + transient slots
    misc_bad = misc_checks(report)
    bb = bit_checks(report)
    c_bad = const_checks(report) + bb
    ctl_missed = controls(report)
    report['negative_controls_missed'] = ctl_missed
    report['total_mismatches'] = allbad + tm_bad + tb_bad + misc_bad + c_bad
    report['total_calls'] = pr.n
    json.dump(report, open(os.path.join(P.RES, 'selftest.json'), 'w'), indent=1)
    print('TOTAL calls', pr.n, 'mismatches', report['total_mismatches'])


def tm_checks(report):
    bad = 0
    # exact sqrt price comparison against Decimal reference (relative error bound), plus invariants
    ticks = [P.MIN_TICK, P.MAX_TICK, P.MIN_TICK + 1, P.MAX_TICK - 1, 0, 1, -1, 2, -2] + [rnd.randint(P.MIN_TICK, P.MAX_TICK) for _ in range(args.n * 2)]
    ticks += [rnd.randint(-5000, 5000) for _ in range(args.n)]
    res = pr.batch([('getSqrtPriceAtTick(int24)', [t], ['uint160']) for t in ticks])
    px = {}
    maxrel = 0
    for t, (k, v) in zip(ticks, res):
        if k != 'ok': bad += 1; continue
        p = v[0]; px[t] = p
        ex = P.ref_sqrt_at_tick_exact(t)
        rel = abs(Decimal(p) - ex) / ex
        maxrel = max(maxrel, rel)
        if rel > Decimal('1e-18') and abs(Decimal(p) - ex) > 2: bad += 1; print('TM sqrt mismatch', t, p, ex)
    # out of range ticks revert
    oor = [P.MIN_TICK - 1, P.MAX_TICK + 1, -(1 << 23), (1 << 23) - 1]
    res = pr.batch([('getSqrtPriceAtTick(int24)', [t], ['uint160']) for t in oor])
    for t, (k, v) in zip(oor, res):
        if k != 'revert': bad += 1
    # inverse: getTickAtSqrtPrice(getSqrtPriceAtTick(t)) == t
    ks = list(px)
    res = pr.batch([('getTickAtSqrtPrice(uint160)', [px[t]], ['int24']) for t in ks])
    for t, (k, v) in zip(ks, res):
        if t == P.MAX_TICK:
            if k != 'revert': bad += 1  # price at MAX_TICK is rejected (>= MAX_SQRT_PRICE)
        elif k != 'ok' or v[0] != t:
            bad += 1; print('TM inverse mismatch', t, px[t], k, v)
    # random prices: floor property getSqrt(tick) <= p < getSqrt(tick+1); and bounds
    prices = [rnd.randint(P.MIN_SQRT, P.MAX_SQRT - 1) for _ in range(args.n)] + [int(P.ref_sqrt_at_tick_exact(rnd.randint(P.MIN_TICK, P.MAX_TICK - 1))) + rnd.randint(-3, 3) for _ in range(args.n)]
    prices += [P.MIN_SQRT, P.MIN_SQRT + 1, P.MAX_SQRT - 1, P.MAX_SQRT, P.MIN_SQRT - 1, P.MAX_SQRT + 1, 0, (1 << 160) - 1]
    # log-uniform prices
    prices += [rnd.getrandbits(rnd.randint(33, 160)) for _ in range(args.n)]
    res = pr.batch([('getTickAtSqrtPrice(uint160)', [p], ['int24']) for p in prices])
    chk = []
    for p, (k, v) in zip(prices, res):
        inrange = P.MIN_SQRT <= p < P.MAX_SQRT
        if inrange != (k == 'ok'):
            bad += 1; print('TM range mismatch', p, k, v)
        elif k == 'ok':
            chk.append((p, v[0]))
    r1 = pr.batch([('getSqrtPriceAtTick(int24)', [t], ['uint160']) for _, t in chk])
    r2 = pr.batch([('getSqrtPriceAtTick(int24)', [t + 1], ['uint160']) for _, t in chk])
    for (p, t), a, b in zip(chk, r1, r2):
        if a[0] != 'ok' or b[0] != 'ok' or not (a[1][0] <= p < b[1][0]): bad += 1; print('TM floor mismatch', p, t, a, b)
    report['TickMath'] = {'ticks': len(ticks), 'prices': len(prices), 'max_rel_err_vs_decimal': str(maxrel), 'mismatches': bad}
    print('TickMath', report['TickMath'])
    return bad


def tb_checks(report):
    bad = 0
    ncase = args.n
    for _ in range(ncase):
        s = rnd.choice([1, 2, 3, 10, 60, 200, 32767, rnd.randint(1, 32767)])
        lo, hi = P.MIN_TICK // s, P.MAX_TICK // s
        base = rnd.choice([0, lo, hi, rnd.randint(lo, hi), rnd.randint(-300, 300)])
        flips = list({max(lo, min(hi, base + rnd.randint(-600, 600))) for _ in range(rnd.randint(0, 8))})
        flips_t = [c * s for c in flips]
        q = rnd.choice([base, rnd.choice(flips) if flips else base, rnd.randint(lo, hi)]) * s + rnd.choice([0, 0, rnd.randint(-s, s)])
        q = max(P.MIN_TICK, min(P.MAX_TICK, q))
        lte = rnd.random() < .5
        # model
        words = {}
        for c in flips:
            words[c >> 8] = words.get(c >> 8, 0) ^ (1 << (c & 255))
        comp = q // s
        if lte:
            w, b = comp >> 8, comp & 255
            masked = words.get(w, 0) & ((1 << (b + 1)) - 1)
            nxt = (comp - (b - P.msb(masked))) * s if masked else (comp - b) * s
            init = masked != 0
        else:
            comp += 1
            w, b = comp >> 8, comp & 255
            masked = words.get(w, 0) & ~((1 << b) - 1) & (P.M256 - 1)
            nxt = (comp + (P.lsb(masked) - b)) * s if masked else (comp + (255 - b)) * s
            init = masked != 0
        nxt = P.s24(nxt)
        r = pr.batch([('flipThenNext(int24[],int24,int24,bool)', [flips_t, s, q, lte], ['int24', 'bool', 'uint256', 'uint256'])])[0]
        exp = ['ok', [nxt, init, words.get(0, 0), words.get(-1, 0)]]
        if r[0] != 'ok' or r[1] != exp[1]:
            bad += 1
            if bad < 3: print('TB mismatch', s, flips_t, q, lte, r, exp)
    # misalignment revert
    r = pr.batch([('flipThenNext(int24[],int24,int24,bool)', [[7], 10, 0, True], ['int24', 'bool', 'uint256', 'uint256'])])[0]
    if r[0] != 'revert' or not r[1].startswith('0xd4d8f3e6'): bad += 1; print('misalign', r)
    report['TickBitmap'] = {'cases': ncase, 'mismatches': bad}
    print('TickBitmap', report['TickBitmap'])
    return bad


def misc_checks(report):
    bad = 0
    r = pr.batch([('transientSlots()', [], ['bytes32'] * 4)])[0]
    exp = [0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23, 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b,
           0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95, 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9]
    if r[0] != 'ok' or [int.from_bytes(x, 'big') for x in r[1]] != exp: bad += 1
    # slot constants vs keccak("Unlocked")-1 etc.
    for name, v in zip(['Unlocked', 'NonzeroDeltaCount', 'ReservesOf', 'Currency'], exp):
        if int.from_bytes(P.keccak256(name.encode()), 'big') - 1 != v: bad += 1
    # parse*
    blob = bytes(range(1, 33)) + (5).to_bytes(32, 'big') + (3000).to_bytes(32, 'big') + b'\x00' * 32
    r = pr.batch([('parseSelector(bytes)', [blob], ['bytes32']), ('parseFee(bytes)', [blob], ['uint24']), ('parseReturnDelta(bytes)', [blob], ['int256'])])
    if r[0][1][0][:4] != blob[:4]: bad += 1
    if r[1][1][0] != 3000 or r[2][1][0] != 5: bad += 1
    report['misc'] = {'mismatches': bad, 'parse_results': [str(x) for x in r]}
    print('misc', report['misc'])
    return bad


if __name__ == '__main__':
    main()
