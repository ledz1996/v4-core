"""Cycle 41. Lemma S2: the limb form rm96(x, y) of prove41.py equals (x*y) mod 2^96 for all x, y.
Route 1: z3 over the integers at full width, as a chain of lemmas (two polynomial identities, three linear facts about
mod and div by constants). The chain is composed by hand in the docstring of main(); z3 proves each link.
Route 2: z3 bit vectors with the same shape at reduced limb widths (limb, high part) = (4, 2) and (6, 3), all inputs.
Route 3: python integers at full width on operands directed at each carry (the low limb product's high half with its
low 32 bits all ones, the 32 bit sum wrapping once and twice) and on random operands.
usage: python3 -I lemma96.py <out.json> [seed]"""
import sys, json, time, random
import z3
out = {'z3': z3.get_version_string(), 'links': [], 'reduced': [], 'numeric': {}}
Wd = 1 << 64; K = 1 << 32
I = z3.Int

def prove(name, hyps, claim, timeout=120):
    s = z3.Solver(); s.set('timeout', timeout * 1000)
    for h in hyps: s.add(h)
    s.add(z3.Not(claim)); t = time.time(); r = s.check()
    out['links'].append({'name': name, 'result': str(r), 'seconds': round(time.time() - t, 2)}); print(name, r, round(time.time() - t, 2), flush=True)
    return r == z3.unsat

