"""Directed operand generator for the verifier of op-stack-eth (cycle 41).
Writes lines: <op> <a> <b> <c> <tag>   (hex words, c unused for 2-operand ops).
Add-back operands are built from the exact condition qhat > q_true, where
qhat = min(floor(W / B^(n-2)) // Dtop2, B-1) is the 3-by-2 estimate on the normalized
window W. Each add-back case is checked here with Python integers before it is written."""
import random, sys
B = 1 << 64; M = 1 << 256; MASK = M - 1
rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 4141)
out = open(sys.argv[1], "w")
cnt = {}
def emit(op, a, b, c, tag):
    out.write(f"{op} {a & MASK:x} {b & MASK:x} {c & MASK:x} {tag}\n"); cnt[tag] = cnt.get(tag, 0) + 1

def limbs(x, n): return [(x >> (64 * i)) & (B - 1) for i in range(n)]

def addback_steps(U, D):
    """Simulate limbwise long division in normalized space; return list of step indices j
    (counted from the bottom) where the 3x2 estimate overshoots, and the overflow steps."""
    n = (D.bit_length() + 63) // 64
    s = 64 * n - D.bit_length()
    Dn, Un = D << s, U << s
    if n < 2: return [], []
    m = (Un.bit_length() + 63) // 64
    top2 = Dn >> (64 * (n - 2))
    rem = 0; ab = []; of = []
    for j in range(max(m - n, 0), -1, -1):
        W = (rem << (64 * n)) | ((Un >> (64 * j)) & ((1 << (64 * n)) - 1)) if False else None
        # window: current remainder shifted by one limb plus next limb
        W = rem * B + ((Un >> (64 * j)) & (B - 1)) if j < m - n + 1 and False else None
        break
    # direct, simpler: step j window = floor(Un / B^j) mod (Dn*B) bounded form
    ab, of = [], []
    for j in range(max(m - n, 0), -1, -1):
        W = (Un >> (64 * j)) % (Dn * B)  # remainder chain: floor(U/B^j) - B*D*floor(...) ; equals rem_prev*B + limb
        W = (Un >> (64 * j)) - Dn * B * ((Un >> (64 * j)) // (Dn * B)) if False else W
        # true remainder before this step is floor(Un/B^(j+1)) mod Dn
        rem_prev = (Un >> (64 * (j + 1))) % Dn
        W = rem_prev * B + ((Un >> (64 * j)) & (B - 1))
        qt = W // Dn
        n21 = W >> (64 * (n - 1))
        if n21 >> 0 == (top2 >> 0) and (W >> (64 * (n - 2))) >> 64 == top2:
            of.append(j); continue
        qhat = min((W >> (64 * (n - 2))) // top2, B - 1)
        if qhat > qt: ab.append(j)
    return ab, of

def words():
    pats = [0, 1, 2, B - 1, B, 1 << 63, (1 << 63) - 1, MASK, M >> 1, (M >> 1) - 1, 0xAAAA * (M // 0xFFFF) & MASK]
    for i in range(0, 256, 1): pats.append(1 << i); pats.append((1 << i) - 1)
    return pats

# 1. Add-back directed, divisor lengths 2..4 limbs (normalized and shifted), each step position.
for trial in range(4000):
    n = rnd.choice([2, 3, 4])
    s = rnd.choice([0, 0, 1, 7, 31, 32, 63]) if rnd.random() < .8 else rnd.randrange(64)
    top = (1 << 63) | rnd.getrandbits(63)
    if rnd.random() < .3: top = rnd.choice([1 << 63, B - 1, (1 << 63) + 1])
    low = rnd.getrandbits(64 * (n - 1))
    if rnd.random() < .4: low = rnd.choice([1, (1 << (64 * (n - 1))) - 1, 1 << (64 * (n - 1) - 1)])
    if low == 0: low = 1
    Dn = (top << (64 * (n - 1))) | low
    Dn &= ~((1 << s) - 1) if s else Dn
    if Dn >> (64 * n - 1) == 0 or Dn & ((1 << s) - 1): continue
    # numerator in normalized space, 256 bits wide before normalization: Un < 2^(256+s)
    jmax = 4 - n  # quotient limbs available
    j = rnd.randrange(0, jmax + 1)
    Q1 = rnd.choice([0, 1, rnd.getrandbits(64 * (jmax - j) + s)])
    R1 = Dn - 1 - rnd.choice([0, 0, 1, rnd.getrandbits(32)])
    lowpart = rnd.getrandbits(64 * j) if j else 0
    Un = ((Q1 * Dn + R1) << (64 * j)) | lowpart
    Un &= ~((1 << s) - 1)
    D, U = Dn >> s, Un >> s
    if U >= M or D == 0 or D >= M or U < D: continue
    ab, of = addback_steps(U, D)
    if not ab: continue
    emit("div", U, D, 0, f"addback_n{n}_s{'0' if s == 0 else 'x'}_j{min(ab)}")
    emit("mod", U, D, 0, f"addback_n{n}_s{'0' if s == 0 else 'x'}_j{min(ab)}")
# 2. Add-back for mulmod: 512-bit product numerator.
for trial in range(4000):
    n = rnd.choice([2, 3, 4]); s = rnd.choice([0, 1, 13, 63, rnd.randrange(64)])
    top = (1 << 63) | rnd.getrandbits(63); low = rnd.getrandbits(64 * (n - 1)) or 1
    Dn = (top << (64 * (n - 1))) | low; Dn &= ~((1 << s) - 1)
    if Dn >> (64 * n - 1) == 0: continue
    D = Dn >> s
    # pick a, b so a*b = Q*D + R with R near D-1: choose a random, b = ((target)//a)... search
    a = rnd.getrandbits(256) | 1
    R = D - 1 - rnd.getrandbits(8)
    k = rnd.getrandbits(256)
    # find b with a*b ≡ R (mod D) when gcd(a, D)=1
    from math import gcd
    if gcd(a, D) != 1: continue
    b = (R * pow(a, -1, D)) % D + D * rnd.getrandbits(rnd.choice([0, 8, 64, 200]))
    if b >= M: continue
    ab, of = addback_steps(a * b, D) if a * b >= D else ([], [])
    tag = f"mulmod_addback_n{n}" if ab else f"mulmod_nearR_n{n}"
    emit("mulmod", a, b, D, tag)
# 3. Overflow case n21 == d: numerator top limbs equal divisor top limbs.
for trial in range(2000):
    n = rnd.choice([2, 3, 4]); D = ((1 << 63) | rnd.getrandbits(63)) << (64 * (n - 1)) | rnd.getrandbits(64 * (n - 1))
    D >>= rnd.choice([0, 0, 5, 63])
    if D == 0: continue
    a = rnd.getrandbits(256); b = D * rnd.getrandbits(256) % M
    for x in (D * (B - 1) + rnd.getrandbits(64), (D << 64) - 1, D * B - D // 2):
        if x < M:
            emit("div", x, D, 0, "overflowish"); emit("mod", x, D, 0, "overflowish")
    emit("mulmod", a, D - 1, D, "overflowish_mm")
# 4. FullMath shapes.
for trial in range(3000):
    a, b = rnd.getrandbits(256), rnd.getrandbits(256)
    if rnd.random() < .5: a = MASK - rnd.getrandbits(rnd.choice([1, 8, 64, 128]))
    for mod in (MASK, 1 << 96, 1 << 128, 10**6, rnd.getrandbits(256) | 1, rnd.getrandbits(160) | 1):
        emit("mulmod", a, b, mod, "fullmath")
    emit("addmod", a, b, rnd.choice([MASK, 1 << 128, rnd.getrandbits(256) | 1, rnd.getrandbits(64) | 1]), "addmod")
    emit("addmod", MASK, MASK - rnd.getrandbits(8), rnd.choice([MASK, MASK - 1, 1 << 255, (1 << 255) + 1]), "addmod_carry")
# 5. Small divisors 1 and 2 limbs, all shapes.
W = words()
for trial in range(20000):
    a = rnd.choice(W) if rnd.random() < .5 else rnd.getrandbits(rnd.choice([64, 128, 192, 256]))
    b = rnd.choice(W) if rnd.random() < .5 else rnd.getrandbits(rnd.choice([1, 8, 63, 64, 65, 127, 128, 129, 191, 192, 255, 256]))
    c = rnd.choice(W) if rnd.random() < .5 else rnd.getrandbits(rnd.choice([1, 64, 128, 192, 256]))
    emit("div", a, b, 0, "mix"); emit("mod", a, b, 0, "mix")
    emit("mulmod", a, b, c, "mix"); emit("addmod", a, b, c, "mix")
    emit("lt", a, b, 0, "cmp"); emit("gt", a, b, 0, "cmp"); emit("lt", a, a, 0, "cmp"); emit("lt", a, (a + 1) & MASK, 0, "cmp")
    emit("slt", a, b, 0, "cmp"); emit("sgt", a, b, 0, "cmp")
# 6. Shifts: every amount 0..300 plus large amounts on pattern and random words.
amts = list(range(0, 301)) + [1 << 64, (1 << 64) + 1, MASK, 1 << 255, 1 << 8, 1 << 32]
vals = W[:11] + [rnd.getrandbits(256) for _ in range(12)] + [M - (1 << i) for i in range(0, 256, 17)]
for v in vals:
    for s in amts:
        emit("shl", s, v, 0, "shift"); emit("shr", s, v, 0, "shift"); emit("sar", s, v, 0, "shift")
for i in range(256):
    for s in (i - 1, i, i + 1, 64 - (i % 64), 255 - i):
        if 0 <= s:
            for v in (1 << i, MASK ^ (1 << i), (1 << i) | (1 << 255)):
                emit("shl", s, v, 0, "shift_bit"); emit("shr", s, v, 0, "shift_bit"); emit("sar", s, v, 0, "shift_bit")
out.close()
print(sum(cnt.values()), sorted(((k, v) for k, v in cnt.items()), key=lambda x: x[0]))
