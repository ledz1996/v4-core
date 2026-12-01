"""Model of FullMath.mulDiv and mulDivRoundingUp written from src/libraries/FullMath.sol:14-116 with a single wrong word
injected at one of the three MULMOD instructions. Plain Python integers; shares no code with the validator or pyevm.py.
site 22892: mm at FullMath.sol:24; site 22921: remainder at FullMath.sol:48; site 23678: mulmod at FullMath.sol:112."""
M = (1 << 256) - 1
W = 1 << 256
def apply_kind(kind, x):
    if kind == 0: return x ^ 1
    if kind == 1: return x ^ (1 << 255)
    if kind == 2: return (x + 1) & M
    if kind == 3: return (x - 1) & M
    if kind == 4: return 0
    return M
def mul_div(a, b, d, site=None, kind=None, invert_rule=False):
    """Returns ('ok', result) or ('revert', None). FullMath.sol:14-102."""
    prod0 = (a * b) & M                                     # :21
    mm = (a * b) % M                                        # :24
    if site == 22892: mm = apply_kind(kind, mm)
    prod1 = (mm - prod0 - (1 if mm < prod0 else 0)) & M     # :25
    if not d > prod1: return ('revert', None)               # :30
    if prod1 == 0: return ('ok', prod0 // d)                # :33-37
    rem = (a * b) % d                                       # :48
    if site == 22921: rem = apply_kind(kind, rem)
    prod1 = (prod1 - (1 if rem > prod0 else 0)) & M         # :52
    prod0 = (prod0 - rem) & M                               # :53
    twos = ((0 - d) & M) & d                                # :59
    d //= twos                                              # :62
    prod0 //= twos                                          # :67
    twos = ((((0 - twos) & M) // twos) + 1) & M             # :73
    if invert_rule and twos == 0: twos = 1                  # planted fault of the harness check, never used for results
    prod0 |= (prod1 * twos) & M                             # :75
    inv = ((3 * d) ^ 2) & M                                 # :82
    for _ in range(6): inv = (inv * ((2 - d * inv) & M)) & M  # :86-91
    return ('ok', (prod0 * inv) & M)                        # :99
def mul_div_up(a, b, d, site=None, kind=None, invert_rule=False):
    """FullMath.sol:109-116."""
    r = mul_div(a, b, d, site, kind, invert_rule)           # :111
    if r[0] != 'ok': return r
    m = (a * b) % d                                         # :112
    if site == 23678: m = apply_kind(kind, m)
    res = r[1]
    if m != 0:
        res = (res + 1) & M                                 # :113
        if not res > 0: return ('revert', None)
    return ('ok', res)
if __name__ == '__main__':
    import random
    rnd = random.Random(41)
    n = 0
    for _ in range(200000):
        sa, sb, sd = rnd.choice([64, 128, 160, 200, 256]), rnd.choice([64, 128, 160, 200, 256]), rnd.choice([64, 128, 160, 256])
        a, b, d = rnd.getrandbits(sa), rnd.getrandbits(sb), rnd.getrandbits(sd) | rnd.getrandbits(1)
        if d == 0: continue
        r = mul_div(a, b, d); ru = mul_div_up(a, b, d)
        q = a * b // d
        if q >= W: assert r == ('revert', None); continue
        assert r == ('ok', q), (a, b, d)
        qu = -(-a * b // d)
        assert ru == (('ok', qu) if qu < W else ('revert', None))
        n += 1
    print('model equals floor and ceiling division on', n, 'random cases')
