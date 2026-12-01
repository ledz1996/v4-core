"""Source-shaped vectors with a chosen four limb denominator. For a target m >= 2^224 the pool state of
SqrtPriceMath.sol:42-47 is solved for: pick an odd amount k < 2^127, set L = m * (2^96)^-1 mod k (so that k divides
m - L*2^96 and L < k < 2^128), and P = (m - L*2^96) / k. When MIN_SQRT_PRICE <= P < MAX_SQRT_PRICE and L >= 1, then
numerator1 = L<<96, product = k*P and denominator = numerator1 + product = m exactly, and the source runs
mulDivRoundingUp(L<<96, P, m): mulmod(L<<96, P, m) at FullMath.sol:112 (and :48 when the product needs 512 bits).
Targets m: structured limbs (powers of two plus or minus small values, runs of ones, zero low limbs), which is where
the borrow chains of holiman/uint256's Reciprocal stay zero. usage: gen_modulus_shape.py <seed> <count> <out.txt>"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapes
MIN_P, MAX_P = shapes.MIN_P, shapes.MAX_P
def solve(m, rnd, tries=40):
    for _ in range(tries):
        kb = rnd.randrange(max(2, m.bit_length() - 159), 127)
        k = rnd.getrandbits(kb) | (1 << (kb - 1)) | 1
        L = (m * pow(1 << 96, -1, k)) % k
        if L == 0: continue
        num = m - (L << 96)
        if num <= 0 or num % k: continue
        P = num // k
        if MIN_P <= P < MAX_P: return L, P, k
    return None
E = [0, 1, 2, (1 << 32) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, (1 << 63) + 1, (1 << 64) - 2, (1 << 64) - 1, 0xffffffff00000000, 0x8000000080000000, 0xc000000000000000]
def target(rnd):
    r = rnd.random()
    if r < 0.3:
        k = rnd.randrange(225, 257); j = rnd.randrange(0, k - 1)
        m = (1 << k) - (1 << j) if rnd.random() < 0.5 else ((1 << (k - 1)) + (1 << j))
        if rnd.random() < 0.5: m += rnd.choice((-1, 1)) * (1 << rnd.randrange(0, 200)) if m > (1 << 224) else 0
    elif r < 0.6:
        m = 0
        for q in range(4):
            x = rnd.random(); limb = rnd.choice(E) if x < 0.7 else (1 << rnd.randrange(64) if x < 0.85 else rnd.getrandbits(64))
            m |= limb << (64 * q)
    elif r < 0.8:
        m = ((1 << rnd.randrange(1, 257)) - 1) << rnd.randrange(0, 256)
    else:
        top = rnd.getrandbits(64) | (1 << 63); z = rnd.randrange(0, 3)
        m = (top >> rnd.randrange(0, 32)) << 192
        for q in range(z, 3): m |= rnd.choice(E) << (64 * q)
    m &= (1 << 256) - 1
    if m >> 224 == 0: m |= 1 << rnd.randrange(224, 256)
    return m
if __name__ == '__main__':
    seed, count, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    rnd = random.Random(seed); n = solved = 0
    with open(out, 'w') as f:
        for _ in range(count):
            m = target(rnd); s = solve(m, rnd)
            if s is None: continue
            L, P, k = s; solved += 1
            assert (L << 96) + k * P == m and k * P < (1 << 256) and L < (1 << 128) and k < (1 << 127)
            for op, a, b, c, src in shapes.A1(L, P, k):
                f.write(f'{op} {a:x} {b:x} {c:x} # {src} L={L:#x} P={P:#x} amount={k:#x}\n'); n += 1
    print(n, 'tuples;', solved, 'of', count, 'targets solved; seed', seed)
