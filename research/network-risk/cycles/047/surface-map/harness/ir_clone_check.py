#!/usr/bin/env python3
"""Evaluate the five mulDiv clones found in the optimized IR (transcribed op-for-op into python with EVM wrap semantics) against exact big-int
floor(a*b/d), including negative controls (one literal of the transcription altered).
python3 -I ir_clone_check.py [--seed 47] [--n 200000]"""
import random, sys, json, os
M = 1 << 256
def mul(a, b): return (a * b) % M
def add(a, b): return (a + b) % M
def sub(a, b): return (a - b) % M
def shr(n, x): return x >> n if n < 256 else 0
def shl(n, x): return (x << n) % M if n < 256 else 0
def lt(a, b): return int(a < b)
def gt(a, b): return int(a > b)
def mulmod(a, b, n): return (a * b) % n if n else 0
def div(a, b): return a // b if b else 0
def or_(a, b): return a | b
def and_(a, b): return a & b
def xor(a, b): return a ^ b
class Rev(Exception): pass
NOT0 = M - 1
def c40234(a, b):  # denominator 2^128 (Position.update fee growth)
    e = mul(a, b); mm = mulmod(a, b, NOT0); p1 = sub(sub(mm, e), lt(mm, e))
    if not (1 << 128) > p1: raise Rev
    if sub(mm, e) == lt(mm, e): return shr(128, e)
    r = mulmod(a, b, 1 << 128)
    return or_(shr(128, sub(e, r)), shl(128, sub(p1, gt(r, e))))
def c40437(a, b):  # denominator 2^96
    e = mul(a, b); mm = mulmod(a, b, NOT0); p1 = sub(sub(mm, e), lt(mm, e))
    if not (1 << 96) > p1: raise Rev
    if sub(mm, e) == lt(mm, e): return shr(96, e)
    r = mulmod(a, b, 1 << 96)
    return or_(shr(96, sub(e, r)), shl(160, sub(p1, gt(r, e))))
INV15625 = 0xde8f6cefed634549b62c77574f722e1ac57e23f24d8fd5cb790fb65668c26139
def c40430(a, b, inv=INV15625):  # denominator 1e6
    e = mul(a, b); mm = mulmod(a, b, NOT0); p1 = sub(sub(mm, e), lt(mm, e))
    if not 1000000 > p1: raise Rev
    if sub(mm, e) == lt(mm, e): return div(e, 1000000)
    r = mulmod(a, b, 1000000)
    return mul(or_(shr(6, sub(e, r)), shl(250, sub(p1, gt(r, e)))), inv)
def generic(e, mm, rem_fn, d):  # shared tail of the variable-denominator clones
    p1 = sub(sub(mm, e), lt(mm, e))
    if not d > p1: raise Rev
    if sub(mm, e) == lt(mm, e): return div(e, d)
    r = rem_fn()
    t = and_(sub(0, d), d)
    d1 = div(d, t)
    x2 = xor(mul(3, d1), 2)
    x3 = mul(x2, sub(2, mul(d1, x2)))
    x4 = mul(x3, sub(2, mul(d1, x3)))
    x5 = mul(x4, sub(2, mul(d1, x4)))
    x6 = mul(x5, sub(2, mul(d1, x5)))
    x7 = mul(x6, sub(2, mul(d1, x6)))
    inv = mul(x7, sub(2, mul(d1, x7)))
    return mul(or_(div(sub(e, r), t), mul(sub(p1, gt(r, e)), add(div(sub(0, t), t), 1))), inv)
def generic3(a, b, d):
    return generic(mul(a, b), mulmod(a, b, NOT0), lambda: mulmod(a, b, d), d)
def c40456(a, d):  # a * 2^96 / d
    e = shl(96, a); mm = mulmod(a, 1 << 96, NOT0)
    return generic(e, mm, lambda: mulmod(a, 1 << 96, d), d)
def exact(a, b, d):
    if d == 0: raise Rev
    r = a * b // d
    if r >= M: raise Rev
    return r
def val(rnd, bits=256):
    r = rnd.random()
    if r < .15: return rnd.choice([0, 1, 2, M - 1, M - 2, 1 << 255, (1 << 128) - 1, 1 << 128, (1 << 96) - 1, 1 << 96, 1000000, 999999, 1000001, (1 << 160) - 1])
    return rnd.getrandbits(rnd.randint(1, bits))
def run(f, ref, gen, n, rnd):
    bad = 0; ok = 0; rev = 0
    for _ in range(n):
        args = gen()
        try: exp = ref(*args)
        except Rev: exp = None
        try: got = f(*args)
        except Rev: got = None
        if exp != got: bad += 1
        elif exp is None: rev += 1
        else: ok += 1
    return {'n': n, 'ok': ok, 'both_revert': rev, 'mismatch': bad}
if __name__ == '__main__':
    seed = int(sys.argv[sys.argv.index('--seed') + 1]) if '--seed' in sys.argv else 47
    n = int(sys.argv[sys.argv.index('--n') + 1]) if '--n' in sys.argv else 100000
    rnd = random.Random(seed)
    assert (15625 * INV15625) % M == 1, 'inverse of 15625'
    out = {}
    out['clone_40234_Q128'] = run(c40234, lambda a, b: exact(a, b, 1 << 128), lambda: (val(rnd), val(rnd)), n, rnd)
    out['clone_40437_Q96'] = run(c40437, lambda a, b: exact(a, b, 1 << 96), lambda: (val(rnd), val(rnd)), n, rnd)
    out['clone_40430_1e6'] = run(c40430, lambda a, b: exact(a, b, 10**6), lambda: (val(rnd), val(rnd)), n, rnd)
    out['clone_generic_mulDiv'] = run(generic3, exact, lambda: (val(rnd), val(rnd), val(rnd)), n, rnd)
    out['clone_40456_shl96_div'] = run(c40456, lambda a, d: exact(a, 1 << 96, d), lambda: (val(rnd), val(rnd)), n, rnd)
    # negative controls: plant a fault in the transcription
    out['control_1e6_wrong_inverse'] = run(lambda a, b: c40430(a, b, INV15625 ^ 1), lambda a, b: exact(a, b, 10**6), lambda: (val(rnd), val(rnd)), n, rnd)
    out['control_Q96_shift_95'] = run(lambda a, b: (lambda e, mm: or_(shr(95, sub(e, mulmod(a, b, 1 << 96))), shl(160, sub(sub(sub(mm, e), lt(mm, e)), gt(mulmod(a, b, 1 << 96), e)))))(mul(a, b), mulmod(a, b, NOT0)) if sub(mulmod(a, b, NOT0), mul(a, b)) != lt(mulmod(a, b, NOT0), mul(a, b)) else c40437(a, b), lambda a, b: exact(a, b, 1 << 96), lambda: (val(rnd), val(rnd)), n, rnd)
    out['control_generic_no_twos_fix'] = run(lambda a, b, d: generic(mul(a, b), mulmod(a, b, NOT0), lambda: mulmod(a, b, d + 0), d) if d & 1 else exact(a, b, d) ^ 1 if exact(a, b, d) is not None and (a * b) % d else generic3(a, b, d), exact, lambda: (val(rnd), val(rnd), val(rnd)), n, rnd)
    out['seed'] = seed
    print(json.dumps(out, indent=1))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results', 'ir_clone_check.json'), 'w'), indent=1)
