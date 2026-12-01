# Independent BLS12-381 verification written by the cycle 41 verifier.
# Field tower: Fq2 = Fq[i]/(i^2+1); Fq12 = Fq[w]/(w^12 - 2 w^6 + 2), so w^6 = 1 + i.
# Hash to G2 follows RFC 9380 section 6.6.2/6.6.3 (non constant time), constants from Appendix E.3.
import hashlib

P = 0x1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaaab
R = 0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001
X_ABS = 0xd201000000010000  # BLS parameter x = -X_ABS

# ---------------- Fq2 as tuples (a, b) = a + b i
def f2(a, b=0): return (a % P, b % P)
def f2add(x, y): return ((x[0]+y[0]) % P, (x[1]+y[1]) % P)
def f2sub(x, y): return ((x[0]-y[0]) % P, (x[1]-y[1]) % P)
def f2neg(x): return ((-x[0]) % P, (-x[1]) % P)
def f2mul(x, y):
    a, b = x; c, d = y
    return ((a*c - b*d) % P, (a*d + b*c) % P)
def f2sq(x): return f2mul(x, x)
def f2inv(x):
    a, b = x
    n = (a*a + b*b) % P
    ni = pow(n, P-2, P)
    return ((a*ni) % P, (-b*ni) % P)
def f2pow(x, e):
    r = (1, 0)
    while e:
        if e & 1: r = f2mul(r, x)
        x = f2sq(x); e >>= 1
    return r
