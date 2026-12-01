"""Directed operands for the multi-limb division behind DIV, MOD, SDIV, SMOD, ADDMOD and MULMOD in ruint (algorithms/div), aimed at
each rare arm: the add-back arm of the Knuth loop (with and without normalisation shift), its overflow arm (top two limbs of the
running remainder equal the divisor's), the zero quotient digit, the second correction of the 2 by 1 and of the 3 by 2 reciprocal
division, and the shapes src/libraries uses (modulus 2^256-1, 2^96, 2^128, 10^6). Each line: OP a b [c]. The expected word is computed
with Python integers, which share no code with any client. Usage: gen_vectors.py <seed> <out.txt>"""
import sys, random
seed = int(sys.argv[1]); rnd = random.Random(seed); B = 1 << 64; W = 1 << 256; M = W - 1
out = []; tags = {}; linetag = []
def emit(tag, op, *a):
    assert all(0 <= x < W for x in a), (tag, op)
    out.append(op + " " + " ".join(format(x, "x") for x in a)); tags[tag] = tags.get(tag, 0) + 1; linetag.append(tag)
def limb(kind=None):
    k = kind or rnd.choice("rrrremzoh")
    return {"r": rnd.getrandbits(64), "e": rnd.choice([0, 1, 2, B - 1, B - 2, 1 << 63, (1 << 63) - 1, (1 << 63) + 1, (1 << 32) - 1, 1 << 32]), "m": B - 1, "z": 0, "o": 1, "h": 1 << 63}[k]
def divisor(n, shift):
    """n limbs, top limb with `shift` leading zeros."""
    top = (1 << (63 - shift)) | rnd.getrandbits(63 - shift) if shift < 63 else 1
    ls = [limb() for _ in range(n - 1)] + [top]
    return sum(l << (64 * i) for i, l in enumerate(ls))
def vhi(v):
    """v with everything below its top 128 bits cleared."""
    bl = v.bit_length(); return (v >> (bl - 128)) << (bl - 128) if bl > 128 else v
