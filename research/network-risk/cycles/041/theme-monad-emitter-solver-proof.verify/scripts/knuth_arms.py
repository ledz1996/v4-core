"""Directed operands for floor(a*2^128 / L): Knuth algorithm D on 64-bit limbs, recording which arms
(qhat over-estimate correction, add-back) a pair reaches. Only used to choose operands; the expected
value in r2 is plain Python a*2**128//L. Usage: knuth_arms.py <out.json>"""
import sys, json, random, itertools
B = 2**64
def limbs(x, n): return [(x >> (64*i)) & (B-1) for i in range(n)]
def knuth(u, v):
    arms = set(); vn = []
    n = max(i+1 for i in range(4) if (v >> (64*i)) & (B-1)) if v else 0
    if n == 1: arms.add('div1limb'); return u // v, arms
    s = 64 - (limbs(v, 4)[n-1]).bit_length(); arms.add('shift0' if s == 0 else 'shiftN')
    V = limbs(v << s, n); U = limbs(u << s, 5); m = 4 - n
    q = 0
    for j in range(m, -1, -1):
        num = U[j+n]*B + U[j+n-1]; qhat, rhat = divmod(num, V[n-1])
        while qhat >= B or qhat*V[n-2] > B*rhat + U[j+n-2]:
            arms.add('qhatCorrect'); qhat -= 1; rhat += V[n-1]
            if rhat >= B: break
        t = sum(U[j+i]*B**i for i in range(n+1)) - qhat*sum(V[i]*B**i for i in range(n))
        if t < 0: arms.add('addBack'); qhat -= 1; t += sum(V[i]*B**i for i in range(n))
        for i in range(n+1): U[j+i] = (t >> (64*i)) & (B-1)
        q += qhat << (64*j)
    assert q == u // v, (u, v)
    return q, arms
special = [0, 1, 2, 2**63-1, 2**63, 2**63+1, B-2, B-1]
rnd = random.Random(41042)
found = {}
for it in range(400000):
    L = sum((rnd.choice(special) if rnd.random() < .8 else rnd.randrange(B)) << (64*i) for i in range(2))
    a = sum((rnd.choice(special) if rnd.random() < .8 else rnd.randrange(B)) << (64*i) for i in range(2))
    if L == 0 or a == 0 or a >= 2**127: continue
    q, arms = knuth(a << 128, L)
    for arm in arms:
        found.setdefault(arm, [])
        if len(found[arm]) < 6: found[arm].append([hex(a), hex(L)])
json.dump(found, open(sys.argv[1], 'w'), indent=1)
print({k: len(v) for k, v in found.items()})
