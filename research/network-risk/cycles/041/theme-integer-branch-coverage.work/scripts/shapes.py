"""Operand tuples that the code in src/ can hand to MUL, MULMOD, DIV, MOD, SDIV and SMOD, built from pool level
parameters (liquidity L < 2^128, sqrt price P in [MIN_SQRT_PRICE, MAX_SQRT_PRICE), amounts, fee), one generator per
source site. Each tuple carries the src line that executes it. The generators follow the text of the libraries:
  A1  SqrtPriceMath.sol:42-47   mulDivRoundingUp(L<<96, P, L<<96 + amount*P)      (amount*P and the sum do not overflow)
  A2  SqrtPriceMath.sol:55-71   mulDivRoundingUp(L<<96, P, L<<96 - amount*P)      (L<<96 > amount*P)
  A0  SqrtPriceMath.sol:52      divRoundingUp(L<<96, (L<<96)/P + amount)
  B   SqrtPriceMath.sol:94-105  (amount<<96)/L and divRoundingUp, or mulDiv[RoundingUp](amount, 2^96, L) above 160 bits
  C   SqrtPriceMath.sol:208-209 mulDiv[RoundingUp](L<<96, PB-PA, PB), then / PA or divRoundingUp(., PA)
  D   SqrtPriceMath.sol:250-252 mulDiv(L, |PA-PB|, 2^96) and mulmod(L, |PA-PB|, 2^96)
  E   SwapMath.sol:65, :74, :104 mulDiv(x, 1e6-fee, 1e6), mulDivRoundingUp(amountIn, fee, 1e6-fee)
  F   Position.sol:94-96        mulDiv(feeGrowthDelta, L, 2^128)
  G   Pool.sol:405, :474, :477  div(mul(amount, 2^128), L)   (UnsafeMath.simpleMulDiv)
  H   TickMath.sol              div(not(0), price), and SDIV/SMOD of a tick by a tick spacing (TickBitmap.sol)
mulDiv(a, b, d) is expanded to the opcodes FullMath.sol runs: MUL(a,b) at :21, MULMOD(a,b,2^256-1) at :24, then
DIV(prod0,d) at :35 when the high half is zero, else MULMOD(a,b,d) at :48 and the three divisions by a power of two
at :62, :67 and :73; mulDivRoundingUp adds MULMOD(a,b,d) at :112. A call whose require at :30 fails stops there."""
import random
M = (1 << 256) - 1
MIN_P, MAX_P = 4295128739, 1461446703485210103287273052203988822378723970342
Q96, Q128 = 1 << 96, 1 << 128
LIMB = [0, 1, 2, 3, (1 << 32) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, (1 << 63) + 1, (1 << 64) - 2, (1 << 64) - 1]

