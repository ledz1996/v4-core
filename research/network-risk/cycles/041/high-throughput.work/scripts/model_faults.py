"""Measures the self-check of scripts/model.py. A copy of mul_div with five fault switches is compared with exact
integer division on (i) random operands and (ii) operands directed at the two borrows (FullMath.sol:25 and :52), at
even and odd denominators and at a denominator that is a power of two. Reports which faults each set catches.
Faults: b25 drop the borrow lt(mm, prod0) at :25; b52 drop gt(remainder, prod0) at :52; t73 omit the +1 at :73;
n5 run five Newton steps at :86-91; up drop the rounding test at :112."""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
M = (1 << 256) - 1; W = 1 << 256
def md(a, b, d, fault=None):
    prod0 = (a * b) & M; mm = (a * b) % M
    prod1 = (mm - prod0 - (0 if fault == 'b25' else (1 if mm < prod0 else 0))) & M
    if not d > prod1: return None
    if prod1 == 0: return prod0 // d
    rem = (a * b) % d
    prod1 = (prod1 - (0 if fault == 'b52' else (1 if rem > prod0 else 0))) & M
    prod0 = (prod0 - rem) & M
    twos = ((0 - d) & M) & d; d //= twos; prod0 //= twos
    twos = ((((0 - twos) & M) // twos) + (0 if fault == 't73' else 1)) & M
    prod0 |= (prod1 * twos) & M
    inv = ((3 * d) ^ 2) & M
    for _ in range(5 if fault == 'n5' else 6): inv = (inv * ((2 - d * inv) & M)) & M
    return (prod0 * inv) & M
def mdu(a, b, d, fault=None):
    r = md(a, b, d, fault)
    if r is None: return None
    if fault != 'up' and (a * b) % d != 0:
        r = (r + 1) & M
        if r == 0: return None
    return r
def exact(a, b, d): q = a * b // d; return q if q < W else None
def exact_up(a, b, d): q = -(-a * b // d); return q if q < W else None
rnd = random.Random(4143)
def rand_ops(n):
    for _ in range(n):
        yield rnd.getrandbits(rnd.choice([96, 128, 160, 224, 256])), rnd.getrandbits(rnd.choice([96, 128, 160, 224, 256])), max(1, rnd.getrandbits(rnd.choice([96, 160, 256])))
def directed():
    out = []
    for _ in range(4000):
        # choose product P = p1*2^256 + p0 directly, then factor it as a*b by taking a random a that divides a nearby P
        k = rnd.choice([0, 1, 2, 7, 64, 96, 128])
        dodd = rnd.getrandbits(rnd.choice([32, 96, 159])) | 1
        d = (dodd << k) & M or 1
        a = rnd.getrandbits(200) | (1 << 199); b = rnd.getrandbits(rnd.choice([100, 120, 150]))
        # borrow at :25 needs prod1 + prod0 >= 2^256 - 1: take a odd and b = -s / a mod 2^256, so that prod0 = 2^256 - s for a small s
        a1 = rnd.getrandbits(rnd.choice([128, 160, 200])) | 1; s_ = rnd.getrandbits(20) + 1
        b1 = (-s_ * pow(a1, -1, W)) % W; P = a1 * b1; p1, p0 = P >> 256, P & M
        if p1 >= s_ and p1 + p0 >= M:
            d1 = min(M, ((p1 + 1 + rnd.getrandbits(rnd.choice([8, 64, 128]))) >> k << k) + (1 << k))
            if d1 > p1: out.append(('b25', a1, b1, d1))
        # borrow at :52 needs remainder > prod0: a small prod0. a = 2^200 * odd, b = 2^56 * x gives prod0 = 0 when the product is a multiple of 2^256
        a2 = (rnd.getrandbits(40) | 1) << 200; b2 = (rnd.getrandbits(90) | 1) << 56
        P = a2 * b2
        if (P >> 256) >= 1 and (P >> 256) < d and P % d > (P & M): out.append(('b52', a2, b2, d))
        # denominators that are a power of two (inverse is 1) and the smallest wide product
        out.append(('pow2', 1 << 200, (1 << 60) + rnd.getrandbits(20), 1 << rnd.choice([64, 96, 128, 200])))
        out.append(('edge', 1 << 128, 1 << 128, rnd.getrandbits(rnd.choice([8, 64, 128, 200])) + 2))
    return out
dirs = directed()
kinds = {}
for t, a, b, d in dirs: kinds[t] = kinds.get(t, 0) + 1
rands = list(rand_ops(200000))
# the unswitched copy equals model.py everywhere
for a, b, d in rands[:50000] + [(a, b, d) for _, a, b, d in dirs]:
    r = model.mul_div(a, b, d); assert (r[1] if r[0] == 'ok' else None) == md(a, b, d)
    r = model.mul_div_up(a, b, d); assert (r[1] if r[0] == 'ok' else None) == mdu(a, b, d)
res = {'directedOperands': kinds, 'randomOperands': len(rands), 'faults': {}}
for fault in (None, 'b25', 'b52', 't73', 'n5', 'up'):
    cr = sum(1 for a, b, d in rands if md(a, b, d, fault) != exact(a, b, d) or mdu(a, b, d, fault) != exact_up(a, b, d))
    cd = sum(1 for _, a, b, d in dirs if md(a, b, d, fault) != exact(a, b, d) or mdu(a, b, d, fault) != exact_up(a, b, d))
    res['faults'][str(fault)] = {'caughtByRandom': cr, 'caughtByDirected': cd}
json.dump(res, open(sys.argv[1], 'w'), indent=1); print(json.dumps(res))
