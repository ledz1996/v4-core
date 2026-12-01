"""H2, method 1: z3 bit-vector encoding written from the source lines (SwapMath.sol:58-105, SqrtPriceMath.sol:188-254 and
the next-price functions, Pool.sol:344-461, SafeCast.sol). The word returned by getAmount1Delta / getAmount0Delta at a named
call is a free 256 bit variable. Arithmetic is done on 512 bit vectors so mulDiv is exact; every place the source would revert
(SafeCast, checked add, mulDiv overflow, NotEnoughLiquidity, InvalidPriceOrLiquidity, toUint160) is a revert flag.
Concrete inputs (prices, liquidity) are the values all four routes of H1 agree on.
Usage: python3 z3_bounds.py <out.json> [PLANT]   PLANT=1 plants three faults: strict > at SwapMath.sol:69 and :91, and a read-back that compares only the low 128 bits of the fee growth word; PLANT=2 keeps liquidity L after a crossing."""
import sys, json, time
from z3 import BitVec, BitVecVal, If, ULE, ULT, UGE, UGT, UDiv, URem, And, Or, Not, Solver, ZeroExt, Extract, sat, unsat, simplify

PLANT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
N = 512
def C(x): return BitVecVal(x, N)
U256 = C(1 << 256)
Q96 = C(1 << 96)
Q128 = C(1 << 128)
L = 111784961187105461123044393390
P851942 = 249827439116968746553502782595956059949443473610
P884709 = 1285674193525225960931428818329612294805955579966
P0 = 249814948681787730560168832654246943025507189998
MINP, MAXP = 4295128739, 1461446703485210103287273052203988822378723970342
R = (1 << 127) - 1


class Rv:
    def __init__(s): s.flags = []
    def req(s, cond): s.flags.append(Not(cond))  # revert when cond is false
    def any(s): return Or(*s.flags) if s.flags else BitVecVal(0, 1) == 1


def mulDiv(rv, a, b, d):  # FullMath.sol:14-102: floor(a*b/d), reverts when d == 0 or the result needs more than 256 bits
    rv.req(UGT(d, C(0))); q = UDiv(a * b, d); rv.req(ULT(q, U256)); return q
def mulDivUp(rv, a, b, d):
    q = mulDiv(rv, a, b, d); q2 = q + If(URem(a * b, d) != C(0), C(1), C(0)); rv.req(ULT(q2, U256)); return q2
def divUp(x, y): return UDiv(x, y) + If(URem(x, y) != C(0), C(1), C(0))  # UnsafeMath.sol:12-16 (y != 0 here)


def amt1(rv, a, b, liq, up, word=None):  # SqrtPriceMath.sol:234-254
    if word is not None: return word
    num = If(UGE(a, b), a - b, b - a)
    r = mulDiv(rv, liq, num, Q96)
    return r + If(And(URem(liq * num, Q96) != C(0), up), C(1), C(0))


def amt0(rv, a, b, liq, up, word=None):  # SqrtPriceMath.sol:188-211
    if word is not None: return word
    lo = If(UGT(a, b), b, a); hi = If(UGT(a, b), a, b)
    rv.req(lo != C(0))
    n1 = liq * Q96; n2 = hi - lo
    return divUp(mulDivUp(rv, n1, n2, hi), lo) if up else UDiv(mulDiv(rv, n1, n2, hi), lo)


def next_in_1(rv, p, liq, amt):  # getNextSqrtPriceFromInput, oneForZero: SqrtPriceMath.sol:84-93 then toUint160
    rv.req(liq != C(0))
    q = If(ULE(amt, C((1 << 160) - 1)), UDiv(amt * Q96, If(liq == C(0), C(1), liq)), mulDiv(rv, amt, Q96, If(liq == C(0), C(1), liq)))
    r = p + q; rv.req(ULT(r, C(1 << 160))); return r


def next_out_0(rv, p, liq, amt):  # getNextSqrtPriceFromOutput, zeroForOne: SqrtPriceMath.sol:94-115
    rv.req(liq != C(0))
    q = If(ULE(amt, C((1 << 160) - 1)), divUp(amt * Q96, If(liq == C(0), C(1), liq)), mulDivUp(rv, amt, Q96, If(liq == C(0), C(1), liq)))
    rv.req(UGT(p, q)); return p - q


