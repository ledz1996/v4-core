"""Extra operands aimed at the one planted fault the directed set missed twice (third divisor limb dropped from the normalised divisor word). Usage: stress_m07.py <seed> <n> <out.txt>"""
import sys, random
rnd = random.Random(int(sys.argv[1])); N = int(sys.argv[2]); B = 1 << 64; W = 1 << 256; out = []
while len(out) < N:
    n = rnd.choice([3, 4]); sh = rnd.choice([63, 63, 62, 61, 60, 48, 32, 16, 1, rnd.randrange(1, 64)])
    top = (1 << (63 - sh)) | (rnd.getrandbits(63 - sh) if sh < 63 and rnd.random() < .5 else 0)
    lows = [rnd.choice([B - 1, B - 1, B - 2, 0, 1, rnd.getrandbits(64), (B - 1) ^ rnd.getrandbits(6)]) for _ in range(n - 1)]
    v = sum(l << (64 * i) for i, l in enumerate(lows + [top]))
    if v == 0: continue
    Q = rnd.choice([B - 1, B - 2, B - 3, B - rnd.randrange(1, 1 << 12), rnd.getrandbits(64) | (1 << 63), (B * B - 1), B * B - rnd.randrange(1, 1 << 12), (B - 1) * B])
    r = rnd.choice([0, 1, 2, v - 1, v - 2, max(0, v - rnd.randrange(1, 1 << 12)), rnd.randrange(0, v), rnd.randrange(0, 1 << 64)])
    u = Q * v + r
    if u < W: out.append("DIV %x %x" % (u, v)); out.append("MOD %x %x" % (u, v))
    s = rnd.choice([0, 1, 2, rnd.randrange(0, 1 << 12)])
    if v > s:
        out.append("MULMOD %x %x %x" % (Q % W, v - s, v)); out.append("MULMOD %x %x %x" % (v - s, 1 << (64 * rnd.randrange(1, 4)), v))
        a = rnd.getrandbits(256); out.append("MULMOD %x %x %x" % (a, rnd.getrandbits(256), v))
open(sys.argv[3], "w").write("\n".join(out[:N]) + "\n")
