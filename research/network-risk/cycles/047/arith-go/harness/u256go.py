# Limb-level Python transliteration of holiman/uint256 as pinned by the Go-family engines.
#   v132 = tag v1.3.2 commit a17fcfb6f8b0 (nitro geth fork, bor, bsc, celo op-geth)
#   v124 = tag v1.2.4 commit f24ed59bea89 (libevm / avalanchego)
# Source read from ../src/uint256-v1.3.2@a17fcfb6f8b0/{uint256.go,mod.go,div.go} and
# ../src/uint256-v1.2.4@f24ed59bea89/{uint256.go,mod.go,div.go}. Line numbers in comments refer to v1.3.2
# unless marked [124]. The Go source is never executed; this file is my own code.
#
# An Int is a python list of 4 limbs, least significant first (as in Go).
# Every implementation-specific branch reports a tag through tag(); FAULT lets a caller
# plant a deliberate fault (negative controls).

M64 = (1 << 64) - 1
TAGS = None          # set() while recording
FAULT = set()        # e.g. {'knuth_no_addback'}
WINDOWS = None       # list while recording Knuth windows (negative control at 64-bit limbs)


def tag(t):
    if TAGS is not None:
        TAGS.add(t)


# ---- math/bits -------------------------------------------------------------------------
def mul64(x, y):
    p = x * y
    return p >> 64, p & M64          # hi, lo


def add64(x, y, c):
    s = x + y + c
    return s & M64, s >> 64


def sub64(x, y, b):
    d = x - y - b
    return d & M64, (1 if d < 0 else 0)


def div64(hi, lo, y):
    assert y > hi, "bits.Div64 would panic"
    n = (hi << 64) | lo
    return n // y, n % y


def div32(hi, lo, y):
    assert y > hi, "bits.Div32 would panic"
    n = (hi << 32) | lo
    return n // y, n % y


def lz64(x):
    return 64 - x.bit_length()


def shl(x, n):                       # Go: uint64 << n, n >= 64 gives 0
    return (x << n) & M64 if n < 64 else 0


def shr(x, n):                       # Go: uint64 >> n, n >= 64 gives 0
    return x >> n if n < 64 else 0


# ---- conversions -----------------------------------------------------------------------
def to_limbs(v):
    return [(v >> (64 * i)) & M64 for i in range(4)]


def to_int(z):
    return z[0] | (z[1] << 64) | (z[2] << 128) | (z[3] << 192)


# ---- predicates (uint256.go:892-1021) -----------------------------------------------------
def is_zero(z):
    return (z[0] | z[1] | z[2] | z[3]) == 0


def is_uint64(z):
    return (z[1] | z[2] | z[3]) == 0


def lt(z, x):
    _, c = sub64(z[0], x[0], 0)
    _, c = sub64(z[1], x[1], c)
    _, c = sub64(z[2], x[2], c)
    _, c = sub64(z[3], x[3], c)
    return c != 0


def gt(z, x):
    return lt(x, z)


def eq(z, x):
    return z[0] == x[0] and z[1] == x[1] and z[2] == x[2] and z[3] == x[3]


def sign(z):
    if is_zero(z):
        return 0
    if z[3] < 0x8000000000000000:
        return 1
    return -1


def slt(z, x):
    zs, xs = sign(z), sign(x)
    if zs >= 0 and xs < 0:
        return False
    if zs < 0 and xs >= 0:
        return True
    return lt(z, x)


def sgt(z, x):
    zs, xs = sign(z), sign(x)
    if zs >= 0 and xs < 0:
        return True
    if zs < 0 and xs >= 0:
        return False
    return gt(z, x)


def lt_uint64(z, n):
    return z[0] < n and (z[1] | z[2] | z[3]) == 0


def gt_uint64(z, n):
    return z[0] > n or (z[1] | z[2] | z[3]) != 0


def cmp(z, x):                        # [124] used by Mod
    d0, c = sub64(z[0], x[0], 0)
    d1, c = sub64(z[1], x[1], c)
    d2, c = sub64(z[2], x[2], c)
    d3, c = sub64(z[3], x[3], c)
    if c == 1:
        return -1
    if d0 | d1 | d2 | d3 == 0:
        return 0
    return 1


# ---- add / sub / neg / bitwise ------------------------------------------------------------
def add(x, y):
    z = [0] * 4
    z[0], c = add64(x[0], y[0], 0)
    z[1], c = add64(x[1], y[1], c)
    z[2], c = add64(x[2], y[2], c)
    z[3], _ = add64(x[3], y[3], c)
    return z


def sub(x, y):
    z = [0] * 4
    z[0], c = sub64(x[0], y[0], 0)
    z[1], c = sub64(x[1], y[1], c)
    z[2], c = sub64(x[2], y[2], c)
    z[3], _ = sub64(x[3], y[3], c)
    return z


def neg(x):
    return sub([0, 0, 0, 0], x)


def not_(x):
    return [x[0] ^ M64, x[1] ^ M64, x[2] ^ M64, x[3] ^ M64]


# ---- multiplication (uint256.go:340-405) --------------------------------------------------
def umul_step(z, x, y, carry):
    hi, lo = mul64(x, y)
    lo, c = add64(lo, carry, 0)
    if c:
        tag('umulStep.carry1')
    hi, _ = add64(hi, 0, c)
    lo, c = add64(lo, z, 0)
    if c:
        tag('umulStep.carry2')
    hi, _ = add64(hi, 0, c)
    return hi, lo


def umul_hop(z, x, y):
    hi, lo = mul64(x, y)
    lo, c = add64(lo, z, 0)
    if c:
        tag('umulHop.carry')
    hi, _ = add64(hi, 0, c)
    return hi, lo