def tight_swap(w1, w2):
    """Swap s3 of the tight sequence: oneForZero, exact input 2^127-1, fee 0, limit MAXP-1. Step 1 runs at liquidity 0 from P0
    to tick 851942 (w1 replaces getAmount1Delta at SwapMath.sol:68 there), step 2 at liquidity L toward tick 884709 (w2 replaces
    the wide call at :68). After a crossing of 884709 liquidity is 0 and no initialized tick lies above it in word 0, so the loop
    runs to the limit with zero amounts (Pool.sol:344-437, TickBitmap.sol:106-119)."""
    rv = Rv(); liq = C(0); rem_abs = C(R)
    # step 1 (liquidity 0): less = mulDiv(R, 1e6, 1e6) = R
    less = mulDiv(rv, rem_abs, C(10**6), C(10**6))
    ain = amt1(rv, C(P0), C(P851942), liq, True, w1)
    hit = UGE(less, ain)
    f = If(hit, mulDivUp(rv, ain, C(0), C(10**6)), C(0))
    rv.req(hit)  # the else arm calls getNextSqrtPriceFromInput with liquidity 0, which reverts (SqrtPriceMath.sol:111-118)
    ain = If(hit, ain, less)
    rv.req(ULT(ain + f, C(1 << 255)))  # toInt256 at Pool.sol:379
    rem_abs = rem_abs - (ain + f)  # amountSpecifiedRemaining += in+fee (negative remaining moves toward 0)
    rv.req(ULE(ain + f, C(R)))  # cannot pass zero: else the next iteration has a positive remaining (exact output) - flagged as revert-equivalent divergence
    liq = C(L)  # cross 851942: liquidityNet +L (Pool.sol:413-428)
    calc = C(0)
    # step 2 (liquidity L), target 884709
    cont = rem_abs != C(0)
    less2 = mulDiv(rv, rem_abs, C(10**6), C(10**6))
    ain2 = amt1(rv, C(P851942), C(P884709), liq, True, w2)
    hit2 = UGT(less2, ain2) if PLANT == 1 else UGE(less2, ain2)
    nxt2 = If(hit2, C(P884709), next_in_1(rv, C(P851942), liq, less2))
    ain2 = If(hit2, ain2, less2)
    f2 = If(hit2, mulDivUp(rv, ain2, C(0), C(10**6)), rem_abs - ain2)
    aout2 = amt0(rv, C(P851942), nxt2, liq, False)
    rv.req(Or(Not(cont), ULT(ain2 + f2, C(1 << 255))))
    rv.req(Or(Not(cont), ULE(ain2 + f2, rem_abs)))
    rem2 = If(cont, rem_abs - (ain2 + f2), rem_abs)
    calc = If(cont, aout2, C(0))
    price = If(cont, nxt2, C(P851942))
    crossed = And(cont, nxt2 == C(P884709))
    liq_final = If(crossed, C(L) if PLANT == 2 else C(0), liq)
    # steps 3+: only when crossed and remaining left; liquidity 0, so amounts are 0 and the price goes to the limit
    price = If(And(crossed, rem2 != C(0)), C(MAXP - 1), price)
    amount1 = C(0) - (C(R) - rem2)  # spec - remaining, negative
    rv.req(ULT(calc, C(1 << 127)))  # toInt128 of calc at Pool.sol:455
    return rv, {'amount0': calc, 'amount1': amount1, 'sqrtPriceX96': price, 'liquidity': liq_final}, {'crossed884709': crossed, 'rem': rem2}


