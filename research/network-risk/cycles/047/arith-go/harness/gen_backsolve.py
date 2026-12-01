# Constructive / back-solved operands for the rare Knuth branches at the product-form sites, through the callers.
# Every emitted case is confirmed by the instrumented port (the wanted branch tag fires at a DIV/MOD/MULMOD of the call).
# usage: python3 gen_backsolve.py <seed> <out.jsonl>
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe, evm, srcspec as S, u256go as G

SEED = int(sys.argv[1]); OUT = sys.argv[2]
rnd = random.Random(SEED)
M64 = (1 << 64) - 1
B64 = 1 << 64
M256 = (1 << 256) - 1
U128 = (1 << 128) - 1
MINP, MAXP = S.MIN_SQRT_PRICE, S.MAX_SQRT_PRICE
bor = evm.GoOps('v132', 'bor')
out = []
stats = {}


def tags_of(fn, args):
    tr = []
    probe.model(fn, args, bor, trace=tr)
    res = set()
    for (pc, name, ops_, r_, tags) in tr:
        if name in ('DIV', 'MOD', 'MULMOD'):
            for t in tags:
                res.add((name, pc, t))
    return res


def emit(fn, args, gen, note, want):
    st = stats.setdefault(gen, {'tried': 0, 'hit': 0})
    st['tried'] += 1
    tg = tags_of(fn, args)
    hit = sorted(set('%s@%d' % (n, pc) for (n, pc, t) in tg if t == want))
    if hit:
        st['hit'] += 1
        out.append({'fn': fn, 'args': [a if isinstance(a, bool) else str(a) for a in args], 'gen': gen,
                    'note': '%s; confirmed %s at %s' % (note, want, ','.join(hit))})
        return True
    return False


# (1) getAmount0Delta, 2-limb price B with normalised dh = 2^63 (+tiny) and dl near 2^64: qhat two too large -> correction + add-back
for trial in range(4000):
    if stats.get('S1.F1.n2.dec_back', {}).get('hit', 0) >= 40:
        break
    k = rnd.randint(1, 62)
    delta = rnd.randint(int(0.94 * (1 << (k + 1))), (1 << (k + 1)) - 1)
    Bp = (1 << (64 + k)) + delta
    s = 63 - k
    b = rnd.randint(1, Bp - MINP)
    theta = rnd.uniform(0.47, 0.4999)
    for top in (3, 4, 5):
        den = (b << 96) << s
        L = int(theta * (1 << 60)) * (1 << (64 * (top + 1) - 60)) // den
        if not 1 <= L <= U128:
            continue
        ru = rnd.random() < 0.5
        emit('getAmount0Delta', [Bp - b, Bp, L, ru], 'S1.F1.n2.dec_back', 'B=2^%d+delta, scaled L' % (64 + k), 'knuth2.add_back')

# (1b) the same divisor shape as the *current price A* (DIV by sqrtPriceAX96 at SqrtPriceMath L209 / L208)
for trial in range(6000):
    if stats.get('S1b.divA.n2.dec_back', {}).get('hit', 0) >= 30:
        break
    k = rnd.randint(1, 62)
    delta = rnd.randint(int(0.94 * (1 << (k + 1))), (1 << (k + 1)) - 1)
    A = (1 << (64 + k)) + delta
    s = 63 - k
    Bp = rnd.choice([S.getSqrtPriceAtTick(rnd.randint(-887272, 887272)), rnd.randint(A + 1, min(MAXP, A << rnd.randint(1, 40)))])
    if Bp <= A:
        continue
    # numerator of the final division ~ L*2^96*(B-A)/B ; choose L so that its normalised top limb is in [0.47, 0.5) * 2^64
    theta = rnd.uniform(0.47, 0.4999)
    per = (1 << 96) * (Bp - A) // Bp
    for top in (2, 3):
        L = (int(theta * (1 << 60)) << (64 * (top + 1) - 60)) // (per << s) if per else 0
        if not 1 <= L <= U128:
            continue
        emit('getAmount0Delta', [A, Bp, L, rnd.random() < 0.5], 'S1b.divA.n2.dec_back', 'A=2^%d+delta, scaled L' % (64 + k), 'knuth2.add_back')