def umul(x, y):                        # uint256.go:358 (identical arithmetic in [124]:342)
    res = [0] * 8
    carry, res[0] = mul64(x[0], y[0])
    carry, res1 = umul_hop(carry, x[1], y[0])
    carry, res2 = umul_hop(carry, x[2], y[0])
    carry4, res3 = umul_hop(carry, x[3], y[0])

    carry, res[1] = umul_hop(res1, x[0], y[1])
    carry, res2 = umul_step(res2, x[1], y[1], carry)
    carry, res3 = umul_step(res3, x[2], y[1], carry)
    carry5, res4 = umul_step(carry4, x[3], y[1], carry)

    carry, res[2] = umul_hop(res2, x[0], y[2])
    carry, res3 = umul_step(res3, x[1], y[2], carry)
    carry, res4 = umul_step(res4, x[2], y[2], carry)
    carry6, res5 = umul_step(carry5, x[3], y[2], carry)

    carry, res[3] = umul_hop(res3, x[0], y[3])
    carry, res[4] = umul_step(res4, x[1], y[3], carry)
    carry, res[5] = umul_step(res5, x[2], y[3], carry)
    res[7], res[6] = umul_step(carry6, x[3], y[3], carry)
    return res


def mul(x, y, ver):
    z = [0] * 4
    if ver == 'v132':                  # uint256.go:386
        x0, x1, x2, x3 = x
        y0, y1, y2, y3 = y
        carry0, z[0] = mul64(x0, y0)
        carry0, res1 = umul_hop(carry0, x1, y0)
        carry0, res2 = umul_hop(carry0, x2, y0)
        carry1, z[1] = umul_hop(res1, x0, y1)
        carry1, res2 = umul_step(res2, x1, y1, carry1)
        carry2, z[2] = umul_hop(res2, x0, y2)
        z[3] = (x3 * y0 + x2 * y1 + x0 * y3 + x1 * y2 + carry0 + carry1 + (0 if 'mul_drop_carry2' in FAULT else carry2)) & M64
        if carry0:
            tag('Mul.carry0')
        if carry1:
            tag('Mul.carry1')
        if carry2:
            tag('Mul.carry2')
        return z
    # [124]:373
    carry, z[0] = mul64(x[0], y[0])
    carry, res1 = umul_hop(carry, x[1], y[0])
    carry, res2 = umul_hop(carry, x[2], y[0])
    res3 = (x[3] * y[0] + carry) & M64
    if carry:
        tag('Mul.carry0')
    carry, z[1] = umul_hop(res1, x[0], y[1])
    carry, res2 = umul_step(res2, x[1], y[1], carry)
    res3 = (res3 + x[2] * y[1] + carry) & M64
    if carry:
        tag('Mul.carry1')
    carry, z[2] = umul_hop(res2, x[0], y[2])
    res3 = (res3 + x[1] * y[2] + carry) & M64
    if carry:
        tag('Mul.carry2')
    z[3] = (res3 + x[0] * y[3]) & M64
    return z


# ---- division (div.go, uint256.go:443-581) -------------------------------------------------
def reciprocal2by1(d):
    r, _ = div64(d ^ M64, M64, d)
    return r


def udivrem2by1(uh, ul, d, reciprocal):
    qh, ql = mul64(reciprocal, uh)
    ql, carry = add64(ql, ul, 0)
    qh, _ = add64(qh, uh, carry)
    qh = (qh + 1) & M64
    r = (ul - qh * d) & M64
    if r > ql:
        tag('2by1.fix_down')
        if '2by1_no_fix_down' not in FAULT:
            qh = (qh - 1) & M64
            r = (r + d) & M64
    else:
        tag('2by1.no_fix_down')
    if r >= d:
        tag('2by1.fix_up')
        if '2by1_no_fix_up' not in FAULT:
            qh = (qh + 1) & M64
            r = (r - d) & M64
    return qh, r


def add_to(x, off, y):
    carry = 0
    for i in range(len(y)):
        x[off + i], carry = add64(x[off + i], y[i], carry)
    return carry


def sub_mul_to(x, off, y, multiplier):
    borrow = 0
    for i in range(len(y)):
        s, carry1 = sub64(x[off + i], borrow, 0)
        ph, pl = mul64(y[i], multiplier)
        t, carry2 = sub64(s, pl, 0)
        x[off + i] = t
        borrow = (ph + carry1 + carry2) & M64
        if carry1 and carry2:
            tag('subMulTo.both_borrows')
    return borrow


def udivrem_by1(quot, u, d):
    reciprocal = reciprocal2by1(d)
    rem = u[len(u) - 1]
    for j in range(len(u) - 2, -1, -1):
        quot[j], rem = udivrem2by1(rem, u[j], d, reciprocal)
    return rem


def udivrem_knuth(quot, u, d):
    n = len(d)
    dh = d[n - 1]
    dl = d[n - 2]
    reciprocal = reciprocal2by1(dh)
    for j in range(len(u) - n - 1, -1, -1):
        u2 = u[j + n]
        u1 = u[j + n - 1]
        u0 = u[j + n - 2]
        if u2 >= dh:
            tag('knuth%d.overflow_qhat_max' % n)
            qhat = M64
            if 'knuth_overflow_qhat_minus1' in FAULT:
                qhat = M64 - 1
        else:
            qhat, rhat = udivrem2by1(u2, u1, dh, reciprocal)
            ph, pl = mul64(qhat, dl)
            if ph > rhat or (ph == rhat and pl > u0):
                tag('knuth%d.qhat_dec' % n)
                if 'knuth_no_qhat_dec' not in FAULT:
                    qhat = (qhat - 1) & M64
            else:
                tag('knuth%d.qhat_keep' % n)
        if WINDOWS is not None:
            WINDOWS.append((list(d), list(u[j:j + n + 1])))        # (normalised divisor, window before multiply-subtract)
        borrow = sub_mul_to(u, j, d, qhat)
        u[j + n] = (u2 - borrow) & M64
        if u2 < borrow:
            tag('knuth%d.add_back' % n)
            if 'knuth_no_addback' not in FAULT:
                qhat = (qhat - 1) & M64
                u[j + n] = (u[j + n] + add_to(u, j, d)) & M64
        else:
            tag('knuth%d.no_add_back' % n)
        quot[j] = qhat


