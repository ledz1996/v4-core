# Structured search for the rare reduce4 outcomes with a general four-limb modulus under the FullMath L112/L48 form
# reached from SqrtPriceMath L47/L71: a = L<<96 (L < 2^128), b = sqrtP < 2^160, m = denominator >= 2^192.
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import u256go as G
rnd = random.Random(int(sys.argv[1])); OUT = sys.argv[2]
M64 = (1 << 64) - 1; M256 = (1 << 256) - 1
def sp(limbs):
    return sum(rnd.choice([0, 1, 1 << 63, M64, M64 - 1, rnd.getrandbits(64), rnd.getrandbits(64)]) << (64 * i) for i in range(limbs))
want = {'reduce4.final_sub_x2': 40, 'reduce4.final_sub_x3': 40, 'reduce4.negative_add_m': 20}
got = {k: 0 for k in want}
out = []; tried = 0
while tried < 400000 and any(got[k] < want[k] for k in want):
    tried += 1
    m = sp(4) | (rnd.choice([1, 2, 3, 1 << 63, M64, rnd.getrandbits(64) | 1]) << 192)
    L = max(1, sp(2)); b = max(1, sp(3) & ((1 << 160) - 1)); a = L << 96
    if m == M256:
        continue
    G.TAGS = set()
    r = G.to_int(G.mulmod(G.to_limbs(a), G.to_limbs(b), G.to_limbs(m), 'v132'))
    t = G.TAGS; G.TAGS = None
    assert r == (a * b) % m
    for k in want:
        if k in t and got[k] < want[k]:
            got[k] += 1
            out.append({'fn': 'mulDivRoundingUp', 'args': [str(a), str(b), str(m)], 'gen': 'S8.barrett_general.' + k.split('.')[1],
                        'note': 'form a=L<<96, b<2^160, 4-limb modulus; ' + ','.join(sorted(x for x in t if x.startswith('reduce4')))})
            break
with open(OUT, 'w') as f:
    for c in out: f.write(json.dumps(c) + '\n')
print(json.dumps({'tried': tried, 'found': got}))
