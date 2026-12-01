# Exhaustive / sampled check of the Knuth iteration (as written in uint256.go:481-518) at small limb widths, python integers.
# Complements the z3 proofs: right model exact; with the add-back removed every add-back input is wrong.
import itertools, random, json, sys
def step(d, u, W, addback=True, qdec=True):
    n = len(d); B = 1 << W; M = B - 1
    dh, dl = d[n-1], d[n-2]; u2, u1, u0 = u[n], u[n-1], u[n-2]
    D = sum(x << (W*i) for i, x in enumerate(d)); U = sum(x << (W*i) for i, x in enumerate(u))
    if u2 >= dh:
        q = M
    else:
        q, r = divmod((u2 << W) | u1, dh)
        if qdec and q * dl > ((r << W) | u0):
            q -= 1
    back = q * D > U
    if back and addback:
        q -= 1
    return q, back, U // D
def run(n, W, mode, samples=0, seed=1):
    B = 1 << W; rnd = random.Random(seed)
    tot = bad = backs = bad_noback_model = backs_still_right = bad_nodec = 0
    def gen():
        if samples:
            for _ in range(samples):
                d = [rnd.randrange(B) for _ in range(n)]; d[-1] |= B >> 1
                D = sum(x << (W*i) for i, x in enumerate(d))
                top = rnd.randrange(D)                 # top n limbs of the window < d
                u = [rnd.randrange(B)] + [(top >> (W*i)) & (B-1) for i in range(n)]
                yield d, u
        else:
            for dv in range(1 << (W*n - 1), 1 << (W*n)):
                d = [(dv >> (W*i)) & (B-1) for i in range(n)]
                for uv in range(dv << W):
                    yield d, [(uv >> (W*i)) & (B-1) for i in range(n+1)]
    for d, u in gen():
        tot += 1
        q, back, qt = step(d, u, W)
        bad += q != qt
        backs += back
        q2, _, _ = step(d, u, W, addback=False)
        bad_noback_model += q2 != qt
        if back and q2 == qt: backs_still_right += 1
        q3, _, _ = step(d, u, W, qdec=False)
        bad_nodec += q3 != qt
    return {'n': n, 'W': W, 'mode': mode, 'inputs': tot, 'right_model_wrong_digits': bad, 'add_back_inputs': backs,
            'no_addback_model_wrong_digits': bad_noback_model, 'add_back_inputs_still_right_without_addback': backs_still_right,
            'no_correction_model_wrong_digits': bad_nodec}
out = [run(2, 3, 'exhaustive'), run(2, 4, 'exhaustive'), run(3, 3, 'exhaustive'),
       run(2, 8, 'sampled', 400000, 11), run(3, 8, 'sampled', 400000, 12), run(4, 8, 'sampled', 400000, 13),
       run(2, 64, 'sampled', 200000, 14), run(3, 64, 'sampled', 200000, 15), run(4, 64, 'sampled', 200000, 16)]
json.dump(out, open(sys.argv[1], 'w'), indent=1)
for r in out: print(json.dumps(r))