def udivrem(quot, u, d, want_rem=True):
    """quot: list to fill; u: list of limbs (4 or 8); d: 4-limb Int. returns rem (4 limbs) or None"""
    dlen = 0
    for i in range(3, -1, -1):
        if d[i] != 0:
            dlen = i + 1
            break
    shift = lz64(d[dlen - 1])
    tag('udivrem.dLen%d' % dlen)
    tag('udivrem.shift_zero' if shift == 0 else ('udivrem.shift_63' if shift == 63 else 'udivrem.shift_mid'))
    dn = [0] * dlen
    for i in range(dlen - 1, 0, -1):
        dn[i] = shl(d[i], shift) | shr(d[i - 1], 64 - shift)
    dn[0] = shl(d[0], shift)

    ulen = 0
    for i in range(len(u) - 1, -1, -1):
        if u[i] != 0:
            ulen = i + 1
            break
    tag('udivrem.uLen%d' % ulen)
    rem = [0, 0, 0, 0]
    if ulen < dlen:
        tag('udivrem.u_shorter')
        for i in range(min(4, len(u))):
            rem[i] = u[i]
        return rem if want_rem else None

    un = [0] * (ulen + 1)
    un[ulen] = shr(u[ulen - 1], 64 - shift)
    for i in range(ulen - 1, 0, -1):
        un[i] = shl(u[i], shift) | shr(u[i - 1], 64 - shift)
    un[0] = shl(u[0], shift)

    if dlen == 1:
        r = udivrem_by1(quot, un, dn[0])
        rem[0] = shr(r, shift)
        return rem if want_rem else None

    udivrem_knuth(quot, un, dn)
    for i in range(dlen - 1):
        rem[i] = shr(un[i], shift) | shl(un[i + 1], 64 - shift)
    rem[dlen - 1] = shr(un[dlen - 1], shift)
    return rem if want_rem else None


