"""Cycle 41. The helpers are outside the stream proofs. This script bounds them on the shapes the proven streams pass:
  DIV     (amount << 128) / liquidity            src/libraries/Pool.sol:473-478, UnsafeMath.sol:26
  MULMOD  liquidity * numerator mod 2^256-1      src/libraries/FullMath.sol:24
  MULMOD  liquidity * numerator mod 2^96         src/libraries/SqrtPriceMath.sol:252 (block 0x5a34)
  MUL     liquidity * numerator mod 2^256        src/libraries/FullMath.sol:21
1. udivrem, long_div and knuth_div of category/core/runtime/uint256.hpp at tag v0.16.7 are transcribed line by line with
   a counter on every branch arm (zero digit, top limb equal, the single estimate correction, the add back).
2. Operand classes built for each arm are run through the transcription (which must equal Python integers) and the arms
   each class takes are counted.
3. The same operands go through the helper text of the shipped gcc build (monad_vm_runtime_mul 0x44e160, runtime::udiv
   0x397250, runtime::mulmod 0x398a70 and their callees) in the cycle 27 x86 model via the cycle 32 loader, and must
   equal Python integers.
usage: python3 -I helper_arms41.py <out.json> <seed> <n per class> [model runs per class]"""
import sys, os, json, random, time
B = 1 << 64; M64 = B - 1; M256 = (1 << 256) - 1
ARMS = {}
def hit(k): ARMS[k] = ARMS.get(k, 0) + 1

def div128(hi, lo, v):
    assert hi < v
    x = (hi << 64) | lo; return x // v, x % v

def sigwords(u):
    n = len(u)
    while n and u[n - 1] == 0: n -= 1
    return n

def long_div(m, u, v, quot):
    q, r = div128(0, u[m - 1], v); quot[m - 1] = q
    for i in range(m - 2, -1, -1):
        q, r = div128(r, u[i], v); quot[i] = q
    return r

def knuth_div(m, u, n, v, quot, tag):
    assert m >= n and n > 1 and v[n - 1] >> 63
    for ix in range(m - n, -1, -1):
        assert u[ix + n] <= v[n - 1]
        if u[ix + n] == v[n - 1]:
            q_hat = M64; hit(tag + ':top-limb-equal')
        else:
            q0, r0 = div128(u[ix + n], u[ix + n - 1], v[n - 1])
            if q0 == 0: hit(tag + ':zero-digit'); continue
            q_hat = q0
            if q_hat * v[n - 2] > (r0 << 64) + u[ix + n - 2]: q_hat -= 1; hit(tag + ':estimate-corrected')
            else: hit(tag + ':estimate-kept')
        t = 0; k = 0
        for j in range(n):
            prod = q_hat * v[j]
            t = (u[j + ix] - k - (prod & M64)) & ((1 << 128) - 1)
            u[j + ix] = t & M64
            ts = t - (1 << 128) if t >> 127 else t
            k = ((prod >> 64) - (ts >> 64)) & ((1 << 128) - 1)
        t = (u[ix + n] - k) & ((1 << 128) - 1)
        u[ix + n] = t & M64
        if t >> 127:
            hit(tag + ':add-back'); q_hat -= 1; k = 0
            for j in range(n):
                t = u[ix + j] + v[j] + k; u[ix + j] = t & M64; k = t >> 64
            u[ix + n] = (u[ix + n] + k) & M64
        else: hit(tag + ':no-add-back')
        quot[ix] = q_hat & M64

def udivrem(uw, vw, tag):
    """uw, vw: limb lists (little endian). Returns (quot limbs, rem limbs)."""
    Mw, Nw = len(uw), len(vw); m = sigwords(uw); n = sigwords(vw)
    assert n
    if m < n: hit(tag + ':numerator-shorter'); return [0] * Mw, (list(uw) + [0] * Nw)[:Nw]
    if m == 1:
        hit(tag + ':one-word'); q, r = div128(0, uw[0], vw[0]); return [q] + [0] * (Mw - 1), [r] + [0] * (Nw - 1)
    quot = [0] * Mw; rem = [0] * Nw
    if n == 1:
        hit(tag + ':long-div-%d-words' % m); rem[0] = long_div(m, uw, vw[0], quot); return quot, rem
    s = 64 - vw[n - 1].bit_length(); hit(tag + ':knuth-m%d-n%d' % (m, n))
    def shld(hi, lo, c): return ((hi << c) | (lo >> (64 - c))) & M64 if c else hi
    un = [0] * (Mw + 1); un[0] = (uw[0] << s) & M64
    for i in range(1, Mw): un[i] = shld(uw[i], uw[i - 1], s)
    un[Mw] = (uw[Mw - 1] >> 1) >> (63 - s)
    vn = [0] * Nw; vn[0] = (vw[0] << s) & M64
    for i in range(1, Nw): vn[i] = shld(vw[i], vw[i - 1], s)
    knuth_div(m, un, n, vn, quot, tag)
    def shrd(hi, lo, c): return ((lo >> c) | (hi << (64 - c))) & M64 if c else lo
    for i in range(Nw - 1): rem[i] = shrd(un[i + 1], un[i], s)
    rem[Nw - 1] = un[Nw - 1] >> s
    return quot, rem

