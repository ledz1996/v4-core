"""Source-shaped divisions with a four limb divisor on which the two-by-one step of holiman/uint256 (div.go
udivrem2by1, a port of intx) takes its second correction (r >= d after the first). The step is modelled in Python
from the text of div.go; candidates are FullMath.sol:35 div(prod0, denominator) inside
SqrtPriceMath.sol:47 mulDivRoundingUp(L<<96, P, L<<96 + amount*P) with a product below 2^256, a denominator just
above 2^192 (so that the normalisation shift is large and the top word of the shifted dividend is large) and the
ceiling division of SqrtPriceMath.sol:52. usage: gen_2by1.py <seed> <tries> <out.txt>"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapes
M64 = (1 << 64) - 1
def recip(d): return (((d ^ M64) << 64) | M64) // d
def two_by_one(uh, ul, d, v):
    q = v * uh; ql = q & M64; qh = q >> 64
    s = ql + ul; ql = s & M64; qh = (qh + uh + (s >> 64) + 1) & M64
    r = (ul - qh * d) & M64; first = second = False
    if r > ql: qh = (qh - 1) & M64; r = (r + d) & M64; first = True
    if r >= d: qh = (qh + 1) & M64; r = (r - d) & M64; second = True
    return qh, r, first, second
def knuth_top(x, d):
    """first quotient digit step of udivrem for a 4 limb divisor and a dividend of at most 4 limbs"""
    shift = 64 - (d >> 192).bit_length(); dn = d << shift; un = x << shift
    u2, u1 = un >> 256, (un >> 192) & M64; dh = dn >> 192
    if u2 >= dh: return None
    return two_by_one(u2, u1, dh, recip(dh))
seed, tries, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rnd = random.Random(seed); lines = []; hits = 0
for _ in range(tries):
    # The second correction is frequent only when the top limb of the normalised divisor is just above 2^63 and the
    # top word of the dividend is at least a quarter of it (measured: 2.8 percent for d in [2^63, 2^63 + 2^40), none
    # for d near 2^64). For a four limb divisor and a dividend of at most four limbs that means a denominator just
    # above 2^192 and a product of 2^254 or more: L just below 2^96, P in [2^62, 2^64), amount*P a little above 2^96.
    L = (1 << 96) - 1 - rnd.getrandbits(rnd.choice((0, 1, 8, 32, 64))); P = rnd.getrandbits(rnd.choice((63, 64, 64))) | (1 << 62)
    n1 = L << 96
    if n1 * P >> 256: continue
    top = 1; base = max(n1 + P, top << 192)
    # amount*P must exceed 2^192 - n1 by 2^129 to 2^168, so that limb 2 of the denominator is small but not zero
    k = max(1, -(-(base - n1) // P) + rnd.getrandbits(rnd.choice((66, 70, 80, 90, 100, 104))))
    d = n1 + k * P
    if d >> 256 or d >> 192 == 0 or k >> 127: continue
    for x, dd, mk in ((n1 * P, d, 'A1'),):
        r = knuth_top(x, dd)
        if r and r[3]:
            hits += 1
            for op, a, b, c, src in shapes.A1(L, P, k): lines.append(f'{op} {a:x} {b:x} {c:x} # {src} two-by-one second correction, four limb divisor L={L:#x} P={P:#x} amount={k:#x}')
    # SqrtPriceMath.sol:52: numerator1 / ((numerator1 / P) + amount) with a four limb divisor
    amt = max(1, (top << 192) - n1 // P + rnd.getrandbits(rnd.choice((130, 140, 150, 160, 168))))
    y = n1 // P + amt
    if y >> 192 and not y >> 256 and y <= n1:
        r = knuth_top(n1, y)
        if r and r[3]:
            hits += 1
            for op, a, b, c, src in shapes.A0(L, P, amt): lines.append(f'{op} {a:x} {b:x} {c:x} # {src} two-by-one second correction, four limb divisor L={L:#x} P={P:#x} amount={amt:#x}')
open(out, 'w').write('\n'.join(lines) + ('\n' if lines else '')); print(hits, 'hits in', tries, 'tries;', len(lines), 'tuples; seed', seed)