def div(x, y, ver):                    # uint256.go:583 / [124]:568 (same)
    if is_zero(y) or gt(y, x):
        tag('Div.zero_or_y_gt_x')
        return [0, 0, 0, 0]
    if eq(x, y):
        tag('Div.equal')
        return [1, 0, 0, 0]
    if is_uint64(x):
        tag('Div.uint64')
        return [x[0] // y[0], 0, 0, 0]
    tag('Div.udivrem')
    quot = [0, 0, 0, 0]
    udivrem(quot, list(x), y, want_rem=False)
    return quot


def mod(x, y, ver):
    if ver == 'v132':                  # uint256.go:605
        if is_zero(y) or eq(x, y):
            tag('Mod.zero_or_equal')
            return [0, 0, 0, 0]
        if lt(x, y):
            tag('Mod.x_lt_y')
            return list(x)
    else:                              # [124]:590
        if is_zero(x) or is_zero(y):
            tag('Mod.zero_or_equal')
            return [0, 0, 0, 0]
        c = cmp(x, y)
        if c == -1:
            tag('Mod.x_lt_y')
            return list(x)
        if c == 0:
            tag('Mod.zero_or_equal')
            return [0, 0, 0, 0]
    if is_uint64(x):
        tag('Mod.uint64')
        return [x[0] % y[0], 0, 0, 0]
    tag('Mod.udivrem')
    quot = [0, 0, 0, 0]
    return udivrem(quot, list(x), y)


def sdiv(n, d, ver):                   # uint256.go:789
    if sign(n) > 0:
        if sign(d) > 0:
            tag('SDiv.pos_pos')
            return div(n, d, ver)
        tag('SDiv.pos_nonpos')
        return neg(div(n, neg(d), ver))
    if sign(d) < 0:
        tag('SDiv.nonpos_neg')
        return div(neg(n), neg(d), ver)
    tag('SDiv.nonpos_nonneg')
    if 'sdiv_floor' in FAULT and not is_zero(d) and not is_zero(mod(neg(n), d, ver)):
        return neg(add(div(neg(n), d, ver), [1, 0, 0, 0]))        # planted: rounds towards minus infinity
    return neg(div(neg(n), d, ver))


def smod(x, y, ver):                   # uint256.go:665
    ys = sign(y)
    xs = sign(x)
    if xs == -1:
        x = neg(x)
    if ys == -1:
        y = neg(y)
    tag('SMod.x%s_y%s' % ('neg' if xs == -1 else 'nonneg', 'neg' if ys == -1 else 'nonneg'))
    z = mod(x, y, ver)
    if 'smod_sign_of_divisor' in FAULT:
        return neg(z) if ys == -1 else z                           # planted: result takes the sign of the divisor
    if xs == -1:
        z = neg(z)
    return z


# ---- Barrett (mod.go) --------------------------------------------------------------------
def reciprocal(m, ver='v132'):
    mu = [0] * 5
    if m[3] == 0:
        return mu
    s = lz64(m[3])
    p = 255 - s
    if (m[0] | m[1] | m[2] | (m[3] & ((m[3] - 1) & M64))) == 0:
        tag('Reciprocal.pow2')
        mu[4] = M64 >> (p & 63)
        mu[3] = mu[2] = mu[1] = mu[0] = M64
        return mu
    tag('Reciprocal.s%s' % ('0' if s == 0 else ('63' if s == 63 else 'mid')))
    y = lsh(m, s, ver)                 # y.Lsh(m, uint(s))
    yh = y[3] >> 32
    if yh == 0x80000000:
        tag('Reciprocal.yh_min')
        r0 = 0xffffffff
    else:
        r0, _ = div32(0x80000000, 0, yh)

    t1 = r0
    t1 = (t1 * t1) & M64
    t1, _ = mul64(t1, y[3])
    r1 = (r0 << 32) & M64
    r1 = (r1 - t1) & M64
    r1 = (r1 * 2) & M64
    if (r1 | ((y[3] << 1) & M64)) == 0:
        tag('Reciprocal.r1_saturate')
        r1 = M64

    a2h, a2l = mul64(r1, r1)
    b2h, _ = mul64(a2l, y[2])
    c2h, c2l = mul64(a2l, y[3])
    d2h, d2l = mul64(a2h, y[2])
    e2h, e2l = mul64(a2h, y[3])
    b2h, c = add64(b2h, c2l, 0)
    e2l, c = add64(e2l, c2h, c)
    e2h, _ = add64(e2h, 0, c)
    _, c = add64(b2h, d2l, 0)
    e2l, c = add64(e2l, d2h, c)
    e2h, _ = add64(e2h, 0, c)
    t2l, b = sub64(0, e2l, 0)
    t2h, _ = sub64(r1, e2h, b)
    r2l, c = add64(t2l, t2l, 0)
    r2h, _ = add64(t2h, t2h, c)
    if (r2h | r2l | ((y[3] << 1) & M64)) == 0:
        tag('Reciprocal.r2_saturate')
        r2h = M64
        r2l = M64

    a3h, a3l = mul64(r2l, r2l)
    b3h, b3l = mul64(r2l, r2h)
    c3h, c3l = mul64(r2h, r2h)
    a3h, c = add64(a3h, b3l, 0)
    c3l, c = add64(c3l, b3h, c)
    c3h, _ = add64(c3h, 0, c)
    a3h, c = add64(a3h, b3l, 0)
    c3l, c = add64(c3l, b3h, c)
    c3h, _ = add64(c3h, 0, c)

    x0, x1, x2, x3 = a3l, a3h, c3l, c3h
    q0, _ = mul64(x2, y[0])
    q1, t0 = mul64(x3, y[0]); q0, c = add64(q0, t0, 0); q1, _ = add64(q1, 0, c)
    t1, _ = mul64(x1, y[1]); q0, c = add64(q0, t1, 0)
    q2, t0 = mul64(x3, y[1]); q1, c = add64(q1, t0, c); q2, _ = add64(q2, 0, c)
    t1, t0 = mul64(x2, y[1]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c); q2, _ = add64(q2, 0, c)
    t1, t0 = mul64(x1, y[2]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c)
    q3, t0 = mul64(x3, y[2]); q2, c = add64(q2, t0, c); q3, _ = add64(q3, 0, c)
    t1, _ = mul64(x0, y[2]); q0, c = add64(q0, t1, 0)
    t1, t0 = mul64(x2, y[2]); q1, c = add64(q1, t0, c); q2, c = add64(q2, t1, c); q3, _ = add64(q3, 0, c)
    t1, t0 = mul64(x1, y[3]); q1, c = add64(q1, t0, 0); q2, c = add64(q2, t1, c)
    q4, t0 = mul64(x3, y[3]); q3, c = add64(q3, t0, c); q4, _ = add64(q4, 0, c)
    t1, t0 = mul64(x0, y[3]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c)
    t1, t0 = mul64(x2, y[3]); q2, c = add64(q2, t0, c); q3, c = add64(q3, t1, c); q4, _ = add64(q4, 0, c)

    _, b = sub64(0, q0, 0)
    _, b = sub64(0, q1, b)
    t3l, b = sub64(0, q2, b)
    t3m, b = sub64(r2l, q3, b)
    t3h, _ = sub64(r2h, q4, b)
    r3l, c = add64(t3l, t3l, 0)
    r3m, c = add64(t3m, t3m, c)
    r3h, _ = add64(t3h, t3h, c)

    a4h, a4l = mul64(r3l, r3l)
    b4h, b4l = mul64(r3l, r3m)
    c4h, c4l = mul64(r3l, r3h)
    d4h, d4l = mul64(r3m, r3m)
    e4h, e4l = mul64(r3m, r3h)
    f4h, f4l = mul64(r3h, r3h)
    b4h, c = add64(b4h, c4l, 0)
    e4l, c = add64(e4l, c4h, c)
    e4h, _ = add64(e4h, 0, c)
    a4h, c = add64(a4h, b4l, 0)
    d4l, c = add64(d4l, b4h, c)
    d4h, c = add64(d4h, e4l, c)
    f4l, c = add64(f4l, e4h, c)
    f4h, _ = add64(f4h, 0, c)
    a4h, c = add64(a4h, b4l, 0)
    d4l, c = add64(d4l, b4h, c)
    d4h, c = add64(d4h, e4l, c)
    f4l, c = add64(f4l, e4h, c)
    f4h, _ = add64(f4h, 0, c)

    x1, x0 = mul64(d4h, y[0])
    x3, x2 = mul64(f4h, y[0])
    t1, t0 = mul64(f4l, y[0]); x1, c = add64(x1, t0, 0); x2, c = add64(x2, t1, c)
    x3, _ = add64(x3, 0, c)
    t1, t0 = mul64(d4h, y[1]); x1, c = add64(x1, t0, 0); x2, c = add64(x2, t1, c)
    x4, t0 = mul64(f4h, y[1]); x3, c = add64(x3, t0, c); x4, _ = add64(x4, 0, c)
    t1, t0 = mul64(d4l, y[1]); x0, c = add64(x0, t0, 0); x1, c = add64(x1, t1, c)
    t1, t0 = mul64(f4l, y[1]); x2, c = add64(x2, t0, c); x3, c = add64(x3, t1, c)
    x4, _ = add64(x4, 0, c)
    t1, t0 = mul64(a4h, y[2]); x0, c = add64(x0, t0, 0); x1, c = add64(x1, t1, c)
    t1, t0 = mul64(d4h, y[2]); x2, c = add64(x2, t0, c); x3, c = add64(x3, t1, c)
    x5, t0 = mul64(f4h, y[2]); x4, c = add64(x4, t0, c); x5, _ = add64(x5, 0, c)
    t1, t0 = mul64(d4l, y[2]); x1, c = add64(x1, t0, 0); x2, c = add64(x2, t1, c)
    t1, t0 = mul64(f4l, y[2]); x3, c = add64(x3, t0, c); x4, c = add64(x4, t1, c)
    x5, _ = add64(x5, 0, c)
    t1, t0 = mul64(a4h, y[3]); x1, c = add64(x1, t0, 0); x2, c = add64(x2, t1, c)
    t1, t0 = mul64(d4h, y[3]); x3, c = add64(x3, t0, c); x4, c = add64(x4, t1, c)
    x6, t0 = mul64(f4h, y[3]); x5, c = add64(x5, t0, c); x6, _ = add64(x6, 0, c)
    t1, t0 = mul64(a4l, y[3]); x0, c = add64(x0, t0, 0); x1, c = add64(x1, t1, c)
    t1, t0 = mul64(d4l, y[3]); x2, c = add64(x2, t0, c); x3, c = add64(x3, t1, c)
    t1, t0 = mul64(f4l, y[3]); x4, c = add64(x4, t0, c); x5, c = add64(x5, t1, c)
    x6, _ = add64(x6, 0, c)

    _, b = sub64(0, x0, 0)
    _, b = sub64(0, x1, b)
    r4l, b = sub64(0, x2, b)
    r4k, b = sub64(0, x3, b)
    r4j, b = sub64(r3l, x4, b)
    r4i, b = sub64(r3m, x5, b)
    r4h, _ = sub64(r3h, x6, b)

    x0, x1, x2, x3, x4 = r4l, r4k, r4j, r4i, r4h
    q1, q0 = mul64(x0, y[0])
    q3, q2 = mul64(x2, y[0])
    q5, q4 = mul64(x4, y[0])
    t1, t0 = mul64(x1, y[0]); q1, c = add64(q1, t0, 0); q2, c = add64(q2, t1, c)
    t1, t0 = mul64(x3, y[0]); q3, c = add64(q3, t0, c); q4, c = add64(q4, t1, c); q5, _ = add64(q5, 0, c)
    t1, t0 = mul64(x0, y[1]); q1, c = add64(q1, t0, 0); q2, c = add64(q2, t1, c)
    t1, t0 = mul64(x2, y[1]); q3, c = add64(q3, t0, c); q4, c = add64(q4, t1, c)
    q6, t0 = mul64(x4, y[1]); q5, c = add64(q5, t0, c); q6, _ = add64(q6, 0, c)
    t1, t0 = mul64(x1, y[1]); q2, c = add64(q2, t0, 0); q3, c = add64(q3, t1, c)
    t1, t0 = mul64(x3, y[1]); q4, c = add64(q4, t0, c); q5, c = add64(q5, t1, c); q6, _ = add64(q6, 0, c)
    t1, t0 = mul64(x0, y[2]); q2, c = add64(q2, t0, 0); q3, c = add64(q3, t1, c)
    t1, t0 = mul64(x2, y[2]); q4, c = add64(q4, t0, c); q5, c = add64(q5, t1, c)
    q7, t0 = mul64(x4, y[2]); q6, c = add64(q6, t0, c); q7, _ = add64(q7, 0, c)
    t1, t0 = mul64(x1, y[2]); q3, c = add64(q3, t0, 0); q4, c = add64(q4, t1, c)
    t1, t0 = mul64(x3, y[2]); q5, c = add64(q5, t0, c); q6, c = add64(q6, t1, c); q7, _ = add64(q7, 0, c)
    t1, t0 = mul64(x0, y[3]); q3, c = add64(q3, t0, 0); q4, c = add64(q4, t1, c)
    t1, t0 = mul64(x2, y[3]); q5, c = add64(q5, t0, c); q6, c = add64(q6, t1, c)
    q8, t0 = mul64(x4, y[3]); q7, c = add64(q7, t0, c); q8, _ = add64(q8, 0, c)
    t1, t0 = mul64(x1, y[3]); q4, c = add64(q4, t0, 0); q5, c = add64(q5, t1, c)
    t1, t0 = mul64(x3, y[3]); q6, c = add64(q6, t0, c); q7, c = add64(q7, t1, c); q8, _ = add64(q8, 0, c)

    _, b = sub64(0, q0, 0)
    _, b = sub64(0, q1, b)
    _, b = sub64(0, q2, b)
    _, b = sub64(0, q3, b)
    _, b = sub64(0, q4, b)
    _, b = sub64(0, q5, b)
    _, b = sub64(0, q6, b)
    _, b = sub64(0, q7, b)
    _, b = sub64(1 << 62, q8, b)

    x0, t = sub64(r4l, 1, 0)
    x1, t = sub64(r4k, 0, t)
    x2, t = sub64(r4j, 0, t)
    x3, t = sub64(r4i, 0, t)
    x4, _ = sub64(r4h, 0, t)
    if b != 0:
        tag('Reciprocal.final_decrement')
        if 'recip_no_final_decrement' not in FAULT:
            r4h, r4i, r4j, r4k, r4l = x4, x3, x2, x1, x0
    else:
        tag('Reciprocal.no_final_decrement')

    p = (p & 63) - 1
    x0, c = add64(r4l, r4l, 0)
    x1, c = add64(r4k, r4k, c)
    x2, c = add64(r4j, r4j, c)
    x3, c = add64(r4i, r4i, c)
    x4, _ = add64(r4h, r4h, c)
    if p < 0:
        tag('Reciprocal.p_neg_double')
        r4h, r4i, r4j, r4k, r4l = x4, x3, x2, x1, x0
        p = 0
    r = p
    l = 64 - r
    x0 = shr(r4l, r) | shl(r4k, l)
    x1 = shr(r4k, r) | shl(r4j, l)
    x2 = shr(r4j, r) | shl(r4i, l)
    x3 = shr(r4i, r) | shl(r4h, l)
    x4 = shr(r4h, r)
    if p > 0:
        tag('Reciprocal.p_pos_shift')
        r4h, r4i, r4j, r4k, r4l = x4, x3, x2, x1, x0
    return [r4l, r4k, r4j, r4i, r4h]


def reduce4(x, m, mu):
    x0, x1, x2, x3, x4 = x[3], x[4], x[5], x[6], x[7]
    q0, _ = mul64(x3, mu[0])
    q1, t0 = mul64(x4, mu[0]); q0, c = add64(q0, t0, 0); q1, _ = add64(q1, 0, c)
    t1, _ = mul64(x2, mu[1]); q0, c = add64(q0, t1, 0)
    q2, t0 = mul64(x4, mu[1]); q1, c = add64(q1, t0, c); q2, _ = add64(q2, 0, c)
    t1, t0 = mul64(x3, mu[1]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c); q2, _ = add64(q2, 0, c)
    t1, t0 = mul64(x2, mu[2]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c)
    q3, t0 = mul64(x4, mu[2]); q2, c = add64(q2, t0, c); q3, _ = add64(q3, 0, c)
    t1, _ = mul64(x1, mu[2]); q0, c = add64(q0, t1, 0)
    t1, t0 = mul64(x3, mu[2]); q1, c = add64(q1, t0, c); q2, c = add64(q2, t1, c); q3, _ = add64(q3, 0, c)
    t1, _ = mul64(x0, mu[3]); q0, c = add64(q0, t1, 0)
    t1, t0 = mul64(x2, mu[3]); q1, c = add64(q1, t0, c); q2, c = add64(q2, t1, c)
    q4, t0 = mul64(x4, mu[3]); q3, c = add64(q3, t0, c); q4, _ = add64(q4, 0, c)
    t1, t0 = mul64(x1, mu[3]); q0, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c)
    t1, t0 = mul64(x3, mu[3]); q2, c = add64(q2, t0, c); q3, c = add64(q3, t1, c); q4, _ = add64(q4, 0, c)
    t1, t0 = mul64(x0, mu[4]); _, c = add64(q0, t0, 0); q1, c = add64(q1, t1, c)
    t1, t0 = mul64(x2, mu[4]); q2, c = add64(q2, t0, c); q3, c = add64(q3, t1, c)
    q5, t0 = mul64(x4, mu[4]); q4, c = add64(q4, t0, c); q5, _ = add64(q5, 0, c)
    t1, t0 = mul64(x1, mu[4]); q1, c = add64(q1, t0, 0); q2, c = add64(q2, t1, c)
    t1, t0 = mul64(x3, mu[4]); q3, c = add64(q3, t0, c); q4, c = add64(q4, t1, c); q5, _ = add64(q5, 0, c)

    q0, q1, q2, q3, q4 = q1, q2, q3, q4, q5

    x0, x1, x2, x3, x4 = x[0], x[1], x[2], x[3], x[4]

    r4, r3 = mul64(q0, m[3])
    _, t0 = mul64(q1, m[3]); r4, _ = add64(r4, t0, 0)
    t1, r2 = mul64(q0, m[2]); r3, c = add64(r3, t1, 0)
    _, t0 = mul64(q2, m[2]); r4, _ = add64(r4, t0, c)
    t1, t0 = mul64(q1, m[2]); r3, c = add64(r3, t0, 0); r4, _ = add64(r4, t1, c)
    t1, r1 = mul64(q0, m[1]); r2, c = add64(r2, t1, 0)
    t1, t0 = mul64(q2, m[1]); r3, c = add64(r3, t0, c); r4, _ = add64(r4, t1, c)
    t1, t0 = mul64(q1, m[1]); r2, c = add64(r2, t0, 0); r3, c = add64(r3, t1, c)
    _, t0 = mul64(q3, m[1]); r4, _ = add64(r4, t0, c)
    t1, r0 = mul64(q0, m[0]); r1, c = add64(r1, t1, 0)
    t1, t0 = mul64(q2, m[0]); r2, c = add64(r2, t0, c); r3, c = add64(r3, t1, c)
    _, t0 = mul64(q4, m[0]); r4, _ = add64(r4, t0, c)
    t1, t0 = mul64(q1, m[0]); r1, c = add64(r1, t0, 0); r2, c = add64(r2, t1, c)
    t1, t0 = mul64(q3, m[0]); r3, c = add64(r3, t0, c); r4, _ = add64(r4, t1, c)

    r0, b = sub64(x0, r0, 0)
    r1, b = sub64(x1, r1, b)
    r2, b = sub64(x2, r2, b)
    r3, b = sub64(x3, r3, b)
    r4, b = sub64(x4, r4, b)
    if b != 0:
        tag('reduce4.negative_add_m')
        if 'reduce4_no_add_m' not in FAULT:
            r0, c = add64(r0, m[0], 0)
            r1, c = add64(r1, m[1], c)
            r2, c = add64(r2, m[2], c)
            r3, c = add64(r3, m[3], c)
            r4, _ = add64(r4, 0, c)
    nsub = 0
    while True:
        q0, b = sub64(r0, m[0], 0)
        q1, b = sub64(r1, m[1], b)
        q2, b = sub64(r2, m[2], b)
        q3, b = sub64(r3, m[3], b)
        q4, b = sub64(r4, 0, b)
        if b != 0:
            break
        if 'reduce4_max_one_sub' in FAULT and nsub >= 1:
            break
        if 'reduce4_max_zero_sub' in FAULT:
            break
        r4, r3, r2, r1, r0 = q4, q3, q2, q1, q0
        nsub += 1
        assert nsub < 64, "reduce4 loop runaway"
    tag('reduce4.final_sub_x%d' % nsub)
    return [r0, r1, r2, r3]


