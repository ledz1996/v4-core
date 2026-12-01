"""MULMOD vectors whose modulus has a nonzero top limb and limbs drawn from edge patterns, for the arms of
holiman/uint256's Reciprocal that depend on the modulus only. Not restricted to source shapes; a hit here says the
arm is reachable at all. usage: gen_recip.py <seed> <count> <out.txt>"""
import sys, random
seed, count, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rnd = random.Random(seed); M = (1 << 256) - 1
E = [0, 1, 2, (1 << 32) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, (1 << 63) + 1, (1 << 64) - 2, (1 << 64) - 1, 0xaaaaaaaaaaaaaaaa, 0x5555555555555555, 0xffffffff00000000, 0x00000000ffffffff, 0x8000000080000000, 0xc000000000000000]
def limb():
    r = rnd.random()
    if r < 0.55: return rnd.choice(E)
    if r < 0.7: return 1 << rnd.randrange(64)
    if r < 0.8: return ((1 << rnd.randrange(1, 65)) - 1) << rnd.randrange(64) & ((1 << 64) - 1)
    return rnd.getrandbits(64)
with open(out, 'w') as f:
    for _ in range(count):
        m = 0
        for k in range(4): m |= limb() << (64 * k)
        if m >> 192 == 0: m |= (limb() or 1) << 192
        sh = rnd.choice((0, 0, 0, 1, 7, 31, 32, 33, 62, 63))
        m = (m >> sh) | (1 << 192) if rnd.random() < 0.5 else m
        a = rnd.getrandbits(256) | (1 << 255); b = rnd.getrandbits(256) | (1 << 255)
        f.write(f'MULMOD {a:x} {b:x} {m:x} # general modulus\n')