def main():
    """(X*Y) mod (W*K) with W = 2^64, K = 2^32, X = x0 + W*x1 + W^2*xh, Y = y0 + W*y1 + W^2*yh
       = (p + W*c + W^2*T) mod (W*K)                                  by L1, p = x0*y0, c = x1*y0 + x0*y1
       = (p mod W) + W*(((p div W) + c) mod K)                        by L2
       = lo + W*((hi mod K + (x1*y0) mod K + (x0*y1) mod K) mod K)    by L4, lo = p mod W, hi = p div W
       = lo + W*((hi mod K + ((x1 mod K)*(y0 mod K)) mod K + ((x0 mod K)*(y1 mod K)) mod K) mod K)   by L3 twice
       which is rm96: mulx gives (hi, lo), imul r32 gives the two products mod K, add r32 the sum mod K."""
    x0, x1, xh, y0, y1, yh = [I(n) for n in ('x0', 'x1', 'xh', 'y0', 'y1', 'yh')]
    X = x0 + Wd * x1 + Wd * Wd * xh; Y = y0 + Wd * y1 + Wd * Wd * yh
    T = x1 * y1 + xh * Y + yh * (x0 + Wd * x1)
    ok = prove('L1 polynomial identity X*Y = x0*y0 + W*(x1*y0 + x0*y1) + W^2*T', [], X * Y == x0 * y0 + Wd * (x1 * y0 + x0 * y1) + Wd * Wd * T)
    p, c, t = I('p'), I('c'), I('t')
    ok &= prove('L2 (p + W*c + W^2*t) mod (W*K) = (p mod W) + W*(((p div W) + c) mod K)', [p >= 0, p < Wd * Wd, c >= 0, t >= 0],
                (p + Wd * c + Wd * Wd * t) % (Wd * K) == (p % Wd) + Wd * (((p / Wd) + c) % K))
    um, uq, vm, vq = I('um'), I('uq'), I('vm'), I('vq')
    ok &= prove('L3a polynomial identity (um + K*uq)*(vm + K*vq) = um*vm + K*(um*vq + uq*vm + K*uq*vq)', [], (um + K * uq) * (vm + K * vq) == um * vm + K * (um * vq + uq * vm + K * uq * vq))
    m, q = I('m'), I('q')
    ok &= prove('L3b (m + K*q) mod K = m mod K', [m >= 0, q >= 0], (m + K * q) % K == m % K)
    ok &= prove('L3c u = (u mod K) + K*(u div K), 0 <= u mod K < K', [m >= 0], z3.And(m == (m % K) + K * (m / K), m % K >= 0, m % K < K, m / K >= 0))
    h, c1, c2 = I('h'), I('c1'), I('c2')
    ok &= prove('L4 (h + c1 + c2) mod K = ((h mod K) + (c1 mod K) + (c2 mod K)) mod K', [h >= 0, c1 >= 0, c2 >= 0], (h + c1 + c2) % K == ((h % K) + (c1 % K) + (c2 % K)) % K)
    out['chainProven'] = bool(ok)
    # Route 2: reduced widths, bit vectors, all inputs
    for LW, HW, to in ((4, 2, 60), (6, 3, 240)):
        n = 4 * LW
        a = z3.BitVec('a', n); b = z3.BitVec('b', n)
        a0 = z3.Extract(LW - 1, 0, a); a1 = z3.Extract(2 * LW - 1, LW, a); b0 = z3.Extract(LW - 1, 0, b); b1 = z3.Extract(2 * LW - 1, LW, b)
        full = z3.ZeroExt(LW, a0) * z3.ZeroExt(LW, b0)
        mid = z3.Extract(HW - 1, 0, b0) * z3.Extract(HW - 1, 0, a1) + z3.Extract(LW + HW - 1, LW, full) + z3.Extract(HW - 1, 0, b1) * z3.Extract(HW - 1, 0, a0)
        s = z3.Solver(); s.set('timeout', to * 1000)
        s.add(z3.Extract(LW + HW - 1, 0, a * b) != z3.Concat(mid, z3.Extract(LW - 1, 0, full)))
        t = time.time(); r = s.check(); out['reduced'].append({'limbBits': LW, 'highBits': HW, 'wordBits': n, 'result': str(r), 'seconds': round(time.time() - t, 2), 'timeout': to}); print('reduced', LW, HW, r, flush=True)
    # Route 3: full width numbers
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 4196
    rnd = random.Random(seed); M = (1 << 256) - 1
    def rm(x, y):
        x0, x1, y0, y1 = x & (Wd - 1), (x >> 64) & (Wd - 1), y & (Wd - 1), (y >> 64) & (Wd - 1)
        full = x0 * y0
        mid = (((y0 % K) * (x1 % K)) % K + ((full >> 64) % K) + ((y1 % K) * (x0 % K)) % K) % K
        return (mid << 64) | (full & (Wd - 1))
    cls = {}
    def run(tag, x, y):
        cls.setdefault(tag, [0, 0]); cls[tag][0] += 1
        if rm(x, y) != (x * y) % (1 << 96): cls[tag][1] += 1
    for i in range(200000):
        r = i % 8
        if r == 0: x, y = rnd.getrandbits(256), rnd.getrandbits(256); tag = 'random'
        elif r == 1: x, y = rnd.getrandbits(128), rnd.getrandbits(160); tag = 'random-128x160'
        elif r == 2:
            # high half of x0*y0 has its low 32 bits all ones: x0*y0 = (k << 96 | 0xffffffff << 64 | low)
            y0 = rnd.getrandbits(64) | 1; tgt = (rnd.getrandbits(32) << 96) | (0xffffffff << 64) | rnd.getrandbits(64); x0 = min(tgt // y0, Wd - 1)
            x = x0 | (rnd.getrandbits(64) << 64); y = y0 | (rnd.getrandbits(96) << 64); tag = 'hi-low32-near-ones'
        elif r == 3: x = (Wd - 1) | (rnd.choice([K - 1, K, 1, 0, Wd - 1]) << 64); y = (Wd - 1) | (rnd.choice([K - 1, K, 1, 0, Wd - 1]) << 64); tag = 'limbs-all-ones'
        elif r == 4: x = rnd.getrandbits(64) | ((K - 1) << 64); y = rnd.getrandbits(64) | ((K - 1) << 64) | (rnd.getrandbits(32) << 128); tag = 'second-limb-low32-ones'
        elif r == 5: x = (rnd.getrandbits(32) << 32) | (rnd.getrandbits(64) << 64); y = rnd.getrandbits(160); tag = 'x0-low32-zero'
        elif r == 6: x = rnd.getrandbits(128) | (1 << 127); y = (rnd.getrandbits(160) | (1 << 159)); tag = 'top-bits-set-128x160'
        else: x = rnd.choice([0, 1, Wd - 1, Wd, K - 1, K, (1 << 96) - 1, 1 << 96, M]); y = rnd.choice([0, 1, Wd - 1, Wd, K - 1, K, (1 << 96) - 1, 1 << 96, M, rnd.getrandbits(256)]); tag = 'edges'
        run(tag, x, y)
    out['numeric'] = {'seed': seed, 'classes': {k: {'runs': v[0], 'mismatches': v[1]} for k, v in cls.items()}}
    json.dump(out, open(sys.argv[1], 'w'), indent=1); print(json.dumps(out['numeric']))
main()