def mulmod(x, y, m, ver, mu=None):
    """mu=None: MulMod (uint256.go:720). mu given: MulModWithReciprocal (uint256.go:688, bor memo path)."""
    if is_zero(x) or is_zero(y) or is_zero(m):
        tag('MulMod.zero_operand')
        return [0, 0, 0, 0]
    p = umul(x, y)
    if m[3] != 0:
        tag('MulMod.reduce4')
        if mu is None:
            mu = reciprocal(m, ver)
        return reduce4(p, m, mu)
    pl = p[0:4]
    ph = p[4:8]
    if is_zero(ph):
        tag('MulMod.product_fits_Mod')
        return mod(pl, m, ver)
    tag('MulMod.udivrem512')
    quot = [0] * 8
    return udivrem(quot, list(p), m)


# ---- shifts ------------------------------------------------------------------------------
def lsh(x, n, ver):
    z = [0] * 4
    if ver == 'v132':                  # uint256.go:1042
        if n == 0:
            tag('Lsh.n0')
            return list(x)
        if n >= 192:
            tag('Lsh.ge192')
            z = [0, 0, 0, x[0]]
            n -= 192
            z[3] = shl(z[3], n)
            return z
        if n >= 128:
            tag('Lsh.ge128')
            z = [0, 0, x[0], x[1]]
            n -= 128
            z[3] = shl(z[3], n) | shr(z[2], 64 - n)
            z[2] = shl(z[2], n)
            return z
        if n >= 64:
            tag('Lsh.ge64')
            z = [0, x[0], x[1], x[2]]
            n -= 64
            z[3] = shl(z[3], n) | shr(z[2], 64 - n)
            z[2] = shl(z[2], n) | shr(z[1], 64 - n)
            z[1] = shl(z[1], n)
            return z
        tag('Lsh.lt64')
        z = list(x)
        z[3] = shl(z[3], n) | shr(z[2], 64 - n)
        z[2] = shl(z[2], n) | shr(z[1], 64 - n)
        z[1] = shl(z[1], n) | shr(z[0], 64 - n)
        z[0] = shl(z[0], n)
        return z
    # [124]:1008
    if n & 0x3f == 0:
        tag('Lsh.mult64_%s' % (n if n in (0, 64, 128, 192) else 'other'))
        if n == 0:
            return list(x)
        if n == 64:
            return [0, x[0], x[1], x[2]]
        if n == 128:
            return [0, 0, x[0], x[1]]
        if n == 192:
            return [0, 0, 0, x[0]]
        return [0, 0, 0, 0]
    a = b = 0
    stage = 0
    if n > 192:
        if n > 256:
            return [0, 0, 0, 0]
        tag('Lsh.gt192')
        z = [0, 0, 0, x[0]]
        n -= 192
        stage = 3
    elif n > 128:
        tag('Lsh.gt128')
        z = [0, 0, x[0], x[1]]
        n -= 128
        stage = 2
    elif n > 64:
        tag('Lsh.gt64')
        z = [0, x[0], x[1], x[2]]
        n -= 64
        stage = 1
    else:
        tag('Lsh.lt64')
        z = list(x)
    if stage <= 0:
        a = shr(z[0], 64 - n)
        z[0] = shl(z[0], n)
    if stage <= 1:
        b = shr(z[1], 64 - n)
        z[1] = shl(z[1], n) | a
    if stage <= 2:
        a = shr(z[2], 64 - n)
        z[2] = shl(z[2], n) | b
    z[3] = shl(z[3], n) | a
    return z