def exact_out(cur, fee, w5, w6):
    """Swap s5: zeroForOne, exact output 1000, limit MINP+1, from price cur at tick 851942. w5 replaces getAmount1Delta at
    SwapMath.sol:89 (amount out to the target, tick 851942), w6 replaces getAmount0Delta at :101 (amount in). After a crossing
    of 851942 liquidity is 0 (liquidityNet +L negated), no initialized tick lies below in word 0 or -1, so the loop runs to the
    limit with zero amounts."""
    rv = Rv(); liq = C(L)
    aout = amt1(rv, C(P851942), cur, liq, False, w5)
    hit = UGT(C(1000), aout) if PLANT == 1 else UGE(C(1000), aout)
    nxt = If(hit, C(P851942), next_out_0(rv, cur, liq, C(1000)))
    aout = If(hit, aout, C(1000))
    ain_true = amt0(rv, nxt, cur, liq, True)
    ain = ain_true if w6 is None else If(hit, ain_true, w6)  # w6 is the word on the path the true run takes (capped arm)
    f = mulDivUp(rv, ain, C(fee), C(10**6 - fee))
    rv.req(ULT(aout, C(1 << 255)))
    rv.req(ULT(ain + f, U256))  # checked add Pool.sol:375
    rv.req(ULT(ain + f, C(1 << 255)))
    rem = C(1000) - aout
    calc = ain + f  # magnitude of the negative amountCalculated
    fg_inc = UDiv(f * Q128, liq)
    crossed = nxt == C(P851942)
    liq_final = If(crossed, C(L) if PLANT == 2 else C(0), liq)
    price = If(And(crossed, rem != C(0)), C(MINP + 1), nxt)
    rv.req(ULE(calc, C(1 << 127)))  # toInt128 of -calc at Pool.sol:459 (allows -2^127)
    rv.req(ULE(aout, C(1000)))  # remaining may not turn negative: aout <= remaining on both arms
    return rv, {'amount0': calc, 'amount1': C(1000) - rem, 'sqrtPriceX96': price, 'liquidity': liq_final}, {'fg0Increment': fg_inc}


def eqd(a, b): return And(*[a[k] == b[k] for k in a])


def query(name, build, free, extra_true):
    t = time.time()
    rv_t, log_t, st_t = build(*extra_true)
    rv_f, log_f, st_f = build(*free)
    s = Solver()
    s.add(Not(rv_f.any()))
    for v in free:
        if v is not None: s.add(ULT(v, U256))
    s.add(eqd(log_f, log_t))
    s.add(Not(And(eqd(st_f, st_t))))
    r = s.check()
    out = {'query': name, 'result': str(r), 'seconds': round(time.time() - t, 2)}
    if r == sat:
        m = s.model(); out['model'] = {str(d): str(m[d]) for d in m.decls()}
    print(out, flush=True)
    return out


def reach(name, build, free, cond, extra_true):
    """Is there a free word satisfying cond for which the log equals the true log and no revert happens?"""
    t = time.time()
    rv_t, log_t, _ = build(*extra_true)
    rv_f, log_f, _ = build(*free)
    s = Solver(); s.add(Not(rv_f.any())); s.add(cond)
    for v in free:
        if v is not None: s.add(ULT(v, U256))
    s.add(eqd(log_f, log_t))
    r = s.check(); out = {'query': name, 'result': str(r), 'seconds': round(time.time() - t, 2)}
    if r == sat:
        m = s.model(); out['model'] = {str(d): str(m[d]) for d in m.decls()}
    print(out, flush=True)
    return out


