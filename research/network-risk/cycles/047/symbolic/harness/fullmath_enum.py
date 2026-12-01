#!/usr/bin/env python3
"""Cross-check of the FullMath bit-level model (same statement-by-statement transcription as fullmath_z3.py) by
enumeration: W=8 all 2^24 (a,b,d); W=16 random 2^24 triples (seed 47) biased to the 512-bit (prod1 != 0) branch.
Spec: floor/ceil(a*b/d) in Python integers, revert iff d==0 or result >= 2^W. Negative control: one Newton step less."""
import numpy as np, sys, json
def model(a, b, d, W, steps, up=False):
    M = (1 << W) - 1; U = np.uint64
    a = a.astype(U); b = b.astype(U); d = d.astype(U)
    P = a * b                                    # exact (2W <= 32 bits)
    prod0 = P & U(M)
    mm = P % U(M)                                # mulmod(a,b,not(0))
    prod1 = (mm - prod0 - (mm < prod0).astype(U)) & U(M)
    rev = ~(d > prod1)
    dd = np.where(d == 0, U(1), d)
    small = prod1 == 0
    rs = prod0 // dd
    rem = P % dd
    p1 = (prod1 - (rem > prod0).astype(U)) & U(M)
    p0 = (prod0 - rem) & U(M)
    twos = ((U(0) - dd) & U(M)) & dd
    twos = np.where(twos == 0, U(1), twos)
    den = dd // twos
    p0 = p0 // twos
    flip = ((((U(0) - twos) & U(M)) // twos) + U(1)) & U(M)
    p0 = (p0 | ((p1 * flip) & U(M))) & U(M)
    inv = ((U(3) * den) & U(M)) ^ U(2)
    for _ in range(steps):
        inv = (inv * ((U(2) - den * inv) & U(M))) & U(M)
    rb = (p0 * inv) & U(M)
    r = np.where(small, rs, rb)
    if up:
        nz = rem != 0
        r2 = (r + nz.astype(U)) & U(M)
        rev = rev | (nz & (r2 == 0))
        r = r2
    return rev, r
def spec(a, b, d, W, up=False):
    P = a.astype(np.uint64) * b.astype(np.uint64)
    dd = np.where(d == 0, 1, d).astype(np.uint64)
    q = P // dd
    if up: q = q + (P % dd != 0).astype(np.uint64)
    rev = (d == 0) | (q >= (1 << W))
    return rev, q
def cmp(a, b, d, W, steps):
    out = {}
    for up in (False, True):
        rv, r = model(a, b, d, W, steps, up); sv, q = spec(a, b, d, W, up)
        bad = (rv != sv) | (~rv & (r != q))
        out["up" if up else "floor"] = int(bad.sum())
    return out
res = []
# W=8 exhaustive in chunks over d
W = 8
g = np.arange(256, dtype=np.uint64)
A, B = np.meshgrid(g, g, indexing="ij"); A = A.ravel(); B = B.ravel()
tot = {"floor": 0, "up": 0}; neg = {"floor": 0, "up": 0}; big = 0
for d in range(256):
    D = np.full(A.shape, d, dtype=np.uint64)
    c = cmp(A, B, D, W, 1); n = cmp(A, B, D, W, 0)
    for k in tot: tot[k] += c[k]; neg[k] += n[k]
    P = A * B; big += int(((P >> np.uint64(8)) != 0).sum())
res.append(dict(W=8, cases=2**24, prod1_nonzero_cases=big, bad=tot, NEG_zero_newton_steps_bad=neg))
print(res[-1], flush=True)
# W=16 random
rng = np.random.default_rng(47); W = 16; n = 1 << 24
a = rng.integers(0, 1 << 16, n, dtype=np.uint64); b = rng.integers(0, 1 << 16, n, dtype=np.uint64)
d = rng.integers(0, 1 << 16, n, dtype=np.uint64)
d = np.where(rng.random(n) < 0.3, d >> rng.integers(0, 16, n).astype(np.uint64), d)   # small denominators too
c = cmp(a, b, d, W, 2); nn = cmp(a, b, d, W, 1)
P = a * b
res.append(dict(W=16, cases=n, seed=47, prod1_nonzero_cases=int(((P >> np.uint64(16)) != 0).sum()),
                nonreverting=int((~spec(a, b, d, W)[0]).sum()), bad=c, NEG_one_newton_step_less_bad=nn))
print(res[-1], flush=True)
ok = all(sum(r["bad"].values()) == 0 for r in res) and sum(res[0]["NEG_zero_newton_steps_bad"].values()) > 0 and sum(res[1]["NEG_one_newton_step_less_bad"].values()) > 0
print("ALL OK" if ok else "MISMATCH")
json.dump(res, open(sys.argv[1] if len(sys.argv) > 1 else "fullmath_enum.json", "w"), indent=1)
