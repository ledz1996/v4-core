"""Line-by-line python port of the ruint routines reached by the EVM handlers DIV, MOD, SDIV, SMOD, MUL, MULMOD,
SHL, SHR, SAR, BYTE, SIGNEXTEND in revm-interpreter 35/37/42/43 and evm2 66687c1 / 7c9f3b6.

Sources (engine-map/src): ruint-1.18.0@95594bdc3b8a, ruint-1.19.0@e617c1d30af1, ruint-1.20.0@0fccc1071272,
ruint-1.20.1@8a2420359147 (generation "A": algorithms/div identical up to renames, checked with diff) and
ruint-1.21.1@be3f8050d63d (generation "B": new fast paths).  Limbs are python ints kept < 2**64, u128 values
kept < 2**128; every wrapping operation is explicit.  Each implementation branch records a tag in TRACE.
"""
M64 = (1 << 64) - 1
M128 = (1 << 128) - 1
TRACE = set()


def tag(t):
    TRACE.add(t)


def lz64(x):
    return 64 - x.bit_length()


def join(hi, lo):
    return (hi << 64) | lo


def split(dw):
    return dw & M64, dw >> 64


def low(dw):
    return dw & M64


def high(dw):
    return dw >> 64


# ------------------------------------------------------------------ algorithms/add.rs, mul.rs
def borrowing_sub(lhs, rhs, borrow):
    r = lhs - rhs - (1 if borrow else 0)
    return r & M64, r < 0


def carrying_add_n(lhs, lo, n, rhs, carry):
    """lhs[lo:lo+n] += rhs[0:n]; returns carry"""
    for i in range(n):
        t = lhs[lo + i] + rhs[i] + (1 if carry else 0)
        lhs[lo + i] = t & M64
        carry = t >> 64 != 0
    return carry


def submul_nx1(lhs, lo, n, a, b):
    """lhs[lo:lo+n] -= a[0:n]*b ; returns borrow limb"""
    carry = 0
    borrow = False
    for i in range(n):
        t = a[i] * b + carry
        limb, carry = t & M64, t >> 64
        lhs[lo + i], borrow = borrowing_sub(lhs[lo + i], limb, borrow)
    return (1 if borrow else 0) + carry


def addmul_nx1(lhs, lo, n, a, b):
    carry = 0
    for i in range(n):
        t = a[i] * b + carry + lhs[lo + i]
        lhs[lo + i], carry = t & M64, t >> 64
    return carry


def add_nx1(lhs, lo, n, a):
    if a == 0:
        return 0
    for i in range(n):
        t = lhs[lo + i] + a
        lhs[lo + i], a = t & M64, t >> 64
        if a == 0:
            return 0
    return a


def addmul(lhs, a, b):
    """algorithms/mul.rs addmul: lhs += a*b, returns overflow. lhs is a python list (mutated)."""
    lo = 0
    n = len(lhs)
    a = list(a)
    b = list(b)
    while a and a[0] == 0:
        a = a[1:]
        if n > 0:
            lo += 1
            n -= 1
    while a and a[-1] == 0:
        a = a[:-1]
    if not a:
        tag("addmul:a_zero")
        return False
    while b and b[0] == 0:
        b = b[1:]
        if n > 0:
            lo += 1
            n -= 1
    while b and b[-1] == 0:
        b = b[:-1]
    if not b:
        tag("addmul:b_zero")
        return False
    if n == 0:
        return True
    if len(b) > len(a):
        a, b = b, a
    overflow = False
    for bj in b:
        if n >= len(a):
            carry = addmul_nx1(lhs, lo, len(a), a, bj)
            carry = add_nx1(lhs, lo + len(a), n - len(a), carry)
            overflow |= carry != 0
        else:
            overflow = True
            if n == 0:
                break
            addmul_nx1(lhs, lo, n, a[:n], bj)
        lo += 1
        n -= 1
    return overflow


def addmul_n_small(a, b):
    n = 4
    lhs = [0] * n
    for j in range(n):
        carry = 0
        end = n - j - 1
        for i in range(end):
            t = a[i] * b[j] + carry + lhs[j + i]
            lhs[j + i], carry = t & M64, t >> 64
        lhs[j + end] = (a[end] * b[j] + lhs[j + end] + carry) & M64
    return lhs


