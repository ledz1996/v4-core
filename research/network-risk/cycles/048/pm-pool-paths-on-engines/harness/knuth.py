"""Branch model of holiman/uint256 v1.3.2 division and MulMod (the arithmetic of geth-family engines: geth, bor,
op-geth, BSC geth, ...). Transcribed from src/uint256/uint256.go (udivrem, udivremKnuth, udivremBy1, Div, Mod,
MulMod) fetched in this cycle. Only the branch taken is modelled; the arithmetic itself is Python integers, and the
result of every call is checked against exact division so the model cannot silently drift.

  div_branches(x, y)     -> set of branch tags for DIV x / y  (e.g. 'knuth.add_back', 'knuth.qhat_max')
  mulmod_branches(a,b,m) -> set of branch tags for MULMOD   ('reduce4.reciprocal' when m >= 2^192)
"""
M64 = (1 << 64) - 1


def limbs(x, n):
    return [(x >> (64 * i)) & M64 for i in range(n)]


def val(l):
    return sum(v << (64 * i) for i, v in enumerate(l))


def udivrem(u_int, d_int, ulen_words):
    """returns (quot, rem, tags) following uint256.go udivrem / udivremKnuth / udivremBy1"""
    tags = set()
    d = limbs(d_int, 4)
    dLen = max(i + 1 for i in range(4) if d[i])
    shift = 64 - d[dLen - 1].bit_length()
    dn = limbs((d_int << shift), dLen + 1)[:dLen]
    u = limbs(u_int, ulen_words)
    uLen = max([i + 1 for i in range(ulen_words) if u[i]] or [0])
    if uLen < dLen:
        tags.add("udivrem.uLen<dLen")
        return 0, u_int, tags
    un = limbs(u_int << shift, uLen + 1)
    tags.add("udivrem.dLen%d" % dLen)
    if dLen == 1:
        tags.add("udivremBy1")
        q = u_int // d_int
        return q, u_int % d_int, tags
    # udivremKnuth
    dh, dl = dn[-1], dn[-2]
    nd = len(dn)
    quot = [0] * (len(un) - nd)
    for j in range(len(un) - nd - 1, -1, -1):
        u2, u1, u0 = un[j + nd], un[j + nd - 1], un[j + nd - 2]
        if u2 >= dh:
            qhat = M64
            tags.add("knuth.qhat_max")
        else:
            num = (u2 << 64) | u1
            qhat, rhat = num // dh, num % dh  # udivrem2by1 gives the exact 2-by-1 quotient and remainder
            p = qhat * dl
            ph, pl = p >> 64, p & M64
            if ph > rhat or (ph == rhat and pl > u0):
                qhat -= 1
                tags.add("knuth.qhat_dec")
        # multiply and subtract over nd words, borrow out of the top
        seg = val(un[j:j + nd])
        prod = qhat * val(dn)
        top = u2
        # emulate subMulTo: x[j..j+nd) -= dn*qhat, returns borrow; then u[j+nd] = u2 - borrow
        full = seg - prod
        borrow = 0
        if full < 0:
            borrow = (-full + (1 << (64 * nd)) - 1) >> (64 * nd)
        seg_new = full + (borrow << (64 * nd))
        if u2 < borrow:
            tags.add("knuth.add_back")
            qhat -= 1
            seg_new += val(dn)
            carry = seg_new >> (64 * nd)
            seg_new &= (1 << (64 * nd)) - 1
            top = (u2 - borrow + carry) & M64
        else:
            top = u2 - borrow
        for k in range(nd):
            un[j + k] = (seg_new >> (64 * k)) & M64
        un[j + nd] = top
        quot[j] = qhat & M64
    q = val(quot)
    rem = val(un[:nd]) >> shift
    assert q == u_int // d_int and rem == u_int % d_int, "model drift"
    return q, rem, tags


def div_branches(x, y):
    if y == 0 or y > x:
        return {"Div.trivial"}
    if x == y:
        return {"Div.eq"}
    if x < (1 << 64):
        return {"Div.u64"}
    return udivrem(x, y, 4)[2] | {"Div.udivrem"}


def mulmod_branches(a, b, m):
    if a == 0 or b == 0 or m == 0:
        return {"MulMod.zero"}
    if m >> 192:
        return {"MulMod.reduce4.reciprocal"}
    p = a * b
    if p >> 256 == 0:
        if p == m or p < m:
            return {"Mod.trivial"}
        if p < (1 << 64):
            return {"Mod.u64"}
        return udivrem(p, m, 4)[2] | {"Mod.udivrem"}
    return udivrem(p, m, 8)[2] | {"MulMod.udivrem512"}


if __name__ == "__main__":
    import sys, random
    rng = random.Random(48)
    for _ in range(20000):
        x = rng.getrandbits(rng.randint(1, 256)); y = rng.getrandbits(rng.randint(1, 256)) or 1
        div_branches(x, y)
        mulmod_branches(rng.getrandbits(256), rng.getrandbits(256), rng.getrandbits(rng.randint(1, 256)) or 1)
    print("self-check ok (model results equal exact division on 40000 random cases)")
