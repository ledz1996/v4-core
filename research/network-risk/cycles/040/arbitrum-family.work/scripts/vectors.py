"""Vectors for the local run of the integer library and the jump destination analysis.
gen <seed> <n per op> <out.bin> <expected.bin> <jd count>: writes records and the expected answers computed with Python integers
(the Yellow Paper definitions, no uint256 code). check <expected.bin> <got.bin> <ops.json>: compares."""
import sys, os, random, json, struct
M = 1 << 256; MASK = M - 1
def sgn(x): return x - M if x >> 255 else x
def u(x): return x & MASK
def ref(op, a, b, c):
    if op == 0x01: return u(a + b)
    if op == 0x02: return u(a * b)
    if op == 0x03: return u(a - b)
    if op == 0x04: return 0 if b == 0 else a // b
    if op == 0x05:
        if b == 0: return 0
        sa, sb = sgn(a), sgn(b); qq = abs(sa) // abs(sb); return u(-qq if (sa < 0) != (sb < 0) else qq)
    if op == 0x06: return 0 if b == 0 else a % b
    if op == 0x07:
        if b == 0: return 0
        sa, sb = sgn(a), sgn(b); r = abs(sa) % abs(sb); return u(-r if sa < 0 else r)
    if op == 0x08: return 0 if c == 0 else (a + b) % c
    if op == 0x09: return 0 if c == 0 else (a * b) % c
    if op == 0x0a: return pow(a, b, M)
    if op == 0x0b:
        if a >= 31: return b
        bit = 8 * a + 7; m = (1 << bit) - 1
        return (b | (MASK ^ m)) if (b >> bit) & 1 else (b & m)
    if op == 0x10: return int(a < b)
    if op == 0x11: return int(a > b)
    if op == 0x12: return int(sgn(a) < sgn(b))
    if op == 0x13: return int(sgn(a) > sgn(b))
    if op == 0x14: return int(a == b)
    if op == 0x15: return int(a == 0)
    if op == 0x16: return a & b
    if op == 0x17: return a | b
    if op == 0x18: return a ^ b
    if op == 0x19: return a ^ MASK
    if op == 0x1a: return 0 if a >= 32 else (b >> (8 * (31 - a))) & 0xff
    if op == 0x1b: return 0 if a >= 256 else u(b << a)
    if op == 0x1c: return 0 if a >= 256 else b >> a
    if op == 0x1d: return (MASK if b >> 255 else 0) if a >= 256 else u(sgn(b) >> a)
    raise ValueError(op)
OPS = [0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d]
EDGE = [0, 1, 2, 3, 0xff, 2**63, 2**64 - 1, 2**64, 2**64 + 1, 2**127, 2**128 - 1, 2**128, 2**128 + 1, 2**160 - 1, 2**191, 2**192 - 1, 2**192, 2**192 + 1,
        2**255 - 1, 2**255, 2**255 + 1, MASK - 2**192, MASK - 2**128, MASK - 2**64, MASK - 2, MASK - 1, MASK, 0x1000276a3, 2**96, 2**96 - 1,
        0xfffd8963efd1fc6a506488495d951d5263988d26]   # the last three: TickMath and FixedPoint96 constants in src/libraries
def limbs(rng):
    v = 0
    for i in range(4):
        k = rng.randrange(6)
        l = [0, 1, 2**63, 2**64 - 1, rng.getrandbits(64), rng.getrandbits(rng.randrange(1, 65))][k]
        v |= l << (64 * i)
    return v
def val(rng):
    k = rng.randrange(10)
    if k < 3: return rng.choice(EDGE)
    if k < 6: return limbs(rng)
    if k < 8: return rng.getrandbits(rng.randrange(1, 257))
    if k == 8: return u(rng.choice(EDGE) + rng.randrange(-3, 4))
    return rng.getrandbits(256)
def small(rng):
    return rng.choice([0, 1, 2, 7, 8, 14, 15, 16, 29, 30, 31, 32, 33, 63, 64, 65, 127, 128, 129, 191, 192, 193, 254, 255, 256, 257, 2**32, 2**64, 2**64 + 255, 2**128 + 3, MASK, rng.randrange(0, 300)])
