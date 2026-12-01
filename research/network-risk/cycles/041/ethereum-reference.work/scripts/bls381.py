"""BLS12-381 and the Ethereum BLS signature check, written for cycle 41 from the curve definition.

Nothing is imported from a pairing library. The field tower is Fp2 = Fp[u]/(u^2+1),
Fp6 = Fp2[v]/(v^3-(1+u)), Fp12 = Fp6[w]/(w^2-v). All curve arithmetic is affine with one field
inversion per step, and the pairing is the plain ate pairing: Q is moved from the twist to
E(Fp12), the Miller loop runs over |x| with line functions evaluated in Fp12, and the final
exponent (p^12-1)/r is applied as conj(f)/f followed by a square and multiply power to (p^6+1)/r.
That is slow (about two seconds for a check) and has few places to be wrong.

The isogeny constants and h_eff of hash to curve are parsed from the text of RFC 9380, which the
caller passes as a file, so no long constant of the map is typed here.
"""
import hashlib, re

P = 0x1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaaab
R = 0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001
XABS = 0xd201000000010000          # the curve parameter is x = -XABS
# the BLS12 family fixes p and r as polynomials in x; a mistyped digit above fails here
_x = -XABS
assert R == _x**4 - _x**2 + 1
assert P == ((_x - 1)**2 * R) // 3 + _x and ((_x - 1)**2 * R) % 3 == 0
assert P % 4 == 3 and (P**6 + 1) % R == 0

# ---------------------------------------------------------------- Fp2
def f2add(a, b): return ((a[0] + b[0]) % P, (a[1] + b[1]) % P)
def f2sub(a, b): return ((a[0] - b[0]) % P, (a[1] - b[1]) % P)
def f2neg(a): return (-a[0] % P, -a[1] % P)
def f2mul(a, b):
    return ((a[0] * b[0] - a[1] * b[1]) % P, (a[0] * b[1] + a[1] * b[0]) % P)
def f2inv(a):
    n = pow(a[0] * a[0] + a[1] * a[1], -1, P)
    return (a[0] * n % P, -a[1] * n % P)
F2Z, F2O = (0, 0), (1, 0)
XI = (1, 1)                         # v^3 = 1 + u
def f2mulxi(a): return ((a[0] - a[1]) % P, (a[0] + a[1]) % P)

