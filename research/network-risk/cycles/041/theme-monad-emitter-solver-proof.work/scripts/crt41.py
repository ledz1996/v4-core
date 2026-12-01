"""Cycle 41. The reduction that chain41.math_axioms uses for MULMOD with modulus 2^256-1 (src/libraries/FullMath.sol:24):
for a 512 bit P = p1*2^256 + p0 with p1 <= 2^256-2 (true of every product of two 256 bit words),
P mod (2^256-1) = p0+p1 if p0+p1 < 2^256-1, else p0+p1-(2^256-1). Proven over the integers by z3 (linear arithmetic with
constants), and FullMath's reconstruction prod1 = mm - prod0 - lt(mm, prod0) modulo 2^256 gives p1 back.
usage: python3 -I crt41.py <out.json>"""
import sys, json, time, z3
M = (1 << 256) - 1; T = 1 << 256
p0, p1 = z3.Int('p0'), z3.Int('p1'); out = []
def prove(name, hyps, claim):
    s = z3.Solver(); s.set('timeout', 120000)
    for h in hyps: s.add(h)
    s.add(z3.Not(claim)); t = time.time(); r = s.check(); out.append({'name': name, 'result': str(r), 'seconds': round(time.time() - t, 2)}); print(name, r)
rng = [p0 >= 0, p0 < T, p1 >= 0, p1 <= T - 2]
mm = z3.If(p0 + p1 >= M, p0 + p1 - M, p0 + p1)
prove('(p1*2^256 + p0) mod (2^256-1) = conditional subtraction of p0+p1', rng, (p1 * T + p0) % M == mm)
lt = z3.If(mm < p0, 1, 0)
prove('(mm - p0 - lt(mm, p0)) mod 2^256 = p1', rng, (mm - p0 - lt) % T == p1)
json.dump({'z3': z3.get_version_string(), 'lemmas': out}, open(sys.argv[1], 'w'), indent=1)
