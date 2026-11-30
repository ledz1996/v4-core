"""Vectors and expected words for R1. Reference: Python integers under the EVM definitions of the
yellow paper (appendix H.2), written here. Seed fixed. usage: r1_vec.py <seed> <vectors> <expected>"""
import sys, random
seed = int(sys.argv[1]); R = random.Random(seed)
W = 1 << 256; MX = W - 1; S = 1 << 255
def sg(x): return x - W if x >= S else x
def us(x): return x % W
def ref(op, a, b=0, c=0):
    if op == "ADD": return (a + b) % W
    if op == "SUB": return (a - b) % W
    if op == "MUL": return (a * b) % W
    if op == "DIV": return 0 if b == 0 else a // b
    if op == "MOD": return 0 if b == 0 else a % b
    if op == "SDIV":
        if b == 0: return 0
        x, y = sg(a), sg(b); q = abs(x) // abs(y); return us(-q if (x < 0) != (y < 0) else q)
    if op == "SMOD":
        if b == 0: return 0
        x, y = sg(a), sg(b); r = abs(x) % abs(y); return us(-r if x < 0 else r)
    if op == "ADDMOD": return 0 if c == 0 else (a + b) % c
    if op in ("MULMOD", "MULMODD"): return 0 if c == 0 else (a * b) % c
    if op == "EXP": return pow(a, b, W)
    if op == "SIGNEXTEND":
        if a >= 31: return b
        t = 8 * a + 7; low = b & ((1 << (t + 1)) - 1)
        return low | (MX ^ ((1 << (t + 1)) - 1)) if (b >> t) & 1 else low
    if op == "LT": return int(a < b)
    if op == "GT": return int(a > b)
    if op == "SLT": return int(sg(a) < sg(b))
    if op == "SGT": return int(sg(a) > sg(b))
    if op == "EQ": return int(a == b)
    if op == "ISZERO": return int(a == 0)
    if op == "AND": return a & b
    if op == "OR": return a | b
    if op == "XOR": return a ^ b
    if op == "NOT": return MX ^ a
    if op == "BYTE": return 0 if a >= 32 else (b >> (8 * (31 - a))) & 0xff
    if op == "SHL": return 0 if a >= 256 else (b << a) % W
    if op == "SHR": return 0 if a >= 256 else b >> a
    if op == "SAR":
        x = sg(b)
        return us(-1 if x < 0 else 0) if a >= 256 else us(x >> a)
    raise KeyError(op)
L64 = (1 << 64) - 1
def limbs(n, kind=None):
    """n-limb value (top limb nonzero) with a limb pattern drawn at random."""
    kind = kind or R.choice(["rand", "rand", "dense", "sparse", "edge"])
    v = 0
    for i in range(n):
        if kind == "rand": l = R.getrandbits(64)
        elif kind == "dense": l = L64 ^ (R.getrandbits(64) & R.getrandbits(64) & R.getrandbits(64) & R.getrandbits(64))
        elif kind == "sparse": l = R.getrandbits(64) & R.getrandbits(64) & R.getrandbits(64) & R.getrandbits(64)
        else: l = R.choice([0, 1, 2, L64, L64 - 1, 1 << 63, (1 << 63) - 1, (1 << 63) + 1, 1 << 32, (1 << 32) - 1, R.getrandbits(64)])
        v |= l << (64 * i)
    if n and (v >> (64 * (n - 1))) == 0: v |= R.choice([1, 1 << 63, L64]) << (64 * (n - 1))
    return v