def wrapping_mul(a, b):
    """Uint::wrapping_mul for LIMBS=4: addmul_n -> addmul_n_small (n=4 <= 8) in 1.18.0 .. 1.21.1"""
    tag("mul:addmul_n_small")
    return addmul_n_small(a, b)


# ------------------------------------------------------------------ algorithms/div/reciprocal.rs
_TABLE = [2045, 2037, 2029, 2021, 2013, 2005, 1998, 1990, 1983, 1975, 1968, 1960, 1953, 1946, 1938,
          1931, 1924, 1917, 1910, 1903, 1896, 1889, 1883, 1876, 1869, 1863, 1856, 1849, 1843, 1836,
          1830, 1824, 1817, 1811, 1805, 1799, 1792, 1786, 1780, 1774, 1768, 1762, 1756, 1750, 1745,
          1739, 1733, 1727, 1722, 1716, 1710, 1705, 1699, 1694, 1688, 1683, 1677, 1672, 1667, 1661,
          1656, 1651, 1646, 1641, 1636, 1630, 1625, 1620, 1615, 1610, 1605, 1600, 1596, 1591, 1586,
          1581, 1576, 1572, 1567, 1562, 1558, 1553, 1548, 1544, 1539, 1535, 1530, 1526, 1521, 1517,
          1513, 1508, 1504, 1500, 1495, 1491, 1487, 1483, 1478, 1474, 1470, 1466, 1462, 1458, 1454,
          1450, 1446, 1442, 1438, 1434, 1430, 1426, 1422, 1418, 1414, 1411, 1407, 1403, 1399, 1396,
          1392, 1388, 1384, 1381, 1377, 1374, 1370, 1366, 1363, 1359, 1356, 1352, 1349, 1345, 1342,
          1338, 1335, 1332, 1328, 1325, 1322, 1318, 1315, 1312, 1308, 1305, 1302, 1299, 1295, 1292,
          1289, 1286, 1283, 1280, 1276, 1273, 1270, 1267, 1264, 1261, 1258, 1255, 1252, 1249, 1246,
          1243, 1240, 1237, 1234, 1231, 1228, 1226, 1223, 1220, 1217, 1214, 1211, 1209, 1206, 1203,
          1200, 1197, 1195, 1192, 1189, 1187, 1184, 1181, 1179, 1176, 1173, 1171, 1168, 1165, 1163,
          1160, 1158, 1155, 1153, 1150, 1148, 1145, 1143, 1140, 1138, 1135, 1133, 1130, 1128, 1125,
          1123, 1121, 1118, 1116, 1113, 1111, 1109, 1106, 1104, 1102, 1099, 1097, 1095, 1092, 1090,
          1088, 1086, 1083, 1081, 1079, 1077, 1074, 1072, 1070, 1068, 1066, 1064, 1061, 1059, 1057,
          1055, 1053, 1051, 1049, 1047, 1044, 1042, 1040, 1038, 1036, 1034, 1032, 1030, 1028, 1026,
          1024]


def reciprocal_mg10(d, gen):
    w = lambda x: x & M64
    d0 = d & 1
    d9 = d >> 55
    d40 = w(1 + (d >> 24))
    d63 = w(d + 1) >> 1
    v0 = _TABLE[d9 - 256]
    v1 = w(w(v0 << 11) - (w(v0 * v0 * d40) >> 40) - 1)
    v2 = w(w(v1 << 13) + (w(v1 * w((1 << 60) - w(v1 * d40))) >> 47))
    e = w((w(v2 >> 1) & w(0 - d0)) - w(v2 * d63))
    v3 = w(((v2 * e) >> 64 >> 1) + w(v2 << 31))
    if gen == "A":
        # v4 = v3 - muladd_hi(v3, d, d) - d
        v4 = w(v3 - ((v3 * d + d) >> 64) - d)
    else:
        lo, hi = split(v3 * d)
        carry = 1 if lo + d > M64 else 0
        v4 = w(v3 - hi - carry - d)
    return v4