def f2iszero(x): return x[0] == 0 and x[1] == 0
def legendre(a): return pow(a % P, (P-1)//2, P)
def fp_sqrt(a):
    a %= P
    s = pow(a, (P+1)//4, P)
    return s if s*s % P == a else None
def f2_is_square(x):
    n = (x[0]*x[0] + x[1]*x[1]) % P
    return n == 0 or legendre(n) == 1
def f2sqrt(x):
    a, b = x
    if b == 0:
        s = fp_sqrt(a)
        if s is not None: return (s, 0)
        s = fp_sqrt(-a)
        return (0, s) if s is not None else None
    n = fp_sqrt(a*a + b*b)
    if n is None: return None
    inv2 = pow(2, P-2, P)
    for cand in ((a + n) * inv2, (a - n) * inv2):
        xr = fp_sqrt(cand)
        if xr is not None and xr != 0:
            yr = b * pow(2*xr, P-2, P) % P
            r = (xr, yr)
            if f2sq(r) == (a % P, b % P): return r
    return None
def sgn0_f2(x):
    s0 = x[0] & 1; z0 = x[0] == 0; s1 = x[1] & 1
    return s0 | (z0 & s1)

# ---------------- generic short Weierstrass affine arithmetic over Fq2 (None = infinity)
def g2add(p1, p2, A=(0, 0)):
    if p1 is None: return p2
    if p2 is None: return p1
    x1, y1 = p1; x2, y2 = p2
    if x1 == x2:
        if f2iszero(f2add(y1, y2)): return None
        lam = f2mul(f2add(f2mul(f2(3), f2sq(x1)), A), f2inv(f2mul(f2(2), y1)))
    else:
        lam = f2mul(f2sub(y2, y1), f2inv(f2sub(x2, x1)))
    x3 = f2sub(f2sub(f2sq(lam), x1), x2)
    y3 = f2sub(f2mul(lam, f2sub(x1, x3)), y1)
    return (x3, y3)
def g2mul(p, k):
    r = None
    while k:
        if k & 1: r = g2add(r, p)
        p = g2add(p, p); k >>= 1
    return r
B2 = f2(4, 4)
def on_g2(p): return f2sq(p[1]) == f2add(f2mul(f2sq(p[0]), p[0]), B2)

# ---------------- G1 over Fq (affine)
def g1add(p1, p2):
    if p1 is None: return p2
    if p2 is None: return p1
    x1, y1 = p1; x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % P == 0: return None
        lam = 3*x1*x1 * pow(2*y1, P-2, P) % P
    else:
        lam = (y2 - y1) * pow(x2 - x1, P-2, P) % P
    x3 = (lam*lam - x1 - x2) % P
    return (x3, (lam*(x1 - x3) - y1) % P)
def g1mul(p, k):
    r = None
    while k:
        if k & 1: r = g1add(r, p)
        p = g1add(p, p); k >>= 1
    return r
G1 = (0x17f1d3a73197d7942695638c4fa9ac0fc3688c4f9774b905a14e3a3f171bac586c55e83ff97a1aeffb3af00adb22c6bb,
      0x08b3f481e3aaa0f1a09e30ed741d8ae4fcf5e095d5d00af600db18cb2c04b3edd03cc744a2888ae40caa232946c5e7e1)

# ---------------- (de)compression, ZCash format
def g1_decompress(b):
    assert len(b) == 48
    c, inf, s = b[0] >> 7 & 1, b[0] >> 6 & 1, b[0] >> 5 & 1
    assert c == 1
    if inf: return None
    x = int.from_bytes(bytes([b[0] & 0x1f]) + b[1:], 'big')
    assert x < P
    y = fp_sqrt(x*x*x + 4)
    assert y is not None, 'G1 x not on curve'
    if (y > (P-1)//2) != bool(s): y = P - y
    return (x, y)
def g2_decompress(b):
    assert len(b) == 96
    c, inf, s = b[0] >> 7 & 1, b[0] >> 6 & 1, b[0] >> 5 & 1
    assert c == 1
    if inf: return None
    x1 = int.from_bytes(bytes([b[0] & 0x1f]) + b[1:48], 'big')
    x0 = int.from_bytes(b[48:], 'big')
    x = (x0, x1)
    y = f2sqrt(f2add(f2mul(f2sq(x), x), B2))
    assert y is not None, 'G2 x not on curve'
    big = (y[1] > (P-1)//2) if y[1] != 0 else (y[0] > (P-1)//2)
    if big != bool(s): y = f2neg(y)
    return (x, y)

# ---------------- hash to G2 (RFC 9380)
def expand_message_xmd(msg, dst, n):
    ell = (n + 31) // 32
    assert ell <= 255
    dstp = dst + bytes([len(dst)])
    b0 = hashlib.sha256(b'\x00'*64 + msg + n.to_bytes(2, 'big') + b'\x00' + dstp).digest()
    bs = [hashlib.sha256(b0 + b'\x01' + dstp).digest()]
    for i in range(2, ell+1):
        bs.append(hashlib.sha256(bytes(a ^ c for a, c in zip(b0, bs[-1])) + bytes([i]) + dstp).digest())
    return b''.join(bs)[:n]
def hash_to_field_f2(msg, dst, count=2):
    L = 64
    u = expand_message_xmd(msg, dst, count*2*L)
    out = []
    for i in range(count):
        e = []
        for j in range(2):
            off = L*(j + i*2)
            e.append(int.from_bytes(u[off:off+L], 'big') % P)
        out.append((e[0], e[1]))
    return out
A_ISO = f2(0, 240); B_ISO = f2(1012, 1012); Z_ISO = f2(-2, -1)
def map_to_curve_sswu(u):
    Zu2 = f2mul(Z_ISO, f2sq(u))
    den = f2add(f2sq(Zu2), Zu2)
    if f2iszero(den):
        x1 = f2mul(B_ISO, f2inv(f2mul(Z_ISO, A_ISO)))
    else:
        x1 = f2mul(f2mul(f2neg(B_ISO), f2inv(A_ISO)), f2add(f2(1), f2inv(den)))
    g = lambda x: f2add(f2add(f2mul(f2sq(x), x), f2mul(A_ISO, x)), B_ISO)
    gx1 = g(x1)
    if f2_is_square(gx1):
        x, y = x1, f2sqrt(gx1)
    else:
        x = f2mul(Zu2, x1); y = f2sqrt(g(x))
    if sgn0_f2(u) != sgn0_f2(y): y = f2neg(y)
    return (x, y)
def _h(s): return int(s.replace(' ', '').replace('\n', ''), 16)
K1 = [f2(_h('5c759507e8e333ebb5b7a9a47d7ed8532c52d39fd3a042a88b58423c50ae15d5c2638e343d9c71c6238aaaaaaaa97d6'), _h('5c759507e8e333ebb5b7a9a47d7ed8532c52d39fd3a042a88b58423c50ae15d5c2638e343d9c71c6238aaaaaaaa97d6')),
      f2(0, _h('11560bf17baa99bc32126fced787c88f984f87adf7ae0c7f9a208c6b4f20a4181472aaa9cb8d555526a9ffffffffc71a')),
      f2(_h('11560bf17baa99bc32126fced787c88f984f87adf7ae0c7f9a208c6b4f20a4181472aaa9cb8d555526a9ffffffffc71e'), _h('8ab05f8bdd54cde190937e76bc3e447cc27c3d6fbd7063fcd104635a790520c0a395554e5c6aaaa9354ffffffffe38d')),
      f2(_h('171d6541fa38ccfaed6dea691f5fb614cb14b4e7f4e810aa22d6108f142b85757098e38d0f671c7188e2aaaaaaaa5ed1'), 0)]
K2 = [f2(0, _h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaa63')),
      f2(0xc, _h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaa9f'))]
K3 = [f2(_h('1530477c7ab4113b59a4c18b076d11930f7da5d4a07f649bf54439d87d27e500fc8c25ebf8c92f6812cfc71c71c6d706'), _h('1530477c7ab4113b59a4c18b076d11930f7da5d4a07f649bf54439d87d27e500fc8c25ebf8c92f6812cfc71c71c6d706')),
      f2(0, _h('5c759507e8e333ebb5b7a9a47d7ed8532c52d39fd3a042a88b58423c50ae15d5c2638e343d9c71c6238aaaaaaaa97be')),
      f2(_h('11560bf17baa99bc32126fced787c88f984f87adf7ae0c7f9a208c6b4f20a4181472aaa9cb8d555526a9ffffffffc71c'), _h('8ab05f8bdd54cde190937e76bc3e447cc27c3d6fbd7063fcd104635a790520c0a395554e5c6aaaa9354ffffffffe38f')),
      f2(_h('124c9ad43b6cf79bfbf7043de3811ad0761b0f37a1e26286b0e977c69aa274524e79097a56dc4bd9e1b371c71c718b10'), 0)]
K4 = [f2(_h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffa8fb'), _h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffa8fb')),
      f2(0, _h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffa9d3')),
      f2(0x12, _h('1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaa99'))]
def poly(cs, x):
    r = f2(0)
    for c in reversed(cs): r = f2add(f2mul(r, x), c)
    return r
def iso_map(pt):
    x, y = pt
    xn = poly(K1, x); xd = poly(K2 + [f2(1)], x)
    yn = poly(K3, x); yd = poly(K4 + [f2(1)], x)
    return (f2mul(xn, f2inv(xd)), f2mul(y, f2mul(yn, f2inv(yd))))
H_EFF = _h('bc69f08f2ee75b3584c6a0ea91b352888e2a8e9145ad7689986ff031508ffe1329c2f178731db956d82bf015d1212b02ec0ec69d7477c1ae954cbc06689f6a359894c0adebbf6b4e8020005aaa95551')
def hash_to_g2(msg, dst):
    u0, u1 = hash_to_field_f2(msg, dst)
    q0 = iso_map(map_to_curve_sswu(u0)); q1 = iso_map(map_to_curve_sswu(u1))
    return g2mul(g2add(q0, q1), H_EFF)

# ---------------- Fq12 as lists of 12 ints, modulus w^12 = 2 w^6 - 2
def f12mul(a, b):
    t = [0]*23
    for i, ai in enumerate(a):
        if ai:
            for j, bj in enumerate(b):
                if bj: t[i+j] += ai*bj
    for k in range(22, 11, -1):
        c = t[k]
        if c:
            t[k-6] += 2*c; t[k-12] -= 2*c
    return [v % P for v in t[:12]]
F12ONE = [1] + [0]*11
def f12pow(a, e):
    r = F12ONE
    while e:
        if e & 1: r = f12mul(r, a)
        a = f12mul(a, a); e >>= 1
    return r
def emb(x):  # Fq2 -> Fq12 : a + b i = (a - b) + b w^6
    v = [0]*12; v[0] = (x[0] - x[1]) % P; v[6] = x[1] % P
    return v
def shift(v, k):  # multiply by w^k (k < 12) for sparse v with entries only at 0 and 6
    out = [0]*12
    for i, c in enumerate(v):
        if c:
            j = i + k
            if j < 12: out[j] = (out[j] + c) % P
            else:
                out[j-6] = (out[j-6] + 2*c) % P; out[j-12] = (out[j-12] - 2*c) % P
    return out
CINV = f2mul(f2(1, -1), f2(pow(2, P-2, P)))  # (1+i)^-1 = w^-6
def line(T, lam, Pg1):
    # untwist (x', y') on E' -> (x' w^-2, y' w^-3) on E/Fq12, w^-2 = c w^4, w^-3 = c w^3, w^-1 = c w^5, c = (1+i)^-1
    # l = yP - y - lam (xP - x)  with y = yT c w^3, x = xT c w^4, lam_full = lam c w^5
    xP, yP = Pg1; xT, yT = T
    c = CINV
    v = [0]*12; v[0] = yP % P
    t1 = shift(emb(f2mul(yT, c)), 3)
    t2 = shift(emb(f2mul(f2mul(lam, c), f2(xP))), 5)
    t3 = shift(emb(f2mul(f2mul(f2mul(lam, c), f2mul(xT, c)), f2(1))), 9)
    return [(v[i] - t1[i] - t2[i] + t3[i]) % P for i in range(12)]
def miller(Q, Pg1):
    T = Q; f = F12ONE
    for bit in bin(X_ABS)[3:]:
        lam = f2mul(f2mul(f2(3), f2sq(T[0])), f2inv(f2mul(f2(2), T[1])))
        f = f12mul(f12mul(f, f), line(T, lam, Pg1))
        T = g2add(T, T)
        if bit == '1':
            lam = f2mul(f2sub(Q[1], T[1]), f2inv(f2sub(Q[0], T[0])))
            f = f12mul(f, line(T, lam, Pg1))
            T = g2add(T, Q)
    return f
FINAL_EXP = (P**12 - 1) // R
def pairing_product_is_one(pairs):
    f = F12ONE
    for (g1p, g2p) in pairs:
        f = f12mul(f, miller(g2p, g1p))
    return f12pow(f, FINAL_EXP) == F12ONE

DST_POP = b'BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_'
def fast_aggregate_verify(pubkeys_bytes, msg, sig_bytes):
    agg = None
    for pk in pubkeys_bytes: agg = g1add(agg, g1_decompress(pk))
    S = g2_decompress(sig_bytes)
    assert on_g2(S)
    H = hash_to_g2(msg, DST_POP)
    negG1 = (G1[0], (-G1[1]) % P)
    return pairing_product_is_one([(negG1, S), (agg, H)])