if __name__ == '__main__':
    res = []
    W1, W2, W5, W6 = BitVec('w1', N), BitVec('w2', N), BitVec('w5', N), BitVec('w6', N)
    # true words, from the encoding itself (no free word)
    rv0, log0, st0 = tight_swap(None, None)
    s = Solver(); s.add(Not(rv0.any())); assert s.check() == sat
    tl = {k: simplify(v).as_long() for k, v in log0.items()}
    print('true tight s3 log', tl)
    res.append({'trueTightLog': {k: str(v) for k, v in tl.items()}})
    true_w2 = simplify(amt1(Rv(), C(P851942), C(P884709), C(L), True)).as_long()
    res.append({'trueWideWord': str(true_w2)})
    # A. tight swap, wide word w2 free (w1 true = 0): a w2 that changes later state but keeps the log
    res.append(query('tight s3: free w2, log equal but state differs', lambda a, b: tight_swap(a, b), (BitVecVal(0, N), W2), (None, None)))
    # B. both words free
    res.append(query('tight s3: free w1 and w2, log equal but state differs', lambda a, b: tight_swap(a, b), (W1, W2), (None, None)))
    # C. reach: which w2 leave the log equal (detected iff not)
    res.append(reach('tight s3: some w2 <= 2^127-1 leaves the log equal', lambda a, b: tight_swap(a, b), (BitVecVal(0, N), W2), ULE(W2, C(R)), (None, None)))
    res.append(reach('tight s3: some w2 >= 2^127 leaves the log equal (the blind band; expect sat)', lambda a, b: tight_swap(a, b), (BitVecVal(0, N), W2), UGE(W2, C(R + 1)), (None, None)))
    t0 = tight_swap(None, None); f0 = tight_swap(BitVecVal(0, N), W2)
    s = Solver(); s.add(ULT(W2, U256)); s.add(UGE(W2, C(R + 1))); s.add(Or(f0[0].any(), Not(eqd(f0[1], t0[1])), Not(eqd(f0[2], t0[2]))))
    r = s.check(); res.append({'query': 'tight s3: some w2 >= 2^127 reverts or changes the log or the state (expect unsat)', 'result': str(r)}); print(res[-1])
    s = Solver(); s.add(ULT(W2, U256)); s.add(ULE(W2, C(R))); s.add(f0[0].any())
    r = s.check(); res.append({'query': 'tight s3: some w2 <= 2^127-1 reverts (detected as a failed transaction)', 'result': str(r)}); print(res[-1])
    # D. w1 at the liquidity-0 step: are there wrong w1 that keep the log (and then the state)?
    res.append(reach('tight s3: some w1 != 0 leaves the log equal', lambda a, b: tight_swap(a, b), (W1, BitVecVal(true_w2, N)), W1 != C(0), (None, None)))
    # E. exact output, current sequence (fee 3000) and tight (fee 0)
    for tag, cur, fee in (('current s5', 249827439116968746553502782595956059949443475023, 3000), ('tight s5', 249827439237557179831325954916792054940013940515, 0)):
        b = lambda a, c, cur=cur, fee=fee: exact_out(C(cur), fee, a, c)
        res.append(query(f'{tag}: free w5 and w6, log equal but state differs', b, (W5, W6), (None, None)))
        res.append(reach(f'{tag}: some w5 <= 1000 leaves the log equal', b, (W5, None), ULE(W5, C(1000)), (None, None)))
        # direct form: log differs for some w5 >= 1001 ?
        t0 = exact_out(C(cur), fee, None, None); f0 = exact_out(C(cur), fee, W5, None)
        s = Solver(); s.add(Not(f0[0].any())); s.add(ULT(W5, U256)); s.add(UGE(W5, C(1001))); s.add(Not(eqd(f0[1], t0[1])))
        r = s.check(); res.append({'query': f'{tag}: some w5 >= 1001 changes the log', 'result': str(r)}); print(res[-1])
        s = Solver(); s.add(ULT(W6, U256)); f6 = exact_out(C(cur), fee, None, W6); s.add(Not(f6[0].any())); s.add(W6 != simplify(amt0(Rv(), next_out_0(Rv(), C(cur), C(L), C(1000)), C(cur), C(L), True)))
        s.add(eqd(f6[1], t0[1])); r = s.check(); res.append({'query': f'{tag}: some wrong w6 (amount in) leaves the log equal', 'result': str(r)}); print(res[-1])
    # F. donate: the fee growth word read back is before + q mod 2^256; a wrong q leaves it equal?
    for tag, before, amt in (('donate(1,1) amount1', 18264480121, 1), ('donate(0,2^97) after s5 (current)', 21308560141, 1 << 97)):
        q = BitVec('q', 256); from z3 import BitVecVal as BV
        qt = (amt << 128) // L
        lhs, rhs = BV(before, 256) + q, BV(before, 256) + BV(qt, 256)
        if PLANT == 1: lhs, rhs = Extract(127, 0, lhs), Extract(127, 0, rhs)  # planted: the reader compares only the low 128 bits
        s = Solver(); s.add(q != BV(qt, 256)); s.add(lhs == rhs)
        r = s.check(); res.append({'query': f'{tag}: wrong quotient leaves the storage word equal', 'trueQuotient': str(qt), 'result': str(r)}); print(res[-1])
    res = [x for x in res if x is not None]
    json.dump({'plant': PLANT, 'results': res}, open(sys.argv[1], 'w'), indent=1)