def triple(op, rng):
    a, b, c = val(rng), val(rng), val(rng)
    if op in (0x0b, 0x1a, 0x1b, 0x1c, 0x1d) and rng.random() < 0.8: a = small(rng)
    if op == 0x09:
        k = rng.randrange(8)
        if k == 0: c = MASK                                   # FullMath.mulDiv line 24: mulmod(a, b, not(0))
        elif k == 1: c = rng.getrandbits(256) | (1 << 255)    # top limb set, normalised
        elif k == 2: c = (rng.getrandbits(64) or 1) << 192 | rng.getrandbits(192)   # top limb set, any size
        elif k == 3: c = rng.getrandbits(192) or 1            # top limb zero: division path
        elif k == 4 and c > 2: a, b = c - 1, rng.choice([c - 1, 2, c - 2, MASK % c]) if c > 2 else 1
        elif k == 5 and c: a = u(c * rng.randrange(1, 4) + rng.randrange(-2, 3)); 
    if op == 0x08 and rng.random() < 0.3 and c: a, b = u(c - rng.randrange(0, 3)), u(c - rng.randrange(0, 3))
    if op in (0x04, 0x05, 0x06, 0x07) and rng.random() < 0.3:
        b = rng.choice([1, 2, MASK, 2**255, 2**64, 2**64 - 1, 2**128, 2**192, rng.getrandbits(64) or 1, (rng.getrandbits(64) or 1) << 64, (rng.getrandbits(63) | 2**63) << 192 | rng.getrandbits(192)])
        if rng.random() < 0.2: a = 2**255                     # SDIV of the minimum by -1 and friends
    if op == 0x0a and rng.random() < 0.7: b = rng.choice([0, 1, 2, 3, 255, 256, 257, rng.randrange(0, 600)])
    return a, b, c
def jd_ref(code):
    n = len(code); bits = bytearray(n // 8 + 1 + 4); pc = 0
    while pc < n:
        op = code[pc]; pc += 1
        if 0x60 <= op <= 0x7f:
            k = op - 0x5f
            for j in range(k):
                p = pc + j
                if p // 8 < len(bits): bits[p // 8] |= 1 << (p % 8)
            pc += k
    return bytes(bits)
def jd_ref_spec(code):
    """Second statement of the same rule, written from the specification: a byte is data when it lies inside the immediate of
    an earlier PUSH. Returned in the same layout, with the bits beyond the code end that a final PUSH covers."""
    n = len(code); data = set(); pc = 0
    while pc < n:
        op = code[pc]
        if 0x60 <= op <= 0x7f: data.update(range(pc + 1, pc + 1 + op - 0x5f)); pc += op - 0x5f
        pc += 1
    bits = bytearray(n // 8 + 5)
    for p in data:
        if p // 8 < len(bits): bits[p // 8] |= 1 << (p % 8)
    return bytes(bits)
if __name__ == "__main__":
    if sys.argv[1] == "gen":
        seed, n, outp, expp, njd = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5], int(sys.argv[6])
        codes = [bytes.fromhex(open(p).read().strip().removeprefix("0x")) for p in sys.argv[7:]]
        rng = random.Random(seed)
        with open(outp, "wb") as f, open(expp, "wb") as g:
            for op in OPS:
                for _ in range(n):
                    a, b, c = triple(op, rng)
                    f.write(bytes([op]) + a.to_bytes(32, "big") + b.to_bytes(32, "big") + c.to_bytes(32, "big")); g.write(ref(op, a, b, c).to_bytes(32, "big"))
            for i in range(njd):
                k = rng.randrange(4)
                if k == 0: code = bytes(rng.getrandbits(8) for _ in range(rng.randrange(0, 300)))
                elif k == 1: code = bytes(rng.choice([0x5b, 0x60, 0x61, 0x67, 0x6f, 0x70, 0x77, 0x7e, 0x7f, 0x80, 0xff, 0x00, 0x5f]) for _ in range(rng.randrange(0, 200)))
                elif k == 2: code = bytes(rng.getrandbits(8) for _ in range(rng.randrange(0, 40))) + bytes([rng.randrange(0x60, 0x80)]) + bytes(rng.getrandbits(8) for _ in range(rng.randrange(0, 34)))
                else: code = bytes([0x5b] * rng.randrange(0, 9)) + bytes([rng.randrange(0x5f, 0x81)]) * rng.randrange(1, 70)
                codes.append(code)
            for code in codes:
                r1 = jd_ref(code); assert r1 == jd_ref_spec(code)
                f.write(bytes([0xff]) + len(code).to_bytes(32, "big") + bytes(64) + code); g.write(r1)
        print("records", len(OPS) * n, "codes", len(codes))
    else:
        exp = open(sys.argv[2], "rb").read(); got = open(sys.argv[3], "rb").read()
        print(json.dumps({"expectedBytes": len(exp), "gotBytes": len(got), "equal": exp == got,
                          "firstDifferenceAt": next((i for i, (x, y) in enumerate(zip(exp, got)) if x != y), None)}))
