"""Planted false statements for scripts/z3rule.py: each must come back sat (a counterexample exists), which shows the
proofs can fail. F1: twos == 1 claimed for every denominator. F2: the P2 claim with the modulus one bit too wide
(prod1 bound mod 2^(k+1)) and one bit too narrow (mod 2^(k-1)) for k = 1, 8, 96, 200."""
import z3, json, sys
B = 256; bv = lambda n: z3.BitVec(n, B)
d, p1, p1b, x = bv('d'), bv('p1'), bv('p1b'), bv('x')
def refuted(claim):
    s = z3.Solver(); s.set('timeout', 60000); s.add(z3.Not(claim)); return str(s.check())
res = {'F1 twos==1 for all d': refuted(((0 - d) & d) == 1)}
for k in (1, 8, 96, 200):
    tw = z3.BitVecVal(1 << k, B); fl = z3.simplify(z3.UDiv(0 - tw, tw) + 1); q = z3.LShR(x, k)
    for name, bits in (('wide', k + 1), ('narrow', k - 1)):
        lo = z3.BitVecVal((1 << bits) - 1, B)
        res['F2 k=%d %s' % (k, name)] = refuted(((q | (p1 * fl)) == (q | (p1b * fl))) == (((p1 - p1b) & lo) == 0))
json.dump(res, open(sys.argv[1], 'w'), indent=1); print(res)