def word(rnd, bits):
    """a value below 2^bits whose 64 bit limbs are drawn from edge limbs and random limbs"""
    mode = rnd.random()
    if mode < 0.25: v = rnd.getrandbits(bits)
    elif mode < 0.4: v = rnd.getrandbits(rnd.randrange(1, bits + 1))
    else:
        v = 0
        for k in range((bits + 63) // 64):
            r = rnd.random()
            limb = rnd.choice(LIMB) if r < 0.6 else (rnd.getrandbits(64) if r < 0.85 else rnd.getrandbits(rnd.randrange(1, 65)))
            v |= limb << (64 * k)
        v &= (1 << bits) - 1
    if rnd.random() < 0.15: v = (v + rnd.choice((-2, -1, 1, 2))) & ((1 << bits) - 1)
    return v
def price(rnd):
    r = rnd.random()
    if r < 0.1: return rnd.choice((MIN_P, MIN_P + 1, MAX_P - 1, MAX_P - 2, Q96, Q96 - 1, Q96 + 1, 1 << 128, (1 << 128) - 1, (1 << 159), (1 << 160) - (1 << 97)))
    p = word(rnd, 160) if r < 0.7 else rnd.randrange(MIN_P, MAX_P)
    return min(max(p, MIN_P), MAX_P - 1)
def liq(rnd):
    return max(1, word(rnd, 128))

def muldiv(a, b, d, up, src):
    out = [('MUL', a, b, 0, 'FullMath.sol:21 ' + src), ('MULMOD', a, b, M, 'FullMath.sol:24 ' + src)]
    prod = a * b; p0, p1 = prod & M, prod >> 256
    if not d > p1: return out, None
    if p1 == 0:
        out.append(('DIV', p0, d, 0, 'FullMath.sol:35 ' + src))
    else:
        out.append(('MULMOD', a, b, d, 'FullMath.sol:48 ' + src))
        rem = prod % d; twos = (-d) & d & M
        out += [('DIV', d, twos, 0, 'FullMath.sol:62 ' + src), ('DIV', (p0 - rem) & M, twos, 0, 'FullMath.sol:67 ' + src), ('DIV', (0 - twos) & M, twos, 0, 'FullMath.sol:73 ' + src)]
    res = prod // d
    if up:
        out.append(('MULMOD', a, b, d, 'FullMath.sol:112 ' + src))
        if prod % d: res += 1
    return out, res
def divup(x, y, src):
    return [('DIV', x, y, 0, 'UnsafeMath.sol:14 ' + src), ('MOD', x, y, 0, 'UnsafeMath.sol:14 ' + src)]

def A1(L, P, amount):
    n1 = L << 96; prod = amount * P
    if amount == 0 or prod > M or n1 + prod > M: return A0(L, P, amount)
    return muldiv(n1, P, n1 + prod, True, 'SqrtPriceMath.sol:47')[0]
def A0(L, P, amount):
    n1 = L << 96; q = n1 // P; out = [('DIV', n1, P, 0, 'SqrtPriceMath.sol:52')]
    if q + amount > M or q + amount == 0: return out
    return out + divup(n1, q + amount, 'SqrtPriceMath.sol:52')
def A2(L, P, amount):
    n1 = L << 96; prod = amount * P
    if amount == 0 or prod > M or not n1 > prod: return []
    return [('DIV', prod, amount, 0, 'SqrtPriceMath.sol:62')] + muldiv(n1, P, n1 - prod, True, 'SqrtPriceMath.sol:71')[0]
def B(L, amount, up):
    if amount < (1 << 160):
        x = amount << 96
        return divup(x, L, 'SqrtPriceMath.sol:104') if up else [('DIV', x, L, 0, 'SqrtPriceMath.sol:96')]
    return muldiv(amount, Q96, L, up, 'SqrtPriceMath.sol:105' if up else 'SqrtPriceMath.sol:97')[0]
def C(L, PA, PB, up):
    if PA > PB: PA, PB = PB, PA
    if PA == 0 or PA == PB: return []
    ops, r = muldiv(L << 96, PB - PA, PB, up, 'SqrtPriceMath.sol:208' if up else 'SqrtPriceMath.sol:209')
    if r is None: return ops
    return ops + (divup(r, PA, 'SqrtPriceMath.sol:208') if up else [('DIV', r, PA, 0, 'SqrtPriceMath.sol:209')])
def D(L, PA, PB):
    diff = abs(PA - PB)
    return muldiv(L, diff, Q96, False, 'SqrtPriceMath.sol:250')[0] + [('MULMOD', L, diff, Q96, 'SqrtPriceMath.sol:252')]
def E(x, fee, amount_in):
    out = muldiv(x, 10 ** 6 - fee, 10 ** 6, False, 'SwapMath.sol:65')[0]
    if fee < 10 ** 6: out += muldiv(amount_in, fee, 10 ** 6 - fee, True, 'SwapMath.sol:74 and :104')[0]
    return out
def F(g, L):
    return muldiv(g, L, Q128, False, 'Position.sol:94-96')[0]
def G(amount, L):
    return [('MUL', amount, Q128, 0, 'UnsafeMath.sol:26 from Pool.sol:405, :474, :477'), ('DIV', (amount * Q128) & M, L, 0, 'UnsafeMath.sol:26 from Pool.sol:405, :474, :477')]
def H(rnd):
    r = word(rnd, 136) or 1; t = rnd.randrange(-887272, 887273); sp = rnd.choice((1, 2, 10, 60, 200, 16383, 32767))
    return [('DIV', M, r, 0, 'TickMath.sol div(not(0), price)'), ('SDIV', t & M, sp, 0, 'TickBitmap.sol compress'), ('SMOD', t & M, sp, 0, 'TickBitmap.sol compress')]

def sample(rnd):
    """one random draw of pool parameters, expanded over every site"""
    L, P, P2 = liq(rnd), price(rnd), price(rnd); out = []
    k = rnd.random()
    n1 = L << 96
    if k < 0.3: amount = word(rnd, 255)
    elif k < 0.55: amount = max(1, ((1 << 256) - n1) // P - rnd.getrandbits(rnd.choice((0, 1, 8, 64))))      # sum near 2^256
    elif k < 0.8: amount = max(1, n1 // P - rnd.getrandbits(rnd.choice((0, 1, 8, 64, 100))))                  # difference small
    else: amount = word(rnd, rnd.choice((64, 96, 128, 160, 192)))
    out += A1(L, P, amount) + A2(L, P, amount) + A0(L, P, word(rnd, 255))
    amt = word(rnd, rnd.choice((128, 160, 161, 200, 255)))
    out += B(L, amt, True) + B(L, amt, False) + C(L, P, P2, True) + C(L, P, P2, False) + D(L, P, P2)
    fee = rnd.choice((0, 1, 100, 500, 3000, 10000, 999999, 10 ** 6, rnd.randrange(0, 10 ** 6 + 1)))
    out += E(word(rnd, 255), fee, word(rnd, rnd.choice((128, 200, 255)))) + F(word(rnd, 256), L) + G(word(rnd, 127), L) + H(rnd)
    return out