SH = [0, 1, 2, 7, 31, 32, 33, 62, 63]
# R1: add-back. numerator = Q * vhi(v) + t with t < Q * (v - vhi(v)): the estimate from the top limbs is Q, the true digit Q - 1
for n in (3, 4):
    for sh in SH:
        for _ in range(60):
            v = divisor(n, sh); vl = v - vhi(v)
            if vl == 0: continue
            # DIV: numerator must fit 256 bits
            qmax = (M // vhi(v))
            if qmax >= 1:
                Q = rnd.choice([1, qmax, rnd.randrange(1, qmax + 1), min(qmax, B - 1), min(qmax, B)]); t = rnd.choice([0, 1, rnd.randrange(0, min(Q * vl, 1 << 64))])
                u = Q * vhi(v) + t
                if u < W:
                    emit("R1 add-back DIV n=%d" % n, "DIV", u, v); emit("R1 add-back MOD n=%d" % n, "MOD", u, v)
                    emit("R1 add-back SDIV", "SDIV", (-u) % W if u < W // 2 else u, v); emit("R1 add-back SMOD", "SMOD", (-u) % W if u < W // 2 else u, v)
            # MULMOD: a = vhi(v) (fits 256 bits), b = Q of 1..4 limbs: product = Q * vhi(v), several digits
            for ql in (1, 2, 3, 4):
                Q = rnd.getrandbits(64 * ql) | (1 << (64 * ql - 1 - rnd.randrange(0, 3)))
                emit("R1 add-back MULMOD n=%d" % n, "MULMOD", vhi(v), Q, v); emit("R1 add-back MULMOD n=%d" % n, "MULMOD", Q, vhi(v), v)
# R2: overflow arm. numerator = (v - s) * 2^64: first digit is estimated 1 and corrected to 0, then the top limbs equal the divisor's
for n in (3, 4):
    for sh in SH:
        for _ in range(60):
            v = divisor(n, sh); s = rnd.choice([1, 2, rnd.randrange(1, 1 << 32), rnd.randrange(1, B)])
            if v - s <= 0: continue
            for k in (1, 2, 3, 4):
                emit("R2 overflow MULMOD n=%d" % n, "MULMOD", v - s, min(M, 1 << (64 * k)), v); emit("R2 overflow MULMOD n=%d" % n, "MULMOD", min(M, (1 << (64 * k)) - rnd.choice([0, 1])), v - s, v)
            if n == 3:
                emit("R2 overflow DIV n=3", "DIV", ((v - s) << 64) % W, v); emit("R2 overflow MOD n=3", "MOD", ((v - s) << 64) % W, v)
            emit("R2 near-divisor ADDMOD", "ADDMOD", v - s, M - rnd.randrange(0, 4), v); emit("R2 near-divisor ADDMOD", "ADDMOD", M, M, v)
# R3: zero quotient digits and exact multiples
for n in (1, 2, 3, 4):
    for _ in range(150):
        v = divisor(n, rnd.choice(SH)); k = rnd.randrange(0, 5 - n) if n < 4 else 0; small = rnd.choice([0, 1, v - 1, rnd.randrange(0, v)])
        u = (v << (64 * k)) + small
        if u < W: emit("R3 zero digits DIV", "DIV", u, v); emit("R3 zero digits MOD", "MOD", u, v)
        emit("R3 exact multiple MULMOD", "MULMOD", v, rnd.getrandbits(256), v); emit("R3 a*b+small MULMOD", "MULMOD", v - 1, v - 1, v); emit("R3 ADDMOD", "ADDMOD", v - 1, v - 1, v)
# R4: 2 by 1 and 3 by 2 reciprocal division, second correction (found by a search over a model of the two routines)
def recip1(d): return ((1 << 128) - 1) // d - B
def recip2(d): return ((1 << 192) - 1) // d - B
def arm_2x1(u, d):
    v = recip1(d); q = (u + (u >> 64) * v) % (1 << 128); q0 = q % B; q1 = ((q >> 64) + 1) % B; r = ((u % B) - q1 * d) % B; a1 = r > q0
    if a1: q1 = (q1 - 1) % B; r = (r + d) % B
    return a1, r >= d
def arm_3x2(u21, u0, d):
    v = recip2(d); q = ((u21 >> 64) * v + u21) % (1 << 128); r1 = ((u21 % B) - (q >> 64) * (d >> 64)) % B; t = (d % B) * (q >> 64)
    r = (((r1 << 64) | u0) - t - d) % (1 << 128); a1 = (r >> 64) >= (q % B)
    if a1: r = (r + d) % (1 << 128)
    return a1, r >= d
E1 = [0, 1, 2, 3, B - 1, B - 2, B - 3, 1 << 63, (1 << 63) - 1, (1 << 63) + 1, (1 << 32) - 1, 1 << 32, (1 << 32) + 1, 0xaaaaaaaaaaaaaaaa, 0x5555555555555555]
D1 = [1 << 63, (1 << 63) + 1, (1 << 63) + 2, B - 1, B - 2, B - 3, (1 << 63) + (1 << 32), B - (1 << 32), 0xaaaaaaaaaaaaaaab, 0xffffffff00000001, 0x8000000100000000] + [(1 << 63) | rnd.getrandbits(63) for _ in range(40)]
hit2 = [0, 0]; hit3 = [0, 0]
for d in D1:
    for uh in E1 + [d - 1, d - 2, d // 2]:
        if uh >= d: continue
        for ul in E1 + [d, d - 1, (d + 1) % B]:
            a1, a2 = arm_2x1((uh << 64) | ul, d); hit2[0] += a1; hit2[1] += a2
            emit("R4 2x1 grid" + (" second-correction" if a2 else ""), "DIV", (uh << 64) | ul, d); emit("R4 2x1 grid MOD", "MOD", (uh << 64) | ul, d)
            if a2: emit("R4 2x1 second-correction MULMOD", "MULMOD", (uh << 64) | ul, 1, d)
D2 = [(a << 64) | b for a in D1[:11] for b in [0, 1, B - 1, B - 2, 1 << 63, (1 << 32)]] + [((1 << 63) | rnd.getrandbits(63)) << 64 | rnd.getrandbits(64) for _ in range(30)]
E3 = [0, 1, B - 1, B - 2, 1 << 63, (1 << 63) - 1, 1 << 32]
for d in D2:
    for u2 in E3 + [(d >> 64) - 1, d >> 64]:
        for u1 in E3 + [d % B, (d % B - 1) % B]:
            u21 = (u2 << 64) | u1
            if u21 >= d: continue
            for u0 in E3 + [d % B]:
                a1, a2 = arm_3x2(u21, u0, d); hit3[0] += a1; hit3[1] += a2
                emit("R4 3x2 grid" + (" second-correction" if a2 else ""), "DIV", (u21 << 64) | u0, d); emit("R4 3x2 grid MOD", "MOD", (u21 << 64) | u0, d)
tags["model: 2x1 first/second correction hits"] = hit2; tags["model: 3x2 first/second correction hits"] = hit3
# R5: random sweep over limb shapes and shifts
for nl in range(1, 5):
    for dl in range(1, 5):
        for _ in range(250):
            a = rnd.getrandbits(64 * nl - rnd.randrange(0, 64)); d = divisor(dl, rnd.choice(SH))
            emit("R5 sweep", "DIV", a, d); emit("R5 sweep", "MOD", a, d); emit("R5 sweep", "SDIV", (-a) % W, d); emit("R5 sweep", "SMOD", a, (-d) % W)
for al in range(1, 5):
    for bl in range(1, 5):
        for dl in range(1, 5):
            for _ in range(60):
                a = rnd.getrandbits(64 * al); b = rnd.getrandbits(64 * bl); d = divisor(dl, rnd.choice(SH))
                emit("R5 sweep", "MULMOD", a, b, d); emit("R5 sweep", "ADDMOD", a | (1 << 255), b | (1 << 255), d)
# R6: the shapes of src/libraries: mulmod(a, b, not(0)) of FullMath.mulDiv, moduli 2^96, 2^128, 10^6 and 10^6 - fee, div by Q96 and by prices
for _ in range(1500):
    a = rnd.getrandbits(rnd.choice([64, 128, 160, 192, 256])); b = rnd.getrandbits(rnd.choice([64, 96, 128, 160, 256]))
    emit("R6 FullMath modulus 2^256-1", "MULMOD", a, b, M)
    emit("R6 modulus 2^96", "MULMOD", a, b, 1 << 96); emit("R6 modulus 2^128", "MULMOD", a, b, 1 << 128); emit("R6 modulus 1e6", "MULMOD", a, b, 10 ** 6 - rnd.choice([0, 100, 500, 3000, 10000]))
    emit("R6 div", "DIV", a, max(1, b >> rnd.randrange(0, 200)))
for Q in [1, 2, B - 1, B, B + 1, (1 << 128) - 1, 1 << 128, (1 << 192) - 1, 1 << 192, M, M - 1] + [rnd.getrandbits(256) for _ in range(300)]:
    hi_ = ((1 << 128) - 1) << 128
    emit("R6 add-back at modulus 2^256-1", "MULMOD", hi_, Q, M); emit("R6 add-back at modulus 2^256-1", "MULMOD", Q, hi_, M)
    for s in (1, 2, B - 1, rnd.randrange(1, B)):
        for k in (1, 2, 3, 4): emit("R6 overflow at modulus 2^256-1", "MULMOD", M - s, (1 << (64 * k)) % W or 1, M)
# R8: wide divisor. Divisors of 3 and 4 limbs with a large normalisation shift and all-ones lower limbs, quotient digits near 2^64:
# the shapes on which bits of the third divisor limb, or of the third numerator limb, decide the digit
for n in (3, 4):
    for sh in (1, 8, 16, 31, 32, 33, 48, 56, 60, 61, 62, 63):
        for _ in range(40):
            top = (1 << (63 - sh)) | (rnd.getrandbits(63 - sh) if sh < 63 else 0)
            lows = [rnd.choice([B - 1, B - 1, B - 2, (B - 1) ^ rnd.getrandbits(8), rnd.getrandbits(64) | (1 << 63)]) for _ in range(n - 1)]
            v = sum(l << (64 * i) for i, l in enumerate(lows + [top]))
            for Q in (B - 1, B - 2, B - rnd.randrange(1, 1 << 16), (1 << 63) + rnd.getrandbits(62), rnd.getrandbits(64) | (3 << 62)):
                r = rnd.choice([0, 1, v - 1, rnd.randrange(0, v)]); u = Q * v + r
                if u < W: emit("R8 wide divisor DIV n=%d" % n, "DIV", u, v); emit("R8 wide divisor MOD n=%d" % n, "MOD", u, v)
                s_ = rnd.randrange(0, 1 << 16)
                if v - s_ > 0:
                    emit("R8 wide divisor MULMOD n=%d" % n, "MULMOD", Q, v - s_, v); emit("R8 wide divisor MULMOD n=%d" % n, "MULMOD", (Q << 64) | rnd.getrandbits(64), v - s_, v)
                    emit("R8 wide divisor MULMOD n=%d" % n, "MULMOD", ((B - 1) << 128) | ((B - 1) << 64) | Q, v - s_, v)
# R7: EXP, SIGNEXTEND, shifts, comparisons, BYTE at their edges (not multi-limb division; kept small)
for _ in range(400):
    a = rnd.getrandbits(256); b = rnd.getrandbits(rnd.choice([1, 8, 9, 64, 256]))
    emit("R7 EXP", "EXP", rnd.choice([a, 2, 3, 10, M, 1 << 128]), rnd.choice([b, 0, 1, 2, 255, 256, 257]))
    for s in (0, 1, 63, 64, 65, 127, 128, 129, 191, 192, 255, 256, 1 << 64, rnd.randrange(0, 256)):
        emit("R7 shifts", "SHL", s, a); emit("R7 shifts", "SHR", s, a); emit("R7 shifts", "SAR", s, a | rnd.choice([0, 1 << 255]))
    emit("R7 SIGNEXTEND", "SIGNEXTEND", rnd.choice([0, 1, 2, 15, 30, 31, 32, 1 << 64]), a); emit("R7 BYTE", "BYTE", rnd.choice([0, 1, 31, 32, 1 << 70]), a)
    c = a ^ (1 << rnd.randrange(0, 256)) if rnd.random() < 0.5 else a
    for op in ("LT", "GT", "SLT", "SGT", "EQ"): emit("R7 compare", op, a, c)
open(sys.argv[2], "w").write("\n".join(out) + "\n")
open(sys.argv[2] + ".linetags", "w").write("\n".join(linetag) + "\n")
import json; json.dump({"seed": seed, "lines": len(out), "tags": tags}, open(sys.argv[2] + ".tags.json", "w"), indent=1)
print(len(out), "vectors;", {k: v for k, v in tags.items() if k.startswith("model") or "second" in k})