def reciprocal(d, gen, x86):
    assert d >> 63
    if gen == "B" and x86:
        tag("reciprocal:x86_div")
        # div_2x1_x86_64(!d, u64::MAX, d).0
        return (join(d ^ M64, M64) // d) & M64
    tag("reciprocal:mg10")
    return reciprocal_mg10(d, gen)


def reciprocal_2(d, gen, x86):
    assert d >> 127
    d_low, d_high = split(d)
    v = reciprocal(d_high, gen, x86)
    p = (d_high * v) & M64
    p2 = p + d_low
    overflow = p2 > M64
    p = p2 & M64
    if overflow:
        tag("reciprocal_2:ovf1")
        v = (v - 1) & M64
        if p >= d_high:
            tag("reciprocal_2:ovf1_twice")
            v = (v - 1) & M64
            p = (p - d_high) & M64
        p = (p - d_high) & M64
    t0, t1 = split(v * d_low)
    p2 = p + t1
    overflow = p2 > M64
    p = p2 & M64
    if overflow:
        tag("reciprocal_2:ovf2")
        v = (v - 1) & M64
        if join(p, t0) >= d:
            tag("reciprocal_2:ovf2_twice")
            v = (v - 1) & M64
    return v


# ------------------------------------------------------------------ algorithms/div/small.rs
def div_2x1_mg10(u, d, v):
    q = (u + (u >> 64) * v) & M128
    q0 = q & M64
    q1 = ((q >> 64) + 1) & M64
    r = ((u & M64) - q1 * d) & M64
    if r > q0:
        tag("div_2x1:dec")
        q1 = (q1 - 1) & M64
        r = (r + d) & M64
    if r >= d:
        tag("div_2x1:inc")
        q1 = (q1 + 1) & M64
        r = (r - d) & M64
    return q1, r


def div_3x2_mg10(u21, u0, d, v):
    q = (high(u21) * v + u21) & M128
    r1 = (low(u21) - high(q) * high(d)) & M64
    t = low(d) * high(q)
    r = (join(r1, u0) - t - d) & M128
    q1 = (high(q) + 1) & M64
    if high(r) >= low(q):
        tag("div_3x2:dec")
        q1 = (q1 - 1) & M64
        r = (r + d) & M128
    if r >= d:
        tag("div_3x2:inc")
        q1 = (q1 + 1) & M64
        r = (r - d) & M128
    return q1, r


def div_nx1_normalized(u, d, gen, x86):
    v = reciprocal(d, gen, x86)
    r = 0
    for i in range(len(u) - 1, -1, -1):
        q, r = div_2x1_mg10(join(r, u[i]), d, v)
        u[i] = q
    return r


def div_nx1(limbs, divisor, gen, x86):
    if gen == "B" and x86:
        n = len(limbs)
        if limbs[n - 1] < divisor:
            tag("div_nx1:x86_top_lt")
            remainder = limbs[n - 1]
            limbs[n - 1] = 0
            n -= 1
        else:
            tag("div_nx1:x86_top_ge")
            remainder = 0
        for i in range(n - 1, -1, -1):
            num = join(remainder, limbs[i])
            limbs[i], remainder = num // divisor, num % divisor
            assert limbs[i] <= M64
        return remainder
    shift = lz64(divisor)
    if shift == 0:
        tag("div_nx1:normalized")
        return div_nx1_normalized(limbs, divisor, gen, x86)
    tag("div_nx1:shift")
    divisor = (divisor << shift) & M64
    rec = reciprocal(divisor, gen, x86)
    n = len(limbs)
    last = limbs[n - 1]
    remainder = last >> (64 - shift)
    if gen == "B" and n > 1 and last < (divisor >> shift):
        tag("div_nx1:B_skip_top")
        remainder = ((last << shift) & M64) | (limbs[n - 2] >> (64 - shift))
        limbs[n - 1] = 0
        n -= 1
    for i in range(n - 1, 0, -1):
        uu = ((limbs[i] << shift) & M64) | (limbs[i - 1] >> (64 - shift))
        q, r = div_2x1_mg10(join(remainder, uu), divisor, rec)
        limbs[i] = q
        remainder = r
    first = limbs[0]
    q, remainder = div_2x1_mg10(join(remainder, (first << shift) & M64), divisor, rec)
    limbs[0] = q
    return remainder >> shift


def div_nx2_normalized(u, d, gen, x86):
    v = reciprocal_2(d, gen, x86)
    n = len(u)
    if gen == "B":
        remainder = u[n - 1]
        u[n - 1] = 0
        rng = range(n - 2, -1, -1)
    else:
        remainder = 0
        rng = range(n - 1, -1, -1)
    for i in rng:
        q, r = div_3x2_mg10(remainder, u[i], d, v)
        u[i] = q
        remainder = r
    return remainder


def div_nx2(limbs, divisor, gen, x86):
    shift = lz64(high(divisor))
    if shift == 0:
        tag("div_nx2:normalized")
        return div_nx2_normalized(limbs, divisor, gen, x86)
    tag("div_nx2:shift")
    divisor = (divisor << shift) & M128
    rec = reciprocal_2(divisor, gen, x86)
    n = len(limbs)
    last = limbs[n - 1]
    if gen == "B":
        remainder = join(last >> (64 - shift), ((last << shift) & M64) | (limbs[n - 2] >> (64 - shift)))
        limbs[n - 1] = 0
        rng = range(n - 2, 0, -1)
    else:
        remainder = last >> (64 - shift)
        rng = range(n - 1, 0, -1)
    for i in rng:
        uu = ((limbs[i] << shift) & M64) | (limbs[i - 1] >> (64 - shift))
        q, r = div_3x2_mg10(remainder, uu, divisor, rec)
        limbs[i] = q
        remainder = r
    first = limbs[0]
    q, remainder = div_3x2_mg10(remainder, (first << shift) & M64, divisor, rec)
    limbs[0] = q
    return remainder >> shift


# ------------------------------------------------------------------ algorithms/div/knuth.rs
def div_nxm_normalized(numerator, divisor, gen, x86):
    """numerator: list (len > len(divisor)), divisor normalised. In place: remainder in numerator[:n], quotient above."""
    n = len(divisor)
    m = len(numerator) - n - 1
    d = join(divisor[n - 1], divisor[n - 2])
    v = reciprocal_2(d, gen, x86)
    for j in range(m, -1, -1):
        n21 = join(numerator[j + n], numerator[j + n - 1])
        n0 = numerator[j + n - 2]
        assert n21 <= d, "COU violated: n21 > d"
        if n21 == d:
            tag("nxm_norm:overflow_q_max")
            q = M64
            submul_nx1(numerator, j, n, divisor, q)
            numerator[j + n] = q
            continue
        q, r = div_3x2_mg10(n21, n0, d, v)
        borrow = submul_nx1(numerator, j, n - 2, divisor[:n - 2], q)
        r2 = r - borrow
        bflag = r2 < 0
        r2 &= M128
        numerator[j + n - 2] = low(r2)
        numerator[j + n - 1] = high(r2)
        if bflag:
            tag("nxm_norm:add_back")
            q = (q - 1) & M64
            carrying_add_n(numerator, j, n, divisor, False)
        numerator[j + n] = q


def rem_nxm_spare_limb(numerator, divisor, gen, x86):
    """1.21.1 only. numerator has a zero top limb; remainder is written to divisor."""
    ln = len(numerator)
    n = len(divisor)
    shift = lz64(divisor[n - 1])
    if shift != 0:
        tag("rem_spare:shift")
        for i in range(n - 1, 0, -1):
            divisor[i] = ((divisor[i] << shift) & M64) | (divisor[i - 1] >> (64 - shift))
        divisor[0] = (divisor[0] << shift) & M64
        for i in range(ln - 1, 0, -1):
            numerator[i] = ((numerator[i] << shift) & M64) | (numerator[i - 1] >> (64 - shift))
        numerator[0] = (numerator[0] << shift) & M64
    else:
        tag("rem_spare:noshift")
    skip = ln > n + 1 and numerator[ln - 1] == 0 and \
        join(numerator[ln - 2], numerator[ln - 3]) < join(divisor[n - 1], divisor[n - 2])
    tag("rem_spare:skip" if skip else "rem_spare:noskip")
    sub = numerator[:ln - (1 if skip else 0)]
    div_nxm_normalized(sub, divisor, gen, x86)
    numerator[:len(sub)] = sub
    if shift == 0:
        divisor[:] = numerator[:n]
    else:
        for i in range(n - 1):
            divisor[i] = (numerator[i] >> shift) | ((numerator[i + 1] << (64 - shift)) & M64)
        divisor[n - 1] = numerator[n - 1] >> shift


def div_nxm(numerator, divisor, gen, x86):
    """in place: quotient -> numerator, remainder -> divisor (both trimmed lists)."""
    n = len(divisor)
    m = len(numerator) - n
    d = join(divisor[n - 1], divisor[n - 2])
    shift = lz64(high(d))
    if shift != 0:
        d = ((d << shift) & M128) | (divisor[n - 3] >> (64 - shift))
        tag("nxm:shift")
    else:
        tag("nxm:noshift")
    v = reciprocal_2(d, gen, x86)
    q_high = 0
    for j in range(m, -1, -1):
        n2 = numerator[j + n] if j + n < len(numerator) else 0
        n21 = join(n2, numerator[j + n - 1])
        n0 = numerator[j + n - 2]
        if shift != 0:
            n21_s = ((n21 << shift) & M128) | (n0 >> (64 - shift))
            n0_s = ((n0 << shift) & M64) | (numerator[j + n - 3] >> (64 - shift))
            n21, n0 = n21_s, n0_s
        assert n21 <= d, "COU violated n21 > d"
        if n21 < d:
            q, r = div_3x2_mg10(n21, n0, d, v)
            if q != 0:
                if shift == 0:
                    borrow = submul_nx1(numerator, j, n - 2, divisor[:n - 2], q)
                    r2 = r - borrow
                    bflag = r2 < 0
                    r2 &= M128
                    numerator[j + n - 2] = low(r2)
                    numerator[j + n - 1] = high(r2)
                else:
                    borrow = submul_nx1(numerator, j, n, divisor, q)
                    n2 = numerator[j + n] if j + n < len(numerator) else 0
                    bflag = borrow != n2
                if bflag:
                    tag("nxm:add_back")
                    q = (q - 1) & M64
                    carrying_add_n(numerator, j, n, divisor, False)
            else:
                tag("nxm:q_zero")
        else:
            tag("nxm:overflow_q_max")
            q = M64
            submul_nx1(numerator, j, n, divisor, q)
        if j + n < len(numerator):
            numerator[j + n] = q
        else:
            q_high = q
    divisor[:] = numerator[:n]
    numerator[0:m] = numerator[n:n + m]
    numerator[m] = q_high
    for i in range(m + 1, len(numerator)):
        numerator[i] = 0


# ------------------------------------------------------------------ 1.21.1 div_nxn / div_n1xn
def div_nxn(numerator, divisor, gen, x86):
    n = len(numerator)
    u0, u1 = numerator[n - 2], numerator[n - 1]
    d0, d1 = divisor[n - 2], divisor[n - 1]
    shift = lz64(u1)
    if lz64(d1) - shift < 32:
        tag("nxn:u128_estimate")
        a = high((join(u1, u0) << shift) & M128)
        b = high((join(d1, d0) << shift) & M128)
        q = a // b
    else:
        if n < 3:
            tag("nxn:len2_fallthrough")
            return False
        tag("nxn:3x2_estimate")
        u00 = numerator[n - 3]
        d00 = divisor[n - 3]
        shift = lz64(d1)
        # NOTE: rust `d00 >> (64 - shift)` with shift==0 would be a shift overflow; unreachable here because
        # lz(d1) - lz(u1) >= 32 implies lz(d1) >= 32.
        d = ((join(d1, d0) << shift) & M128) | (d00 >> (64 - shift))
        n21 = ((u1 << shift) & M128) | (u0 >> (64 - shift))
        n0 = ((u0 << shift) & M64) | (u00 >> (64 - shift))
        q = div_3x2_mg10(n21, n0, d, reciprocal_2(d, gen, x86))[0]
    negative = submul_nx1(numerator, 0, n, divisor, q) != 0
    k = 0
    while negative:
        k += 1
        q -= 1
        negative = not carrying_add_n(numerator, 0, n, divisor, False)
    tag("nxn:corrections_%d" % k)
    assert q >= 0
    for i in range(n):
        divisor[i] = numerator[i]
        numerator[i] = 0
    numerator[0] = q
    return True


def div_n1xn(numerator, divisor, gen, x86):
    n = len(divisor)
    u0, u1, u2, u3 = numerator[n - 3], numerator[n - 2], numerator[n - 1], numerator[n]
    d0, d1, d2 = divisor[n - 3], divisor[n - 2], divisor[n - 1]
    shift = lz64(d2)
    top = lambda hi, lo: high((join(hi, lo) << shift) & M128)
    d = join(top(d2, d1), top(d1, d0))
    v = reciprocal_2(d, gen, x86)
    q1, r = div_3x2_mg10(join(top(0, u3), top(u3, u2)), top(u2, u1), d, v)
    q0, _ = div_3x2_mg10(r, top(u1, u0), d, v)
    q = join(q1, q0)
    borrow = submul_nx1(numerator, 0, n, divisor, q0)
    hi = numerator[n] - borrow
    b = hi < 0
    numerator[n] = hi & M64
    negative = b | (submul_nx1(numerator, 1, n, divisor, q1) != 0)
    k = 0
    while negative:
        k += 1
        q = (q - 1) & M128
        carry = carrying_add_n(numerator, 0, n, divisor, False)
        t = numerator[n] + (1 if carry else 0)
        numerator[n] = t & M64
        negative = not (t >> 64)
    tag("n1xn:corrections_%d" % k)
    assert numerator[n] == 0, "n1xn: top limb not zero after correction"
    divisor[:] = numerator[:n]
    for i in range(len(numerator)):
        numerator[i] = 0
    numerator[0], numerator[1] = split(q)


# ------------------------------------------------------------------ algorithms/div/mod.rs div_inlined
def _lt(a, b):
    if len(a) != len(b):
        return len(a) < len(b)
    return int.from_bytes(b"".join(x.to_bytes(8, "little") for x in a), "little") < \
        int.from_bytes(b"".join(x.to_bytes(8, "little") for x in b), "little")


def div_inlined(numerator, divisor, gen, x86):
    """numerator, divisor: full-size limb lists (mutated). quotient -> numerator, remainder -> divisor."""
    dn = len(divisor)
    while dn and divisor[dn - 1] == 0:
        dn -= 1
    if dn == 0:
        raise ZeroDivisionError
    nn = len(numerator)
    while nn and numerator[nn - 1] == 0:
        nn -= 1
    if nn == 0:
        tag("div:num_zero")
        for i in range(dn):
            divisor[i] = 0
        return
    num = numerator[:nn]
    dv = divisor[:dn]
    if _lt(num, dv):
        tag("div:num_lt_div")
        for i in range(dn):
            divisor[i] = num[i] if i < nn else 0
        for i in range(nn):
            numerator[i] = 0
        return
    if gen == "B" and nn == dn and dn > 1:
        if div_nxn(num, dv, gen, x86):
            numerator[:nn] = num
            divisor[:dn] = dv
            return
    if dn == 1:
        d = dv[0]
        if nn == 1:
            tag("div:1x1")
            num[0], dv[0] = num[0] // d, num[0] % d
        else:
            dv[0] = div_nx1(num, d, gen, x86)
    elif dn == 2:
        d = join(dv[1], dv[0])
        dv[0], dv[1] = split(div_nx2(num, d, gen, x86))
    elif gen == "B" and nn == dn + 1:
        div_n1xn(num, dv, gen, x86)
    else:
        div_nxm(num, dv, gen, x86)
    numerator[:nn] = num
    divisor[:dn] = dv


# ------------------------------------------------------------------ Uint<256,4> front ends
def to_limbs(x, n=4):
    return [(x >> (64 * i)) & M64 for i in range(n)]


def from_limbs(l):
    return sum(v << (64 * i) for i, v in enumerate(l))


def div_rem(a, b, gen, x86=True):
    """Uint::div_rem (b != 0). returns (q, r)"""
    num, dv = to_limbs(a), to_limbs(b)
    if gen == "B":
        # div.rs div_rem_inlined
        if a < b:
            tag("divrem:B_lt")
            return 0, a
        if num[1] == 0 and num[2] == 0 and num[3] == 0:
            tag("divrem:B_single_limb")
            return num[0] // dv[0], num[0] % dv[0]
        if b & (b - 1) == 0:
            tag("divrem:B_pow2")
            tz = (b & -b).bit_length() - 1
            return shr(a, tz, "1.21.1"), a & (b - 1)
    div_inlined(num, dv, gen, x86)
    return from_limbs(num), from_limbs(dv)


def mul_mod(a, b, m, gen, x86=True):
    """Uint::mul_mod -> mul_mod_by_ref"""
    if m == 0:
        tag("mulmod:zero_modulus")
        return 0
    al, bl, ml = to_limbs(a), to_limbs(b), to_limbs(m)
    if gen == "B":
        if m == (1 << 256) - 1:
            tag("mulmod:B_modulus_max")
            prod = [0] * 9
            for j in range(4):
                prod[j + 4] = addmul_nx1(prod, j, 4, al, bl[j])
            lo, hi = from_limbs(prod[:4]), from_limbs(prod[4:8])
            ssum = lo + hi
            carry = ssum >> 256
            ssum = (ssum & ((1 << 256) - 1)) + carry
            ssum &= (1 << 256) - 1
            return 0 if ssum == (1 << 256) - 1 else ssum
        if al[3] != 0 and bl[3] != 0 and ml[3] != 0:
            tag("mulmod:B_rem_nxm_spare_limb")
            prod = [0] * 9
            for j in range(4):
                prod[j + 4] = addmul_nx1(prod, j, 4, al, bl[j])
            rem_nxm_spare_limb(prod, ml, gen, x86)
            return from_limbs(ml)
    tag("mulmod:generic")
    product = [0] * 8
    ov = addmul(product, al, bl)
    assert not ov
    div_inlined(product, ml, gen, x86)
    return from_limbs(ml)


# ------------------------------------------------------------------ bits.rs shifts
def shl(x, rhs, ver):
    """Uint << usize for rhs < 256 (the handlers guard rhs >= 256 themselves)"""
    l = to_limbs(x)
    if ver == "1.21.1":
        s = rhs % 64
        v = [[0] * 4 for _ in range(5)]
        for i in range(4):
            lo = l[i - 1] if i > 0 else 0
            v[0][i] = ((join(l[i], lo) << s) & M128) >> 64
            for t in range(3):
                k = 1 << t
                if t < 2:
                    c = (rhs // 64) & k != 0
                    frm = v[t][i - k] if i >= k else 0
                else:
                    c = rhs >= 256
                    frm = 0
                v[t + 1][i] = frm if c else v[t][i]
        return from_limbs(v[3])
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return 0
    r = [0] * 4
    carry = 0
    for i in range(4 - limbs):
        xx = l[i]
        r[i + limbs] = ((xx << bits) & M64) | carry
        carry = (xx >> (64 - bits)) if bits else 0   # 1.18: (x >> (63-bits)) >> 1 ; 1.19+: unbounded_shr(64-bits)
    return from_limbs(r)


def shr(x, rhs, ver, fill=0):
    l = to_limbs(x)
    if ver == "1.21.1":
        s = rhs % 64
        v = [[0] * 4 for _ in range(5)]
        for i in range(3, -1, -1):
            hi = l[i + 1] if i + 1 < 4 else fill
            v[0][i] = (join(hi, l[i]) >> s) & M64
            for t in range(3):
                k = 1 << t
                if t < 2:
                    c = (rhs // 64) & k != 0
                    frm = v[t][i + k] if i + k < 4 else fill
                else:
                    c = rhs >= 256
                    frm = fill
                v[t + 1][i] = frm if c else v[t][i]
        return from_limbs(v[3])
    assert fill == 0
    limbs, bits = rhs // 64, rhs % 64
    if limbs >= 4:
        return 0
    r = [0] * 4
    carry = 0
    for i in range(4 - limbs):
        xx = l[3 - i]
        r[3 - i - limbs] = (xx >> bits) | carry
        carry = ((xx << (64 - bits)) & M64) if bits else 0
    return from_limbs(r)


def arithmetic_shr(x, rhs, ver):
    if ver == "1.21.1":
        top = to_limbs(x)[3]
        fill = M64 if top >> 63 else 0
        return shr(x, rhs, ver, fill)
    sign = x >> 255
    r = shr(x, rhs, ver)
    if sign:
        r |= shl((1 << 256) - 1, max(256 - rhs, 0), ver)
    return r


GEN = {"1.18.0": "A", "1.19.0": "A", "1.20.0": "A", "1.20.1": "A", "1.21.1": "B"}