def L4(x): return [(x >> (64 * i)) & M64 for i in range(4)]
def L8(x): return [(x >> (64 * i)) & M64 for i in range(8)]
def val(l): return sum(w << (64 * i) for i, w in enumerate(l))

def t_udiv(a, b):
    if b == 0: return 0
    q, r = udivrem(L4(a), L4(b), 'DIV'); return val(q)
def t_mulmod(a, b, n):
    if n == 0: return 0
    q, r = udivrem(L8(a * b), L4(n), 'MULMOD-M' if n == M256 else 'MULMOD-Q96' if n == 1 << 96 else 'MULMOD'); return val(r)

def classes(rnd):
    """name -> generator of (op, a, b, n)"""
    def donate_random():
        return ('DIV', (rnd.getrandbits(rnd.choice([8, 64, 100, 127])) << 128) & M256, rnd.getrandbits(rnd.choice([8, 64, 65, 100, 127])) or 1, 0)
    def donate_one_limb():
        return ('DIV', rnd.getrandbits(127) << 128, rnd.choice([1, 2, 3, M64, M64 - 1, 1 << 63, rnd.getrandbits(64) or 1]), 0)
    def donate_exact_multiple():
        L = rnd.getrandbits(rnd.choice([65, 80, 100, 126])) | 1; q = rnd.getrandbits(250 - L.bit_length())
        num = q * L + rnd.choice([0, 1, L - 1]); a = (num >> 128) & ((1 << 127) - 1)
        return ('DIV', a << 128, L, 0)
    def donate_min_top_limb():
        # normalised divisor with the smallest top limb (2^63) and the largest low limb: the first estimate is the most often too high
        s = rnd.randrange(1, 63); L = ((1 << 127) | (M64 - rnd.choice([0, 1, rnd.getrandbits(8)]))) >> s
        a = rnd.choice([(1 << 127) - 1 - rnd.getrandbits(rnd.choice([1, 8, 64])), ((1 << (127 - s)) - 1) | (rnd.getrandbits(s) << (127 - s)), rnd.getrandbits(127)])
        return ('DIV', (a << 128) & M256, L, 0)
    def donate_top_limb_equal():
        # a remainder window whose top limb equals the divisor's top limb: amount chosen as a multiple structure around L
        L = rnd.getrandbits(rnd.choice([70, 100, 126])) | (1 << rnd.choice([69, 99, 125])); L |= M64 if rnd.random() < .5 else 0
        k = rnd.getrandbits(40) + 1; num = (L * ((k << 64) + M64) + L - rnd.choice([1, 2, 1 << 30])); a = (num >> 128) + rnd.choice([0, 1])
        return ('DIV', (a << 128) & M256 if a < 1 << 127 else rnd.getrandbits(127) << 128, L, 0)
    def prod(target, L=None):
        # liquidity (below 2^128) and numerator (below 2^160) whose product has prescribed bits above 128
        for _ in range(64):
            L = rnd.getrandbits(rnd.choice([96, 120, 127, 128])) | (1 << 95)
            Dn = -(-target // L)
            if 0 < Dn < 1 << 160 and L * Dn >> 128 == target >> 128: return L, Dn
        return rnd.getrandbits(128), rnd.getrandbits(160)
    def mm_m_random():
        return ('MULMOD', rnd.getrandbits(128), rnd.getrandbits(160), M256)
    def mm_m_short():
        return ('MULMOD', rnd.getrandbits(rnd.choice([1, 64, 90])), rnd.getrandbits(rnd.choice([1, 64, 100])), M256)
    def mm_m_top_ones(narrow, both):
        p1 = 0 if narrow else rnd.choice([1, 2, rnd.getrandbits(31) + 1, (1 << 32) - 1])
        hi = (M64 << 192) | ((M64 if both else rnd.getrandbits(64)) << 128)
        if not narrow and rnd.random() < .5: hi = ((M64 - p1 + rnd.choice([-1, 0, 1])) & M64) << 192 | (rnd.choice([M64, 0, rnd.getrandbits(64)]) << 128)
        L, Dn = prod((p1 << 256) | hi); return ('MULMOD', L, Dn, M256)
    def mm_m_exact():
        # product exactly 2^256-1 from its prime factors (the wrap of the reduction with a zero result)
        F = [3, 5, 17, 257, 641, 65537, 274177, 6700417, 67280421310721, 59649589127497217, 5704689200685129054721]
        for _ in range(200):
            L = 1
            for f in F:
                if rnd.random() < .5: L *= f
            Dn = M256 // L
            if L < 1 << 128 and Dn < 1 << 160: return ('MULMOD', L, Dn, M256)
        return ('MULMOD', (1 << 128) - 1, (1 << 128) + 1, M256)
    def mm_q_random():
        return ('MULMOD', rnd.getrandbits(128), rnd.getrandbits(160), 1 << 96)
    def mm_q_edges():
        L = rnd.getrandbits(128) | 1; t = rnd.choice([0, 1, (1 << 96) - 1, (1 << 95), M64 << 32])
        Dn = (t * pow(L, -1, 1 << 96)) % (1 << 96) | (rnd.getrandbits(64) << 96); return ('MULMOD', L, Dn, 1 << 96)
    def mul_random():
        return ('MUL', rnd.getrandbits(128), rnd.getrandbits(160), 0)
    def mul_ones():
        return ('MUL', rnd.choice([(1 << 128) - 1, M64, M64 << 64, rnd.getrandbits(128) | M64]), rnd.choice([(1 << 160) - 1, M64 << 64, (1 << 160) - (1 << 64), rnd.getrandbits(160) | (M64 << 64)]), 0)
    return {'donate-random': donate_random, 'donate-one-limb-liquidity': donate_one_limb, 'donate-exact-multiple': donate_exact_multiple, 'donate-smallest-top-limb': donate_min_top_limb,
            'donate-top-limb-equal': donate_top_limb_equal, 'mulmod-M-random-128x160': mm_m_random, 'mulmod-M-short-product': mm_m_short,
            'mulmod-M-narrow-top-limb-ones': lambda: mm_m_top_ones(True, False), 'mulmod-M-narrow-two-top-limbs-ones': lambda: mm_m_top_ones(True, True),
            'mulmod-M-wide-top-limbs': lambda: mm_m_top_ones(False, False), 'mulmod-M-wide-two-top-limbs-ones': lambda: mm_m_top_ones(False, True), 'mulmod-M-product-2^256-1': mm_m_exact,
            'mulmod-Q96-random': mm_q_random, 'mulmod-Q96-remainder-edges': mm_q_edges, 'mul-random-128x160': mul_random, 'mul-limbs-all-ones': mul_ones}

def ref(op, a, b, n):
    if op == 'MUL': return a * b & M256
    if op == 'DIV': return a // b if b else 0
    return a * b % n if n else 0

def main():
    outf = sys.argv[1]; seed = int(sys.argv[2]); N = int(sys.argv[3]); NM = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    rnd = random.Random(seed); cl = classes(rnd); res = {'seed': seed, 'perClass': {}, 'armExamples': {}, 'transcriptionMismatches': 0}
    ops = {}
    for name, g in cl.items():
        global ARMS; ARMS = {}; ops[name] = []
        for i in range(N):
            op, a, b, n = g(); before = dict(ARMS)
            if op == 'DIV': got = t_udiv(a, b)
            elif op == 'MULMOD': got = t_mulmod(a, b, n)
            else: got = ref(op, a, b, n)
            if got != ref(op, a, b, n): res['transcriptionMismatches'] += 1
            ops[name].append((op, a, b, n))
            for k in ARMS:
                if ARMS[k] != before.get(k, 0) and k not in res['armExamples']: res['armExamples'][k] = {'class': name, 'op': op, 'a': hex(a), 'b': hex(b), 'n': hex(n), 'result': hex(got)}
        res['perClass'][name] = {'runs': N, 'arms': dict(sorted(ARMS.items()))}
        print(name, dict(sorted(ARMS.items())), flush=True)
    if NM:
        sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/032/theme-monad-gcc-real-arith.work/scripts')
        import helpers as H
        H._HTEXT['P'] = H.x86emu.Prog(H.helper_text())
        res['shippedHelperText'] = {'entries': {hex(k): v for k, v in H.HELPERS.items()}, 'perClass': {}}
        for name in cl:
            t0 = time.time(); bad = 0; n = 0; ex = None
            for op, a, b, nn in ops[name][:NM]:
                alias = [None, 'A', 'B'][n % 3] if op != 'MULMOD' else [None, 'A', 'N'][n % 3]
                try: got, _, _ = H.run_helper(op, a, b, nn, alias=alias)
                except Exception as e: got = 'exception ' + str(e)[:80]
                n += 1
                if got != ref(op, a, b, nn):
                    bad += 1; ex = ex or {'op': op, 'a': hex(a), 'b': hex(b), 'n': hex(nn), 'got': hex(got) if isinstance(got, int) else got}
            res['shippedHelperText']['perClass'][name] = {'runs': n, 'mismatches': bad, 'example': ex, 'seconds': round(time.time() - t0, 1)}
            print('shipped', name, n, bad, round(time.time() - t0, 1), flush=True)
            json.dump(res, open(outf, 'w'), indent=1)
    json.dump(res, open(outf, 'w'), indent=1)
    print('transcription mismatches', res['transcriptionMismatches'], 'arms seen', sorted(res['armExamples']))
if __name__ == "__main__": main()