def rsh(x, n, ver):
    z = [0] * 4
    if ver == 'v132':                  # uint256.go:1075
        if n == 0:
            tag('Rsh.n0')
            return list(x)
        if n >= 192:
            tag('Rsh.ge192')
            z = [x[3], 0, 0, 0]
            n -= 192
            z[0] = shr(z[0], n)
            return z
        if n >= 128:
            tag('Rsh.ge128')
            z = [x[2], x[3], 0, 0]
            n -= 128
            z[0] = shr(z[0], n) | shl(z[1], 64 - n)
            z[1] = shr(z[1], n)
            return z
        if n >= 64:
            tag('Rsh.ge64')
            z = [x[1], x[2], x[3], 0]
            n -= 64
            z[0] = shr(z[0], n) | shl(z[1], 64 - n)
            z[1] = shr(z[1], n) | shl(z[2], 64 - n)
            z[2] = shr(z[2], n)
            return z
        tag('Rsh.lt64')
        z = list(x)
        z[0] = shr(z[0], n) | shl(z[1], 64 - n)
        z[1] = shr(z[1], n) | shl(z[2], 64 - n)
        z[2] = shr(z[2], n) | shl(z[3], 64 - n)
        z[3] = shr(z[3], n)
        return z
    # [124]:1067
    if n & 0x3f == 0:
        tag('Rsh.mult64_%s' % (n if n in (0, 64, 128, 192) else 'other'))
        if n == 0:
            return list(x)
        if n == 64:
            return [x[1], x[2], x[3], 0]
        if n == 128:
            return [x[2], x[3], 0, 0]
        if n == 192:
            return [x[3], 0, 0, 0]
        return [0, 0, 0, 0]
    a = b = 0
    stage = 0
    if n > 192:
        if n > 256:
            return [0, 0, 0, 0]
        tag('Rsh.gt192')
        z = [x[3], 0, 0, 0]
        n -= 192
        stage = 3
    elif n > 128:
        tag('Rsh.gt128')
        z = [x[2], x[3], 0, 0]
        n -= 128
        stage = 2
    elif n > 64:
        tag('Rsh.gt64')
        z = [x[1], x[2], x[3], 0]
        n -= 64
        stage = 1
    else:
        tag('Rsh.lt64')
        z = list(x)
    if stage <= 0:
        a = shl(z[3], 64 - n)
        z[3] = shr(z[3], n)
    if stage <= 1:
        b = shl(z[2], 64 - n)
        z[2] = shr(z[2], n) | a
    if stage <= 2:
        a = shl(z[1], 64 - n)
        z[1] = shr(z[1], n) | b
    z[0] = shr(z[0], n) | a
    return z