def anyv(): return limbs(R.choice([0, 1, 1, 2, 2, 3, 3, 4, 4, 4]))
E0 = [0, 1, 2, 3, 5, 7, 255, 256, 2**31, 2**32 - 1, 2**32, 2**63 - 1, 2**63, 2**64 - 1, 2**64, 2**64 + 1, 2**96, 2**96 - 1, 2**127, 2**128 - 1, 2**128,
      2**128 + 1, 2**160 - 1, 2**160, 2**191, 2**192 - 1, 2**192, 2**192 + 1, 2**224, 2**255 - 1, 2**255, 2**255 + 1, MX, MX - 1, MX - 2, MX - 255,
      4295128739, 1461446703485210103287273052203988822378723970342, L64 << 192, (1 << 192) | 1, (1 << 255) | (1 << 63), (L64 << 192) | L64,
      ((1 << 63) << 192) | (L64 << 128), MX ^ (L64 << 64), MX >> 1 << 1, (1 << 248) - 1, 0x100000000000000000000000000000000 - 3, MX // 3, MX // 5]
out = []
def emit(mode, op, *ops): out.append((mode, op, ops))
TER = ["MULMOD", "ADDMOD"]; BIN = ["ADD", "SUB", "MUL", "DIV", "SDIV", "MOD", "SMOD", "EXP", "SIGNEXTEND", "BYTE", "LT", "GT", "SLT", "SGT", "EQ", "AND", "OR", "XOR", "SHL", "SHR", "SAR"]
# A: full products of the edge set, on the opcode handlers and on the library
for op in TER:
    for a in E0:
        for b in E0:
            for c in E0:
                emit("O", op, a, b, c)
                if R.random() < 0.25: emit("L", op, a, b, c)
for a in E0:
    for b in E0:
        emit("L", "MULMODD", a, b, MX); emit("L", "MULMODD", a, b, MX - 1)
for op in BIN:
    for a in E0:
        for b in E0:
            emit("O", op, a, b); emit("L", op, a, b)
for a in E0:
    emit("O", "ISZERO", a); emit("O", "NOT", a); emit("L", "ISZERO", a); emit("L", "NOT", a)
# B: random operands of every limb width
for _ in range(350000):
    op = R.choice(TER); emit("O", op, anyv(), anyv(), limbs(R.choice([1, 2, 3, 4, 4])))
for _ in range(80000):
    op = R.choice(TER + ["MULMODD"]); emit("L", op, anyv(), anyv(), limbs(R.choice([1, 2, 3, 4, 4])))
# C: the two shapes FullMath uses: modulus 2^256-1, and an arbitrary denominator
for _ in range(120000):
    a, b = anyv(), anyv(); emit("O", "MULMOD", a, b, MX)
    if R.random() < 0.5: emit("O", "MULMOD", a, b, limbs(R.choice([1, 2, 3, 4])))
# D: products that land on or next to a multiple of the modulus, and moduli at reduction edges
def isqrt(n):
    import math; return math.isqrt(n)
for _ in range(120000):
    n = R.choice([1, 2, 3, 4, 4, 4]); m = limbs(n)
    if R.random() < 0.3: m = R.choice([(1 << R.randrange(1, 256)) + R.choice([-1, 0, 1]), MX - R.randrange(0, 4), (1 << 255) + R.randrange(0, 3), (L64 << 192) + R.getrandbits(8)])
    if m <= 0: m = 1
    k = R.choice(["m-1", "m+1", "sq", "kmul", "big"])
    if k == "m-1": a, b = (m - 1) % W, R.choice([(m - 1) % W, (m + 1) % W, m, anyv()])
    elif k == "m+1": a, b = (m + 1) % W, R.choice([(m + 1) % W, (2 * m - 1) % W, anyv()])
    elif k == "sq":
        t = R.randrange(1, 1 << R.randrange(1, 250)) * m + R.choice([-1, 0, 1]); a = isqrt(max(t, 0)) % W; b = (a + R.choice([0, 1, 2])) % W
    elif k == "kmul":
        a = anyv() or 1; q = ((R.randrange(1, 1 << 200) * m) // a) % W; b = (q + R.choice([0, 1])) % W
    else: a, b = MX - R.getrandbits(R.choice([1, 8, 64])), MX - R.getrandbits(R.choice([1, 8, 64]))
    emit("O", "MULMOD", a, b, m)
    emit("O", "ADDMOD", a, R.choice([b, (m - a) % W, (m - a - 1) % W, (W - a) % W, (W - a + m - 1) % W]), m)
# E: division built from quotient, divisor and remainder, with divisor limbs at the Knuth edges
for _ in range(250000):
    n = R.choice([1, 2, 2, 3, 3, 4, 4]); d = limbs(n, R.choice(["rand", "edge", "dense", "sparse"]))
    qb = 256 - d.bit_length(); q = R.getrandbits(R.randrange(0, qb + 1)) if qb > 0 else R.choice([0, 1])
    if R.random() < 0.3: q = (1 << R.randrange(0, qb + 1)) - R.choice([0, 1]) if qb > 0 else 1
    r = R.choice([0, 1, d - 1, d - 2 if d > 1 else 0, R.randrange(0, d) if d else 0, d >> 1])
    x = q * d + r
    if x >= W: x = MX - R.getrandbits(64)
    op = R.choice(["DIV", "MOD", "SDIV", "SMOD"])
    if op in ("SDIV", "SMOD") and R.random() < 0.7:
        if R.random() < 0.5: x = (W - x) % W
        if R.random() < 0.5: d = (W - d) % W
    emit("O", op, x, d)
    if R.random() < 0.2: emit("L", op, x, d)
for _ in range(60000):
    op = R.choice(["DIV", "MOD", "SDIV", "SMOD"]); emit("O", op, anyv(), anyv())
for x in (S, S + 1, MX, 1, 0, S - 1):
    for d in (MX, MX - 1, S, 1, 0, 2, S + 1):
        for op in ("DIV", "MOD", "SDIV", "SMOD"): emit("O", op, x, d)
# F: SIGNEXTEND, BYTE, shifts
for _ in range(60000):
    k = R.choice([R.randrange(0, 34), R.randrange(0, 34), R.getrandbits(64), anyv(), 31, 30, 32])
    emit("O", "SIGNEXTEND", k, anyv()); emit("O", "BYTE", k, anyv())
for sh in list(range(0, 260)) + [511, 512, 1 << 32, 1 << 63, 1 << 64, (1 << 64) + 5, MX, S]:
    for v in [1, MX, S, S - 1, S + 1, 2**128, 2**64 - 1, (L64 << 192) | 1] + [anyv() for _ in range(20)]:
        for op in ("SHL", "SHR", "SAR"):
            emit("O", op, sh, v)
            if sh < 257: emit("L", op, sh, v)
# G: EXP
for _ in range(20000):
    b = R.choice([2, 3, 10, 256, anyv(), anyv() | 1, MX, MX - 1, S]); e = R.choice([R.randrange(0, 300), R.getrandbits(R.randrange(1, 257)), 0, 1, 2, 255, 256, 257])
    emit("O", "EXP", b, e)
# H: comparisons and bit operations on operands that share limbs
for _ in range(120000):
    a = anyv(); b = a ^ (R.choice([0, 1, 1 << 63, 1 << 64, 1 << 127, 1 << 128, 1 << 191, 1 << 192, 1 << 255, R.getrandbits(256)]))
    op = R.choice(["LT", "GT", "SLT", "SGT", "EQ", "ADD", "SUB", "MUL", "AND", "OR", "XOR"]); emit("O", op, a, b)
    if R.random() < 0.1: emit("L", op, a, b)
for _ in range(20000):
    emit("O", "ISZERO", R.choice([0, anyv(), 1 << (64 * R.randrange(0, 4))])); emit("O", "NOT", anyv())
for _ in range(120000):
    emit("O", "MUL", anyv(), anyv()); emit("O", "ADD", anyv(), anyv()); emit("O", "SUB", anyv(), anyv())
with open(sys.argv[2], "w") as fv, open(sys.argv[3], "w") as fe:
    for mode, op, ops in out:
        fv.write(mode + " " + op + " " + " ".join("%x" % o for o in ops) + "\n")
        if mode == "L" and ((op in ("SHL", "SHR") and ops[0] >= 256) or (op == "SAR" and ops[0] > 256)): fe.write("NA\n")
        else: fe.write("%x\n" % ref(op, *ops))
from collections import Counter
c = Counter((m, o) for m, o, _ in out)
print(len(out), "vectors;", dict(Counter(m for m, _, _ in out)))
print(sorted(Counter(o for _, o, _ in out).items()))
