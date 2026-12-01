"""z3 proofs (256 bit vectors, all inputs) for the rule on what the result of FullMath.mulDiv binds of the high limb.
Lines refer to src/libraries/FullMath.sol.
P1: denominator odd -> twos at :59 is 1 and the flipped twos at :73 is 0, so prod0 after :75 does not depend on prod1.
P2: for each k in 0..255 with twos = 2^k (denominator = odd * 2^k): prod0 after :75 is the same for prod1 and prod1'
    exactly when prod1 = prod1' mod 2^k. (prod0/twos is below 2^(256-k), which :67 guarantees.)
P3: the seed at :82 is odd and each Newton step at :86-91 keeps it odd, so :99 multiplies by a unit and is injective.
P4: whole tail :52-:75 with symbolic odd d, one query, no lemma.
A planted false statement (P1 for an even denominator) must come back sat."""
import z3, sys, time
B = 256
bv = lambda n: z3.BitVec(n, B)
def prove(name, claim, timeout=120000):
    s = z3.Solver(); s.set('timeout', timeout); s.add(z3.Not(claim)); t = time.time(); r = s.check()
    print(name, 'proved' if r == z3.unsat else ('FALSE, counterexample exists' if r == z3.sat else 'unknown'), round(time.time() - t, 2), 's', flush=True)
    return r
d, p0, p1, p1b, rem = bv('d'), bv('p0'), bv('p1'), bv('p1b'), bv('rem')
res = {}
twos = (0 - d) & d
flip = z3.UDiv(0 - twos, twos) + 1
odd = (d & 1) == 1
res['P1a twos==1 for odd d'] = prove('P1a', z3.Implies(odd, twos == 1))
one = z3.BitVecVal(1, B)
res['P1b flip(1)==0'] = prove('P1b', z3.simplify(z3.UDiv(0 - one, one) + 1) == 0)
def tail(p0, p1, rem, d):
    p1 = p1 - z3.If(z3.UGT(rem, p0), z3.BitVecVal(1, B), z3.BitVecVal(0, B))   # :52
    p0 = p0 - rem                                                              # :53
    tw = (0 - d) & d                                                           # :59
    p0 = z3.UDiv(p0, tw)                                                       # :67
    fl = z3.UDiv(0 - tw, tw) + 1                                               # :73
    return p0 | (p1 * fl)                                                      # :75
res['P4 tail independent of prod1 for odd d'] = prove('P4', z3.Implies(odd, tail(p0, p1, rem, d) == tail(p0, p1b, rem, d)), int(sys.argv[2]) if len(sys.argv) > 2 else 20000)
res['P4x planted false statement (even d) must be sat'] = prove('P4x', z3.Implies(z3.Not(odd), tail(p0, p1, rem, d) == tail(p0, p1b, rem, d)), int(sys.argv[2]) if len(sys.argv) > 2 else 20000)
x = bv('x')
bad = 0
t0 = time.time()
for k in range(0, 256):
    tw = z3.BitVecVal(1 << k, B)
    fl = z3.simplify(z3.UDiv(0 - tw, tw) + 1)
    lo = z3.BitVecVal((1 << k) - 1, B)
    q = z3.LShR(x, k)                      # any value below 2^(256-k)
    claim = ((q | (p1 * fl)) == (q | (p1b * fl))) == (((p1 - p1b) & lo) == 0)
    s = z3.Solver(); s.set('timeout', 60000); s.add(z3.Not(claim))
    if s.check() != z3.unsat: bad += 1; print('P2 fails or unknown at k', k)
print('P2 proved for', 256 - bad, 'of 256 values of k', round(time.time() - t0, 1), 's')
res['P2'] = 256 - bad
inv = bv('inv')
res['P3a seed odd'] = prove('P3a', z3.Implies(odd, (((3 * d) ^ 2) & 1) == 1))
res['P3b step keeps odd'] = prove('P3b', z3.Implies(z3.And(odd, (inv & 1) == 1), ((inv * (2 - d * inv)) & 1) == 1))
import json
json.dump({k: (str(v) if not isinstance(v, int) else v) for k, v in res.items()}, open(sys.argv[1], 'w'), indent=1)