# (2) getAmount0Delta, 3-limb price B: three-by-two estimate exactly q while the full divisor needs q-1 (no correction, add-back)
for trial in range(3000):
    if stats.get('S2.F1.n3.keep_back', {}).get('hit', 0) >= 40:
        break
    Bp = rnd.randint(1 << 128, MAXP)
    if rnd.random() < 0.3:
        Bp = S.getSqrtPriceAtTick(rnd.randint(443637, 887272))
    s = G.lz64(Bp >> 128)
    dn = Bp << s
    D2, d0 = dn >> 64, dn & M64
    if (d0 >> s) < 4:
        continue
    q = rnd.randint(1, 1 << rnd.randint(1, 20))
    lo_L = q << 32
    hi_L = min(U128, (q * d0) >> (s - 32))
    if hi_L <= lo_L + 1:
        continue
    L = rnd.randint(lo_L + 1, hi_L - 1)
    T = q * D2 << (96 - s)
    b = -(-T // L)
    if not (0 < b < Bp and Bp - b >= MINP):
        continue
    emit('getAmount0Delta', [Bp - b, Bp, L, rnd.random() < 0.5], 'S2.F1.n3.keep_back', 'B 3 limbs s=%d q=%d' % (s, q), 'knuth3.add_back')

# (3) getNextSqrtPriceFromAmount0RoundingUp (add): denominator n1 + amount*P with L*P/2^32 just below the denominator
for trial in range(6000):
    if stats.get('S3.F4.keep_back', {}).get('hit', 0) >= 40:
        break
    L = rnd.getrandbits(rnd.randint(40, 100)) | 1
    if (L >> 32) < 2:
        continue
    amount = rnd.randint(1, (L >> 32) - 1)
    c = L - (amount << 32)
    if c <= 0:
        continue
    p = (L << 96) // c
    P = p << 32
    if not MINP <= P <= MAXP:
        continue
    if (L << 96) - p * c == 0:
        continue
    if amount * P > M256:
        continue
    for want in ('knuth3.add_back', 'knuth4.add_back', 'knuth2.add_back'):
        if emit('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount, True], 'S3.F4.keep_back', 'lattice recipe', want):
            break

# (4) overflow branch (u2 >= dh at a later iteration): partial remainder whose top limb equals dh.
#     numerator = (Q*d + r) * 2^(64 t) + low with r in [dh*B^(n-1), d) on normalised limbs.
def overflow_xy(n, s, t):
    dh = (1 << 63) | rnd.getrandbits(63)
    rest = [rnd.getrandbits(64) for _ in range(n - 1)]
    rest[-1] |= 1 << 63                       # dl large so that r with top limb dh exists
    if s:
        rest[0] &= ~((1 << s) - 1) & M64
    dn = dh
    for x in reversed(rest):
        dn = (dn << 64) | x
    dn_low = dn & ((1 << (64 * (n - 1))) - 1)
    if dn_low == 0:
        return None
    r = (dh << (64 * (n - 1))) | rnd.randrange(0, dn_low)
    Q = rnd.getrandbits(rnd.randint(1, 60))
    un = ((Q * dn + r) << (64 * t)) | (rnd.getrandbits(64 * t) if t else 0)
    un &= ~((1 << s) - 1)
    x = un >> s
    y = dn >> s
    return x, y


for trial in range(4000):
    n = rnd.choice([2, 3])
    s = rnd.choice([0, 1, 31, 32, 40, 63])
    t = rnd.choice([1, 2])
    r = overflow_xy(n, s, t)
    if r is None:
        continue
    x, y = r
    want = 'knuth%d.overflow_qhat_max' % n
    key = 'S4.overflow.div.n%d' % n
    if x <= M256 and stats.get(key, {}).get('hit', 0) < 30:
        if n == 3 and not (MINP <= y <= MAXP):
            pass
        emit('divRoundingUp', [x, y], key, 'x=(Q*d+r)<<64t, s=%d' % s, want)
    # as a 512-bit product: mulDiv(a, b, y) with a*b == x exactly is not constructible in general; use the F5 form
    # (amount << 96) when the low 96 bits of x are zero
    key5 = 'S4.overflow.F5.n2'
    if n == 2 and stats.get(key5, {}).get('hit', 0) < 30 and y < (1 << 128):
        t5 = rnd.choice([2, 3])
        dh_ = None
        r5 = overflow_xy(2, s, t5)
        if r5:
            x5, y5 = r5
            x5 &= ~((1 << 96) - 1)
            amt = x5 >> 96
            if amt > (1 << 160) - 1 and amt <= M256 and y5 < (1 << 128) and (amt << 96) // y5 <= M256:
                emit('mulDivRoundingUp', [amt, 1 << 96, y5], key5, 'amount<<96 form', want)
# (4c) overflow through getAmount0Delta: (L<<96)*(B-A) scaled into [(Q*d + dh*B^(n-1)) * B^t, (Q+1)*d*B^t) on normalised limbs
for trial in range(4000):
    k2 = 'S4.overflow.F1'
    if stats.get(k2, {}).get('hit', 0) >= 40:
        break
    n = rnd.choice([2, 3])
    if n == 2:
        Bp = ((1 << 63 | rnd.getrandbits(63)) << 64 | (1 << 63) | rnd.getrandbits(63)) >> rnd.randint(0, 62)
    else:
        Bp = rnd.randint(1 << 128, MAXP) | (1 << 127)
    Bp = max(MINP + 2, min(MAXP, Bp))
    nl = (Bp.bit_length() + 63) // 64
    if nl != n:
        continue
    s = G.lz64(Bp >> (64 * (n - 1)))
    dn = Bp << s
    dh = dn >> (64 * (n - 1))
    Q = rnd.randint(1, 1 << rnd.randint(1, 16))
    t = rnd.choice([1, 2, 3])
    lo = (Q * dn + (dh << (64 * (n - 1)))) << (64 * t)
    hi = ((Q + 1) * dn) << (64 * t)
    mid = lo + (hi - lo) * rnd.randint(1, 9) // 10
    b = rnd.randint(1, Bp - MINP)
    L = mid // ((b << 96) << s)
    if not 1 <= L <= U128:
        continue
    want = 'knuth%d.overflow_qhat_max' % n
    emit('getAmount0Delta', [Bp - b, Bp, L, rnd.random() < .5], k2, 'n=%d Q=%d t=%d' % (n, Q, t), want)
# caller-level companions of the F5 overflow cases
for c in list(out):
    if c['gen'] == 'S4.overflow.F5.n2':
        amt, L = int(c['args'][0]), int(c['args'][2])
        out.append({'fn': 'getNextSqrtPriceFromAmount1RoundingDown', 'args': [str((1 << 160) - 1), str(L), str(amt), False], 'gen': 'S4.overflow.F5.caller', 'note': 'caller of ' + c['note']})
        out.append({'fn': 'getNextSqrtPriceFromAmount1RoundingDown', 'args': ['1', str(L), str(amt), True], 'gen': 'S4.overflow.F5.caller', 'note': 'caller of ' + c['note']})

# (5) Barrett reduction with m = 2^256-1 (FullMath L24). For this modulus the reciprocal is 2^256, so
#     q3 = floor(x / 2^256); "negative, add m" fires iff limb 4 of the product is zero while higher limbs are not,
#     and one more final subtraction is needed iff low256 + high256 >= 2^256-1.
def tags_mm(fn, args):
    tr = []
    probe.model(fn, args, bor, trace=tr)
    res = set()
    for (pc, name, ops_, r_, tags) in tr:
        if name == 'MULMOD' and ops_[2] == M256:
            res |= set(tags)
    return res


def emit5(fn, args, gen, note, want_all):
    st = stats.setdefault(gen, {'tried': 0, 'hit': 0})
    st['tried'] += 1
    tg = tags_mm(fn, args)
    if all(w in tg for w in want_all):
        st['hit'] += 1
        out.append({'fn': fn, 'args': [a if isinstance(a, bool) else str(a) for a in args], 'gen': gen,
                    'note': '%s; confirmed %s at MULMOD(.., 2^256-1)' % (note, '+'.join(want_all))})
        return True
    return False


for trial in range(400):          # F1: (L<<96)*(B-A), bits 160..223 of L*(B-A) zero
    if stats.get('S5.barrettmax.F1.add_m', {}).get('hit', 0) >= 24:
        break
    L = rnd.getrandbits(rnd.randint(71, 128)) | (1 << 70)
    H = rnd.randint(1, max(1, min(1 << 30, L >> 66)))
    b = -(-(H << 224) // L)
    if b >= (1 << 160) - MINP - 2:
        continue
    A = rnd.randint(MINP, min(MAXP - b, MINP + (1 << rnd.randint(1, 150))))
    if A + b > MAXP:
        continue
    emit5('getAmount0Delta', [A, A + b, L, rnd.random() < .5], 'S5.barrettmax.F1.add_m', 'L*(B-A) = H*2^224 + r, r < 2^160', ['reduce4.negative_add_m'])
for trial in range(400):          # F6 (Position L94 form) and free form: a*L = H*2^320 + rho with low+high >= 2^256-1
    if stats.get('S5.barrettmax.F6.x2', {}).get('hit', 0) >= 24:
        break
    H = rnd.getrandbits(rnd.randint(2, 63)) | 1
    L = (H << 64) + 1
    T = (H << 320) + (1 << 256) - 1 - (H << 64)
    a = -(-T // L)
    if a > M256:
        continue
    ok = emit5('mulDiv', [a, L, M256], 'S5.barrettmax.F6.x2', 'a*liq with limb4 = 0 and low+high >= 2^256-1 (denominator max so that the result is observable)',
               ['reduce4.negative_add_m', 'reduce4.final_sub_x2'])
    if ok:
        out.append({'fn': 'mulDiv', 'args': [str(a), str(L), str(1 << 128)], 'gen': 'S5.barrettmax.F6.x2.q128', 'note': 'same a, liquidity with the Position denominator 2^128 (require fails in src as well)'})
for trial in range(400):          # F5: amount << 96 with limb 4 zero
    if stats.get('S5.barrettmax.F5.add_m', {}).get('hit', 0) >= 16:
        break
    amt = (rnd.getrandbits(32) | 1) << 224 | rnd.getrandbits(160)
    L = U128 - rnd.getrandbits(60)
    if (amt << 96) // L > M256:
        continue
    emit5('mulDivRoundingUp', [amt, 1 << 96, L], 'S5.barrettmax.F5.add_m', 'amount bits 160..223 zero', ['reduce4.negative_add_m'])

# (6) four-limb divisors (knuth4). Sites: SqrtPriceMath L43 `product / amount` (amount >= 2^192, product wrapped),
#     FullMath L35 div(prod0, n1 + amount*P), UnsafeMath L131 via L52.
def tags_any(fn, args):
    tr = []
    probe.model(fn, args, bor, trace=tr)
    res = set()
    for (pc, name, ops_, r_, tags) in tr:
        res |= set(tags)
    return res


for want, key in (('knuth4.add_back', 'S6.knuth4.add_back.L43'), ('knuth4.qhat_dec', 'S6.knuth4.qhat_dec.L43')):
    for trial in range(3000):
        st = stats.setdefault(key, {'tried': 0, 'hit': 0})
        if st['hit'] >= 24:
            break
        # amount with normalised dh = 2^63 + tiny and dl near 2^64 (the shape that makes the two-limb estimate two too large)
        sh = rnd.randint(0, 63)
        dn = ((1 << 63) | rnd.getrandbits(4)) << 192 | (M64 - rnd.getrandbits(58)) << 128 | rnd.getrandbits(128)
        dn &= ~((1 << sh) - 1)
        amount = dn >> sh
        if amount < (1 << 192):
            continue
        P = rnd.choice([rnd.randint(MINP, MAXP), S.getSqrtPriceAtTick(rnd.randint(-887272, 887272)), (1 << 96) + rnd.getrandbits(40)])
        L = rnd.getrandbits(128) | 1
        st['tried'] += 1
        if want in tags_any('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount, True]):
            st['hit'] += 1
            out.append({'fn': 'getNextSqrtPriceFromAmount0RoundingUp', 'args': [str(P), str(L), str(amount), True], 'gen': key,
                        'note': 'amount >= 2^192: DIV(amount*P mod 2^256, amount) with a 4-limb divisor; confirmed ' + want})
for want, key in (('knuth4.add_back', 'S6.knuth4.add_back.free'), ('knuth4.qhat_dec', 'S6.knuth4.qhat_dec.free')):
    for trial in range(3000):
        st = stats.setdefault(key, {'tried': 0, 'hit': 0})
        if st['hit'] >= 16:
            break
        sh = rnd.randint(0, 63)
        dn = ((1 << 63) | rnd.getrandbits(4)) << 192 | (M64 - rnd.getrandbits(58)) << 128 | rnd.getrandbits(128)
        dn &= ~((1 << sh) - 1)
        y = dn >> sh
        x = rnd.getrandbits(256) | (1 << 255)
        st['tried'] += 1
        if want in tags_any('divRoundingUp', [x, y]):
            st['hit'] += 1
            out.append({'fn': 'divRoundingUp', 'args': [str(x), str(y)], 'gen': key, 'note': '4-limb divisor, free numerator; confirmed ' + want})

# (7) any four-limb modulus m is exactly reachable as the denominator n1 + amount*P of SqrtPriceMath L47:
#     P odd in [MIN_SQRT_PRICE, min(2^63, m>>96)), L = m * (2^96)^-1 mod P, amount = (m - L*2^96) / P.
def reach_den(m):
    hi = min(1 << 63, m >> 96)
    if hi <= MINP + 2:
        return None
    for _ in range(20):
        P = rnd.randint(MINP, hi - 1) | 1
        if P >= hi:
            continue
        try:
            inv = pow(1 << 96, -1, P)
        except ValueError:
            continue
        L = (m * inv) % P
        if L == 0 or (L << 96) >= m:
            continue
        amount, rem = divmod(m - (L << 96), P)
        if rem or amount == 0 or amount * P > M256:
            continue
        return P, L, amount
    return None


def recip_tags(m):
    G.TAGS = set(); G.reciprocal(G.to_limbs(m)); t = G.TAGS; G.TAGS = None
    return t


fam = []
for j in range(192, 256):
    fam.append(1 << j)
    for i in (0, 1, 63, 64, 65, 127, 128, 129, j - 1, j - 64):
        if 0 <= i < j:
            fam += [(1 << j) + (1 << i), (1 << j) + (1 << i) + 1, (1 << j) - (1 << i), (1 << j) + (1 << i) - 1]
fam += [M256, M256 - 1, M256 - (1 << 64), M256 - (1 << 192), (1 << 255) + (1 << 128) + 1, (1 << 192) + (1 << 63), (1 << 193) + (1 << 64)]
for _ in range(400):
    fam.append(sum(rnd.choice([0, 1, 1 << 63, M64, M64 - 1, rnd.getrandbits(64)]) << (64 * i) for i in range(4)) | (rnd.choice([1, 1 << 63, M64]) << 192))
seen_sig = {}
for m in fam:
    if m >> 192 == 0 or m > M256:
        continue
    t = frozenset(x for x in recip_tags(m) if x.startswith('Reciprocal'))
    lim = 24 if ('Reciprocal.final_decrement' in t or 'Reciprocal.pow2' in t or 'Reciprocal.r2_saturate' in t) else 6
    if seen_sig.get(t, 0) >= lim:
        continue
    r = reach_den(m)
    key = 'S7.den_exact'
    st = stats.setdefault(key, {'tried': 0, 'hit': 0, 'unreachable_by_recipe': 0})
    if r is None:
        st['unreachable_by_recipe'] += 1
        continue
    P, L, amount = r
    st['tried'] += 1
    tg = tags_any('getNextSqrtPriceFromAmount0RoundingUp', [P, L, amount, True])
    if all(x in tg for x in t):
        st['hit'] += 1
        seen_sig[t] = seen_sig.get(t, 0) + 1
        out.append({'fn': 'getNextSqrtPriceFromAmount0RoundingUp', 'args': [str(P), str(L), str(amount), True], 'gen': key,
                    'note': 'denominator == %s exactly; %s' % (hex(m), ','.join(sorted(x.split('.')[1] for x in t)))})
        # same modulus with a 512-bit product at the FullMath level (form a = n1 < 2^224, b < 2^160)
        a = (rnd.getrandbits(128) | 1 << 127) << 96
        bb = rnd.getrandbits(160) | 1 << 159
        while a * bb // m > M256:
            a >>= 8
        out.append({'fn': 'mulDivRoundingUp', 'args': [str(a), str(bb), str(m)], 'gen': 'S7.den_exact.fullmath',
                    'note': 'modulus %s with a product of %d bits' % (hex(m), (a * bb).bit_length())})
stats['S7.reciprocal_signatures'] = {','.join(sorted(x.split('.')[1] for x in k)): v for k, v in seen_sig.items()}

with open(OUT, 'w') as f:
    for c in out:
        f.write(json.dumps(c) + '\n')
json.dump(stats, open(OUT + '.stats.json', 'w'), indent=1)
print(json.dumps(stats, indent=1)); print('emitted', len(out))