def srsh(x, n, ver):
    if not (x[3] >> 63) & 1:
        tag('SRsh.positive_uses_Rsh')
        return rsh(x, n, ver)
    if 'srsh_logical' in FAULT:
        return rsh(x, n, ver)                                      # planted: no sign fill
    if ver == 'v132':                  # uint256.go:1110
        a = shl(M64, 64 - n % 64)
        if n == 0:
            tag('SRsh.n0')
            return list(x)
        if n >= 256:
            tag('SRsh.ge256')
            return [M64] * 4
        if n >= 192:
            tag('SRsh.ge192')
            z = [x[3], M64, M64, M64]
            n -= 192
            z[0] = shr(z[0], n) | a
            return z
        if n >= 128:
            tag('SRsh.ge128')
            z = [x[2], x[3], M64, M64]
            n -= 128
            z[0] = shr(z[0], n) | shl(z[1], 64 - n)
            z[1] = shr(z[1], n) | a
            return z
        if n >= 64:
            tag('SRsh.ge64')
            z = [x[1], x[2], x[3], M64]
            n -= 64
            z[0] = shr(z[0], n) | shl(z[1], 64 - n)
            z[1] = shr(z[1], n) | shl(z[2], 64 - n)
            z[2] = shr(z[2], n) | a
            return z
        tag('SRsh.lt64')
        z = list(x)
        z[0] = shr(z[0], n) | shl(z[1], 64 - n)
        z[1] = shr(z[1], n) | shl(z[2], 64 - n)
        z[2] = shr(z[2], n) | shl(z[3], 64 - n)
        z[3] = shr(z[3], n) | a
        return z
    # [124]:1128
    if n % 64 == 0:
        tag('SRsh.mult64_%s' % (n if n in (0, 64, 128, 192) else 'other'))
        if n == 0:
            return list(x)
        if n == 64:
            return [x[1], x[2], x[3], M64]
        if n == 128:
            return [x[2], x[3], M64, M64]
        if n == 192:
            return [x[3], M64, M64, M64]
        return [M64] * 4
    a = shl(M64, 64 - n % 64)
    stage = 0
    if n > 192:
        if n > 256:
            return [M64] * 4
        tag('SRsh.gt192')
        z = [x[3], M64, M64, M64]
        n -= 192
        stage = 3
    elif n > 128:
        tag('SRsh.gt128')
        z = [x[2], x[3], M64, M64]
        n -= 128
        stage = 2
    elif n > 64:
        tag('SRsh.gt64')
        z = [x[1], x[2], x[3], M64]
        n -= 64
        stage = 1
    else:
        tag('SRsh.lt64')
        z = list(x)
    if stage <= 0:
        z[3], a = shr(z[3], n) | a, shl(z[3], 64 - n)
    if stage <= 1:
        z[2], a = shr(z[2], n) | a, shl(z[2], 64 - n)
    if stage <= 2:
        z[1], a = shr(z[1], n) | a, shl(z[1], 64 - n)
    z[0] = shr(z[0], n) | a
    return z


