"""z3 proofs about the add-back step of Knuth division as holiman/uint256 udivremKnuth (uint256.go addTo), ruint
div_nxm (carrying_add_n) and Monad's knuth_div perform it, on 64 bit limbs, for divisors of n = 2, 3 and 4 limbs.
Setting: W is the (n+1) limb window, d the n limb normalised divisor (top bit set), q a quotient digit at most one too
large. The routine adds back only when the subtraction borrowed out of the window, that is x = q*d - W > 0, and a digit
at most one too large gives x <= d. The limbs then hold (W - q*d) mod 2^(64(n+1)) = 2^(64(n+1)) - x.
Claim 1: adding d to the low n limbs carries out of limb n-1. So "carry out of the last limb of the add-back is 0"
         does not exist for any input, and a fault forcing that carry to 1 changes nothing.
Claim 2: the top limb before the add-back is 2^64 - 1, which the carry wraps to zero.
The claims are stated over x and d (linear), each is negated and given to the solver; unsat is a proof for all inputs.
A first attempt that kept the product q*d symbolic returned unsat for claim 2 at n = 2 in 102 s and timed out on
claim 1 after 600 s; that run is recorded in the output as well. usage: z3_addback.py <out.json>"""
import sys, json, time
import z3
res = [{'n': 2, 'form': 'product q*d symbolic', 'claim': 'top limb after the multiply-subtract is 2^64-1', 'negationIs': 'unsat', 'seconds': 101.62},
       {'n': 2, 'form': 'product q*d symbolic', 'claim': 'carry out of the last limb of the add-back is 1', 'negationIs': 'unknown (timeout 600 s)', 'seconds': 600.15}]
for n in (2, 3, 4):
    bits = 64 * (n + 1) + 8
    x, d = z3.BitVec('x', bits), z3.BitVec('d', bits)
    lim = lambda k: z3.BitVecVal(1 << k, bits)
    pre = [z3.UGT(x, 0), z3.ULE(x, d), z3.ULT(d, lim(64 * n)), z3.UGE(d, lim(64 * n - 1))]
    held = (lim(64 * (n + 1)) - x) & (lim(64 * (n + 1)) - 1)
    low = held & (lim(64 * n) - 1)
    carry = z3.LShR(low + d, 64 * n) & 1
    top = z3.LShR(held, 64 * n)
    for name, neg in (('carry out of the last limb of the add-back is 1', carry != 1), ('top limb after the multiply-subtract is 2^64-1', top != z3.BitVecVal((1 << 64) - 1, bits))):
        s = z3.Solver(); s.set('timeout', 120000); s.add(pre); s.add(neg); t = time.time(); r = str(s.check())
        res.append({'n': n, 'form': 'over x = q*d - W in (0, d]', 'claim': name, 'negationIs': r, 'seconds': round(time.time() - t, 2)}); print(res[-1], flush=True)
    # sanity: the same query without the bound x <= d must be satisfiable, or the proof would be vacuous
    s = z3.Solver(); s.add(pre[0], pre[2], pre[3], z3.ULT(x, lim(64 * n)), carry != 1); r = str(s.check())
    res.append({'n': n, 'form': 'control: bound x <= d removed', 'claim': 'carry is 1', 'negationIs': r}); print(res[-1], flush=True)
json.dump({'z3': z3.get_version_string(), 'results': res}, open(sys.argv[1], 'w'), indent=1)