def fp_sqrt(a):
    s = pow(a, (P + 1) // 4, P)
    return s if s * s % P == a % P else None

def f2sqrt(a):
    """Any square root of a in Fp2, or None."""
    a0, a1 = a[0] % P, a[1] % P
    if a1 == 0:
        s = fp_sqrt(a0)
        if s is not None: return (s, 0)
        s = fp_sqrt(-a0 % P)
        return (0, s) if s is not None else None
    n = fp_sqrt((a0 * a0 + a1 * a1) % P)
    if n is None: return None
    half = pow(2, -1, P)
    for cand in ((a0 + n) * half % P, (a0 - n) * half % P):
        x0 = fp_sqrt(cand)
        if x0 is not None and x0 != 0:
            x1 = a1 * pow(2 * x0, -1, P) % P
            r = (x0, x1)
            if f2mul(r, r) == (a0, a1): return r
    return None

# ---------------------------------------------------------------- Fp6
def f6add(a, b): return (f2add(a[0], b[0]), f2add(a[1], b[1]), f2add(a[2], b[2]))
def f6sub(a, b): return (f2sub(a[0], b[0]), f2sub(a[1], b[1]), f2sub(a[2], b[2]))
def f6neg(a): return (f2neg(a[0]), f2neg(a[1]), f2neg(a[2]))
def f6mul(a, b):
    a0, a1, a2 = a; b0, b1, b2 = b
    c0 = f2add(f2mul(a0, b0), f2mulxi(f2add(f2mul(a1, b2), f2mul(a2, b1))))
    c1 = f2add(f2add(f2mul(a0, b1), f2mul(a1, b0)), f2mulxi(f2mul(a2, b2)))
    c2 = f2add(f2add(f2mul(a0, b2), f2mul(a1, b1)), f2mul(a2, b0))
    return (c0, c1, c2)
def f6mulv(a): return (f2mulxi(a[2]), a[0], a[1])
def f6inv(a):
    a0, a1, a2 = a
    t0 = f2sub(f2mul(a0, a0), f2mulxi(f2mul(a1, a2)))
    t1 = f2sub(f2mulxi(f2mul(a2, a2)), f2mul(a0, a1))
    t2 = f2sub(f2mul(a1, a1), f2mul(a0, a2))
    d = f2inv(f2add(f2mul(a0, t0), f2mulxi(f2add(f2mul(a2, t1), f2mul(a1, t2)))))
    return (f2mul(t0, d), f2mul(t1, d), f2mul(t2, d))
F6Z, F6O = (F2Z, F2Z, F2Z), (F2O, F2Z, F2Z)

# ---------------------------------------------------------------- Fp12
def f12add(a, b): return (f6add(a[0], b[0]), f6add(a[1], b[1]))
def f12sub(a, b): return (f6sub(a[0], b[0]), f6sub(a[1], b[1]))
def f12neg(a): return (f6neg(a[0]), f6neg(a[1]))
def f12mul(a, b):
    a0, a1 = a; b0, b1 = b
    return (f6add(f6mul(a0, b0), f6mulv(f6mul(a1, b1))), f6add(f6mul(a0, b1), f6mul(a1, b0)))
def f12inv(a):
    a0, a1 = a
    d = f6inv(f6sub(f6mul(a0, a0), f6mulv(f6mul(a1, a1))))
    return (f6mul(a0, d), f6neg(f6mul(a1, d)))
def f12conj(a): return (a[0], f6neg(a[1]))
F12Z, F12O = (F6Z, F6Z), (F6O, F6Z)
def f12pow(a, e):
    r = F12O
    for bit in bin(e)[2:]:
        r = f12mul(r, r)
        if bit == "1": r = f12mul(r, a)
    return r
def fp_to_f12(a): return (((a % P, 0), F2Z, F2Z), F6Z)
def f2_to_f12(a): return ((a, F2Z, F2Z), F6Z)
W = (F6Z, F6O)                      # w

# ---------------------------------------------------------------- curves, affine, None is infinity
class Field:
    def __init__(s, add, sub, mul, inv, neg, zero, one):
        s.add, s.sub, s.mul, s.inv, s.neg, s.zero, s.one = add, sub, mul, inv, neg, zero, one
FP = Field(lambda a, b: (a + b) % P, lambda a, b: (a - b) % P, lambda a, b: a * b % P,
           lambda a: pow(a, -1, P), lambda a: -a % P, 0, 1)
FP2 = Field(f2add, f2sub, f2mul, f2inv, f2neg, F2Z, F2O)
FP12 = Field(f12add, f12sub, f12mul, f12inv, f12neg, F12Z, F12O)

def slope(F, p, q):
    """Slope of the line through p and q (tangent when equal). None when the line is vertical."""
    (x1, y1), (x2, y2) = p, q
    if x1 == x2:
        if y1 != y2 or y1 == F.zero: return None
        x1s = F.mul(x1, x1)
        return F.mul(F.add(F.add(x1s, x1s), x1s), F.inv(F.add(y1, y1)))
    return F.mul(F.sub(y2, y1), F.inv(F.sub(x2, x1)))

def padd(F, p, q):
    if p is None: return q
    if q is None: return p
    lam = slope(F, p, q)
    if lam is None: return None
    x3 = F.sub(F.sub(F.mul(lam, lam), p[0]), q[0])
    return (x3, F.sub(F.mul(lam, F.sub(p[0], x3)), p[1]))

def pneg(F, p): return None if p is None else (p[0], F.neg(p[1]))

def pmul(F, p, k):
    if k < 0: return pmul(F, pneg(F, p), -k)
    r = None
    for bit in bin(k)[2:] if k else "":
        r = padd(F, r, r)
        if bit == "1": r = padd(F, r, p)
    return r

B1 = 4
B2 = (4, 4)
def on_g1(p): return p is None or (p[1] * p[1] - p[0] ** 3 - B1) % P == 0
def on_g2(p): return p is None or f2sub(f2mul(p[1], p[1]), f2add(f2mul(f2mul(p[0], p[0]), p[0]), B2)) == F2Z

G1 = (0x17f1d3a73197d7942695638c4fa9ac0fc3688c4f9774b905a14e3a3f171bac586c55e83ff97a1aeffb3af00adb22c6bb,
      0x08b3f481e3aaa0f1a09e30ed741d8ae4fcf5e095d5d00af600db18cb2c04b3edd03cc744a2888ae40caa232946c5e7e1)
G2 = ((0x024aa2b2f08f0a91260805272dc51051c6e47ad4fa403b02b4510b647ae3d1770bac0326a805bbefd48056c8c121bdb8,
       0x13e02b6052719f607dacd3a088274f65596bd0d09920b61ab5da61bbdc7f5049334cf11213945d57e5ac7d055d042b7e),
      (0x0ce5d527727d6e118cc9cdc6da2e351aadfd9baa8cbdd3a76d429a695160d12c923ac9cc3baca289e193548608b82801,
       0x0606c4a02ea734cc32acd2b02bc28b99cb3e287e85a763af267492ab572e99ab3f370d275cec1da1aaa9075ff05f79be))
assert on_g1(G1) and on_g2(G2)

# ---------------------------------------------------------------- pairing
_WINV2 = f12inv(f12mul(W, W))
_WINV3 = f12inv(f12mul(f12mul(W, W), W))
def untwist(q):
    """E'(Fp2): y^2 = x^3 + 4(1+u)  ->  E(Fp12): y^2 = x^3 + 4, (x, y) -> (x / w^2, y / w^3)."""
    return (f12mul(f2_to_f12(q[0]), _WINV2), f12mul(f2_to_f12(q[1]), _WINV3))

def miller(p, q):
    """f_{|x|,Q}(P), inverted because x is negative. p in E(Fp), q on the twist over Fp2."""
    if p is None or q is None: return F12O
    Q = untwist(q)
    xp, yp = fp_to_f12(p[0]), fp_to_f12(p[1])
    def line(a, b):
        lam = slope(FP12, a, b)
        if lam is None: return f12sub(xp, a[0])
        return f12sub(f12sub(yp, a[1]), f12mul(lam, f12sub(xp, a[0])))
    f, T = F12O, Q
    for bit in bin(XABS)[3:]:
        f = f12mul(f12mul(f, f), line(T, T)); T = padd(FP12, T, T)
        if bit == "1":
            f = f12mul(f, line(T, Q)); T = padd(FP12, T, Q)
    return f12inv(f)

def final_exp(f):
    f = f12mul(f12conj(f), f12inv(f))            # f^(p^6 - 1)
    return f12pow(f, (P**6 + 1) // R)

def pairing(p, q): return final_exp(miller(p, q))

def pairing_product_is_one(pairs):
    f = F12O
    for p, q in pairs: f = f12mul(f, miller(p, q))
    return final_exp(f) == F12O

# ---------------------------------------------------------------- serialization (ZCash format)
class DecodeError(ValueError): pass

def g1_decompress(b):
    if len(b) != 48: raise DecodeError("G1 length")
    c, inf, sgn = b[0] >> 7, (b[0] >> 6) & 1, (b[0] >> 5) & 1
    if not c: raise DecodeError("G1 not compressed")
    x = int.from_bytes(b, "big") & ((1 << 381) - 1)
    if inf:
        if x or sgn: raise DecodeError("G1 infinity with data")
        return None
    if x >= P: raise DecodeError("G1 x not reduced")
    y = fp_sqrt((x * x * x + B1) % P)
    if y is None: raise DecodeError("G1 x not on curve")
    if (y > (P - 1) // 2) != bool(sgn): y = P - y
    return (x, y)

def g1_compress(p):
    if p is None: return bytes([0xc0]) + bytes(47)
    v = p[0] | (1 << 383) | ((1 << 381) if p[1] > (P - 1) // 2 else 0)
    return v.to_bytes(48, "big")

def _f2_larger(y):
    n = f2neg(y)
    return (y[1], y[0]) > (n[1], n[0])

def g2_decompress(b):
    if len(b) != 96: raise DecodeError("G2 length")
    c, inf, sgn = b[0] >> 7, (b[0] >> 6) & 1, (b[0] >> 5) & 1
    if not c: raise DecodeError("G2 not compressed")
    x1 = int.from_bytes(b[:48], "big") & ((1 << 381) - 1)
    x0 = int.from_bytes(b[48:], "big")
    if inf:
        if x0 or x1 or sgn: raise DecodeError("G2 infinity with data")
        return None
    if x0 >= P or x1 >= P: raise DecodeError("G2 x not reduced")
    x = (x0, x1)
    y = f2sqrt(f2add(f2mul(f2mul(x, x), x), B2))
    if y is None: raise DecodeError("G2 x not on curve")
    if _f2_larger(y) != bool(sgn): y = f2neg(y)
    return (x, y)

def g2_compress(q):
    if q is None: return bytes([0xc0]) + bytes(95)
    v = q[0][1] | (1 << 383) | ((1 << 381) if _f2_larger(q[1]) else 0)
    return v.to_bytes(48, "big") + q[0][0].to_bytes(48, "big")

def in_g1(p): return on_g1(p) and pmul(FP, p, R) is None
def in_g2(q): return on_g2(q) and pmul(FP2, q, R) is None

# ---------------------------------------------------------------- hash to G2 (RFC 9380)
def expand_message_xmd(msg, dst, n):
    if len(dst) > 255: raise ValueError("dst too long")
    ell = (n + 31) // 32
    if ell > 255: raise ValueError("too long")
    dstp = dst + bytes([len(dst)])
    b0 = hashlib.sha256(bytes(64) + msg + n.to_bytes(2, "big") + b"\0" + dstp).digest()
    b = [hashlib.sha256(b0 + b"\x01" + dstp).digest()]
    for i in range(2, ell + 1):
        b.append(hashlib.sha256(bytes(x ^ y for x, y in zip(b0, b[-1])) + bytes([i]) + dstp).digest())
    return b"".join(b)[:n]

def hash_to_field_fp2(msg, dst, count):
    L = 64
    u = expand_message_xmd(msg, dst, count * 2 * L)
    return [tuple(int.from_bytes(u[L * (j + 2 * i):L * (j + 2 * i) + L], "big") % P for j in range(2)) for i in range(count)]

SSWU_A, SSWU_B, SSWU_Z = (0, 240), (1012, 1012), (-2 % P, -1 % P)
def sgn0(a):
    return (a[0] & 1) | ((a[0] == 0) & (a[1] & 1))

def _gprime(x): return f2add(f2add(f2mul(f2mul(x, x), x), f2mul(SSWU_A, x)), SSWU_B)

def map_to_curve_sswu(u):
    """Section 6.6.2 as written, on E': y^2 = x^3 + A x + B."""
    u2 = f2mul(u, u); zu2 = f2mul(SSWU_Z, u2)
    t = f2add(f2mul(zu2, zu2), zu2)
    nba = f2mul(f2neg(SSWU_B), f2inv(SSWU_A))
    if t == F2Z: x1 = f2mul(SSWU_B, f2inv(f2mul(SSWU_Z, SSWU_A)))
    else: x1 = f2mul(nba, f2add(F2O, f2inv(t)))
    y = f2sqrt(_gprime(x1)); x = x1
    if y is None:
        x = f2mul(zu2, x1); y = f2sqrt(_gprime(x))
        if y is None: raise ArithmeticError("neither candidate is a square")
    if sgn0(u) != sgn0(y): y = f2neg(y)
    return (x, y)

class Suite:
    """Constants of BLS12381G2_XMD:SHA-256_SSWU_RO_ read from the RFC text."""
    def __init__(self, rfc_path):
        txt = open(rfc_path, encoding="utf-8").read()
        a = txt.rindex("E.3.  3-Isogeny Map for BLS12-381 G2")
        sec = txt[a:txt.index("Appendix F.  Straight-Line", a)]
        self.k = {}
        for m in re.finditer(r"\*  k_\((\d),(\d)\) = (.*?)(?=\n\n)", sec, re.S):
            expr = re.sub(r"\s+", "", m.group(3))
            c0 = c1 = 0
            for term in expr.split("+"):
                if term.endswith("*I"): c1 = int(term[:-2], 16)
                else: c0 = int(term, 16)
            self.k[(int(m.group(1)), int(m.group(2)))] = (c0, c1)
        assert len(self.k) == 4 + 2 + 4 + 3, len(self.k)
        b = txt.rindex("8.8.2.  BLS12-381 G2")
        m = re.search(r"h_eff: (0x[0-9a-f\s]+?)\n\n", txt[b:b + 3000])
        self.h_eff = int(re.sub(r"\s+", "", m.group(1)), 16)

    def iso(self, pt):
        x, y = pt; k = self.k
        def poly(cs):
            acc = F2Z
            for c in cs: acc = f2add(f2mul(acc, x), c)
            return acc
        xn = poly([k[1, 3], k[1, 2], k[1, 1], k[1, 0]])
        xd = poly([F2O, k[2, 1], k[2, 0]])
        yn = poly([k[3, 3], k[3, 2], k[3, 1], k[3, 0]])
        yd = poly([F2O, k[4, 2], k[4, 1], k[4, 0]])
        if xd == F2Z or yd == F2Z: return None
        return (f2mul(xn, f2inv(xd)), f2mul(y, f2mul(yn, f2inv(yd))))

    def hash_to_g2(self, msg, dst):
        u0, u1 = hash_to_field_fp2(msg, dst, 2)
        q0, q1 = self.iso(map_to_curve_sswu(u0)), self.iso(map_to_curve_sswu(u1))
        assert on_g2(q0) and on_g2(q1)
        return pmul(FP2, padd(FP2, q0, q1), self.h_eff)

DST_POP = b"BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_"

# ---------------------------------------------------------------- the signature scheme (min pubkey size)
def key_validate(pk_bytes):
    try: p = g1_decompress(pk_bytes)
    except DecodeError: return None
    if p is None or not in_g1(p): return None
    return p

def core_verify_points(suite, pk_point, msg, sig_bytes, dst=DST_POP):
    try: s = g2_decompress(sig_bytes)
    except DecodeError: return False
    if not in_g2(s): return False
    h = suite.hash_to_g2(msg, dst)
    return pairing_product_is_one([(pk_point, h), (pneg(FP, G1), s)])

def verify(suite, pk_bytes, msg, sig_bytes):
    p = key_validate(pk_bytes)
    return p is not None and core_verify_points(suite, p, msg, sig_bytes)

def fast_aggregate_verify(suite, pks, msg, sig_bytes, validated=None):
    """FastAggregateVerify of the BLS signature draft, proof of possession scheme. validated is an optional
    cache {pubkey bytes: point} of keys that already passed key_validate."""
    if len(pks) == 0: return False
    agg = None
    for b in pks:
        p = validated.get(b) if validated is not None else None
        if p is None:
            p = key_validate(b)
            if p is None: return False
            if validated is not None: validated[b] = p
        agg = padd(FP, agg, p)
    return core_verify_points(suite, agg, msg, sig_bytes)