# ---- Byte / ExtendSign ---------------------------------------------------------------------
def byte(z, n, ver):
    """z.Byte(n): byte n (big-endian index) of z"""
    index, overflow = n[0], (n[1] | n[2] | n[3]) != 0
    if overflow or index >= 32:
        tag('Byte.index_ge32')
        return [0, 0, 0, 0]
    tag('Byte.limb%d' % (3 - index // 8))
    number = z[4 - 1 - index // 8]
    offset = (index & 0x7) << 3
    if 'byte_reversed' in FAULT:
        return [(number >> offset) & 0xff, 0, 0, 0]               # planted: little-endian byte order inside the limb
    if ver == 'v132':                  # uint256.go:1187
        return [(number >> (56 - offset)) & 0xff, 0, 0, 0]
    return [(number & (0xff00000000000000 >> offset)) >> (56 - offset), 0, 0, 0]   # [124]:1223


def extend_sign(x, byte_num, ver):
    if ver == 'v132':                  # uint256.go:1260
        if gt_uint64(byte_num, 30):
            tag('ExtendSign.index_gt30')
            return list(x)
        e = byte_num[0]
        z = list(x)
        sign_word_index = e >> 3
        sign_byte_index = e & 7
        sign_word = z[sign_word_index]
        sign_byte_offset = sign_byte_index << 3
        sign_byte = sign_word >> sign_byte_offset
        sb = sign_byte & 0xff
        sext_byte = (sb | (M64 ^ 0xff)) if sb & 0x80 else sb       # uint64(int64(int8(signByte)))
        sext = shl(sext_byte, sign_byte_offset)
        sign_mask = shl(M64, sign_byte_offset)
        value = sign_word & (sign_mask ^ M64)
        z[sign_word_index] = sext | value
        sign_ex = M64 if sext_byte >> 63 else 0                    # uint64(int64(sextByte) >> 8)
        tag('ExtendSign.word%d_%s' % (sign_word_index, 'neg' if sign_ex else 'pos'))
        if 'extend_no_high_fill' in FAULT:
            return z                                               # planted: upper limbs left untouched
        if sign_word_index == 2:
            z[3] = sign_ex
        elif sign_word_index == 1:
            z[3] = z[2] = sign_ex
        elif sign_word_index == 0:
            z[3] = z[2] = z[1] = sign_ex
        return z
    # [124]:1289
    if gt_uint64(byte_num, 31):
        tag('ExtendSign.index_gt31')
        return list(x)
    bit = byte_num[0] * 8 + 7
    mask = lsh([1, 0, 0, 0], bit, ver)
    mask = sub(mask, [1, 0, 0, 0])                                  # SubUint64(mask, 1)
    if (x[bit // 64] >> (bit % 64)) & 1:
        tag('ExtendSign.bit%s_neg' % ('255' if bit == 255 else 'lt255'))
        nm = [mask[i] ^ M64 for i in range(4)]
        return [x[i] | nm[i] for i in range(4)]
    tag('ExtendSign.bit%s_pos' % ('255' if bit == 255 else 'lt255'))
    return [x[i] & mask[i] for i in range(4)]
