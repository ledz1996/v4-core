#!/usr/bin/env python3
# Step 3: a fault of the verifier's choosing in the researcher's site B model chain.
# The researcher's mB.py is read from the verifier's copy (rcopy/scripts), changed in memory only, and executed there, so
# every output lands under rcopy/out/model of the verify directory. Nothing in the researcher's directory is touched.
# usage: python3 -I plant.py <nruns> <seed> <fault|none> [directed]
#   fault borrow-limb0-dropped : in block 0x5810 the borrow from limb 0 into limb 1 is dropped in the comparison
#                                lt(mm, prod0) and in the subtraction mm - prod0 (FullMath.sol:25): sbb read as sub.
#   directed                   : every second run takes operands whose low product limb is 2^64 - 1 with a non-zero
#                                high word, so that the dropped borrow is reached.
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); RC = os.path.join(os.path.dirname(HERE), 'rcopy')
nr, seed, fault = sys.argv[1], sys.argv[2], sys.argv[3]
directed = len(sys.argv) > 4 and sys.argv[4] == 'directed'
src = open(os.path.join(RC, 'scripts', 'mB.py')).read()
a = "TF = {'wide-high-limb-dropped':"
assert src.count(a) == 1
src = src.replace(a, "TF = {'borrow-limb0-dropped': [('sbb r13,QWORD PTR [rbp+0x8]', 'sub r13,QWORD PTR [rbp+0x8]')], 'wide-high-limb-dropped':")
if directed:
    b = "stats = {'runs': 0, 'bad': 0,"
    assert src.count(b) == 1
    src = src.replace(b, '''_op0 = operands
def operands(i):
    if i % 2 == 0: return _op0(i)
    d = (rnd.getrandbits(160) | (1 << 159) | 1) & (U160 - 2)
    d |= 1
    PA = rnd.randrange(1, U160 - d + 1); t = 1 + rnd.randrange(3)
    low = (-t * pow(d, -1, 1 << 64)) % (1 << 64)
    L = ((rnd.getrandbits(64) | (1 << 63)) << 64) | low
    assert (L * d) % (1 << 64) == (1 << 64) - t and (L * d) >> 256 >= t
    return PA, PA + d, L, rnd.choice([0, 997, rnd.getrandbits(160)]), 'verifier-directed-low-limb'
''' + b)
    c = "'mB%s-s%d.json' % ('-' + FAULT if FAULT else '', SEED)"
    assert src.count(c) == 1
    src = src.replace(c, "'mB%s-directed-s%d.json' % ('-' + FAULT if FAULT else '', SEED)")
sys.argv = [os.path.join(RC, 'scripts', 'mB.py'), nr, seed] + ([] if fault == 'none' else [fault])
sys.path.insert(0, os.path.join(RC, 'scripts'))
g = {'__name__': '__main__', '__file__': os.path.join(RC, 'scripts', 'mB.py')}
exec(compile(src, os.path.join(RC, 'scripts', 'mB.py'), 'exec'), g)
