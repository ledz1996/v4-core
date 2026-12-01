#!/usr/bin/env python3
"""Driver + reference model for SrcProbe. Pure python3 stdlib (run with -I). Seed: 47 (cycle number).

Usage: python3 -I probe.py [--rpc URL] [--addr 0x..] [--n N] [--mutate NAME]
The probe runtime code is placed at --addr through an eth_call state override; nothing is deployed.
"""
import json, sys, random, urllib.request, os, hashlib, argparse
from decimal import Decimal, getcontext

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, '..', 'results')
M256 = 1 << 256
M160 = (1 << 160) - 1
Q96 = 1 << 96
Q128 = 1 << 128
MIN_TICK, MAX_TICK = -887272, 887272
MIN_SQRT, MAX_SQRT = 4295128739, 1461446703485210103287273052203988822378723970342
PROBE_ADDR = '0x00000000000000000000000000000000b0b0cafe'


# ----------------------------------------------------------------------------- keccak (pure python, for selectors / slots)
def _keccak_f(st):
    RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
          0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
          0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
          0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
          0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
    R = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
    M = (1 << 64) - 1
    rol = lambda x, n: ((x << n) | (x >> (64 - n))) & M if n else x
    for rc in RC:
        C = [st[x][0] ^ st[x][1] ^ st[x][2] ^ st[x][3] ^ st[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ rol(C[(x + 1) % 5], 1) for x in range(5)]
        st = [[st[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = rol(st[x][y], R[x][y])
        st = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        st[0][0] ^= rc
    return st


def keccak256(data: bytes) -> bytes:
    rate = 136
    st = [[0] * 5 for _ in range(5)]
    data = bytearray(data)
    data.append(0x01)
    while len(data) % rate:
        data.append(0)
    data[-1] |= 0x80
    for off in range(0, len(data), rate):
        blk = data[off:off + rate]
        for i in range(rate // 8):
            st[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], 'little')
        st = _keccak_f(st)
    out = b''
    for i in range(4):
        out += st[i % 5][i // 5].to_bytes(8, 'little')
    return out


assert keccak256(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'


def selector(sig):
    return keccak256(sig.encode())[:4]


# ----------------------------------------------------------------------------- abi
def enc_static(t, v):
    if t == 'bool':
        return int(bool(v)).to_bytes(32, 'big')
    if t.startswith('uint') or t == 'address':
        return (v % M256).to_bytes(32, 'big')
    if t.startswith('int'):
        return (v % M256).to_bytes(32, 'big')
    if t == 'bytes32':
        return v if isinstance(v, bytes) else v.to_bytes(32, 'big')
    raise ValueError(t)


def encode(types, vals):
    head, tail = b'', b''
    hs = 32 * len(types)
    for t, v in zip(types, vals):
        if t.endswith('[]'):
            et = t[:-2]
            head += (hs + len(tail)).to_bytes(32, 'big')
            tail += len(v).to_bytes(32, 'big') + b''.join(enc_static(et, x) for x in v)
        elif t == 'bytes':
            head += (hs + len(tail)).to_bytes(32, 'big')
            pad = (-len(v)) % 32
            tail += len(v).to_bytes(32, 'big') + v + b'\0' * pad
        else:
            head += enc_static(t, v)
    return head + tail


def dec_word(t, w):
    x = int.from_bytes(w, 'big')
    if t.startswith('int'):
        return x - M256 if x >> 255 else x
    if t == 'bool':
        return bool(x)
    if t == 'bytes32':
        return w
    return x


class Probe:
    def __init__(self, rpc, addr, code_hex):
        self.rpc, self.addr, self.code = rpc, addr, code_hex
        self.n = 0

    def _rpc(self, payload):
        req = urllib.request.Request(self.rpc, data=json.dumps(payload).encode(), headers={'content-type': 'application/json'})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())

    def body(self, sig, args, bid=1):
        name, ts = sig.split('(', 1)
        ts = [x for x in ts.rstrip(')').split(',') if x]
        data = '0x' + (selector(sig) + encode(ts, args)).hex()
        return {"jsonrpc": "2.0", "id": bid, "method": "eth_call",
                "params": [{"to": self.addr, "data": data}, "latest", {self.addr: {"code": self.code}}]}

    def batch(self, items):
        """items: list of (sig, args, out_types). returns list of ('ok', [vals]) or ('revert', selector_hex)"""
        out = []
        CH = 30
        for c in range(0, len(items), CH):
            chunk = items[c:c + CH]
            payload = [self.body(s, a, i) for i, (s, a, _) in enumerate(chunk)]
            res = self._rpc(payload)
            res = sorted(res, key=lambda r: r['id'])
            for (s, a, ot), r in zip(chunk, res):
                self.n += 1
                if 'error' in r:
                    d = r['error'].get('data')
                    out.append(('revert', (d or '0x')[:10] if isinstance(d, str) else 'noData'))
                else:
                    b = bytes.fromhex(r['result'][2:])
                    out.append(('ok', [dec_word(t, b[32 * i:32 * i + 32]) for i, t in enumerate(ot)]))
        return out


# ----------------------------------------------------------------------------- reference model (python ints, spec level)
class Rev(Exception):
    pass


def ref_mulDiv(a, b, d):
    if d == 0: raise Rev
    r = a * b // d
    if r >= M256: raise Rev
    return r


def ref_mulDivUp(a, b, d):
    r = ref_mulDiv(a, b, d)
    if (a * b) % d:
        r += 1
        if r >= M256: raise Rev
    return r


def ref_a0(A, B, L, up):
    if A > B: A, B = B, A
    if A == 0: raise Rev
    n1 = L << 96
    n2 = B - A
    if up:
        return -(-ref_mulDivUp(n1, n2, B) // A)
    return ref_mulDiv(n1, n2, B) // A


def ref_a1(A, B, L, up):
    n = abs(A - B)
    r = ref_mulDiv(L, n, Q96)
    if up and (L * n) % Q96: r += 1
    return r


def ref_ceil(x, y): return -(-x // y)


def ref_next0(sp, L, amt, add):
    if amt == 0: return sp
    n1 = L << 96
    if add:
        prod = amt * sp
        if prod < M256:  # no overflow of amount*sqrtP
            den = n1 + prod
            if den < M256:
                return ref_mulDivUp(n1, sp, den) % (1 << 160)
        den2 = (n1 // sp) + amt
        if den2 >= M256: raise Rev  # checked add in source
        r = ref_ceil(n1, den2)
        return r % (1 << 160)  # uint160 cast, unchecked truncation in source
    prod = amt * sp
    if prod >= M256 or not (n1 > prod): raise Rev
    r = ref_mulDivUp(n1, sp, n1 - prod)
    if r >= (1 << 160): raise Rev
    return r


def ref_next1(sp, L, amt, add):
    if L == 0 and not add and amt <= (1 << 160) - 1:
        # EVM: assembly div by zero yields 0 (UnsafeMath.divRoundingUp), so quotient 0; unguarded at this level
        if not sp > 0: raise Rev
        return sp
    if add:
        q = (amt << 96) // L if amt <= (1 << 160) - 1 else ref_mulDiv(amt, Q96, L)
        r = sp + q
        if r >= (1 << 160): raise Rev
        return r
    q = ref_ceil(amt << 96, L) if amt <= (1 << 160) - 1 else ref_mulDivUp(amt, Q96, L)
    if not sp > q: raise Rev
    return sp - q


def ref_input(sp, L, amt, z):
    if sp == 0 or L == 0: raise Rev
    return ref_next0(sp, L, amt, True) if z else ref_next1(sp, L, amt, True)


def ref_output(sp, L, amt, z):
    if sp == 0 or L == 0: raise Rev
    return ref_next1(sp, L, amt, False) if z else ref_next0(sp, L, amt, False)


def ref_step(cur, tgt, L, rem, fee):
    z = cur >= tgt
    exact_in = rem < 0
    if exact_in:
        less = ref_mulDiv(-rem, 10**6 - fee, 10**6)
        ain = ref_a0(tgt, cur, L, True) if z else ref_a1(cur, tgt, L, True)
        if less >= ain:
            nxt = tgt
            feeA = ain if fee == 10**6 else ref_mulDivUp(ain, fee, 10**6 - fee)
        else:
            ain = less
            nxt = ref_input(cur, L, less, z)
            feeA = -rem - ain
        aout = ref_a1(nxt, cur, L, False) if z else ref_a0(cur, nxt, L, False)
    else:
        aout = ref_a1(tgt, cur, L, False) if z else ref_a0(cur, tgt, L, False)
        if rem >= aout:
            nxt = tgt
        else:
            aout = rem
            nxt = ref_output(cur, L, aout, z)
        ain = ref_a0(nxt, cur, L, True) if z else ref_a1(cur, nxt, L, True)
        feeA = ref_mulDivUp(ain, fee, 10**6 - fee)
    return nxt, ain, aout, feeA


def ref_target(z, nxt, lim):
    return max(nxt, lim) if z else min(nxt, lim)


# TickMath reference: independent high-precision decimal (not the Q128 table algorithm)
getcontext().prec = 120


def ref_sqrt_at_tick_exact(t):
    return (Decimal('1.0001') ** (Decimal(t) / 2)) * Decimal(Q96)


def msb(x): return x.bit_length() - 1


def lsb(x): return (x & -x).bit_length() - 1


def ref_compress(t, s):
    c = int(t / s) if False else (abs(t) // abs(s)) * (1 if (t >= 0) == (s > 0) else -1)  # trunc toward zero
    if t < 0 and t % s != 0 if s > 0 else False: pass
    return t // s  # floor for positive spacing (tickSpacing >= 1 in src)


def ref_maxliq(s):
    mn = MIN_TICK // s
    mx = MAX_TICK // s
    return ((1 << 128) - 1) // (mx - mn + 1)


def ref_calcSwapFee(p, lp):
    return p + lp - (p * lp) // 10**6


def s128(x):
    x &= (1 << 128) - 1
    return x - (1 << 128) if x >> 127 else x


def s24(x):
    x &= 0xffffff
    return x - (1 << 24) if x >> 23 else x


def bd(a0, a1): return ((a0 & ((1 << 128) - 1)) << 128 | (a1 & ((1 << 128) - 1))) & (M256 - 1)


def bd_s(x):  # to signed 256
    return x - M256 if x >> 255 else x


def bd_a0(d): return s128(((d % M256) >> 128))


def bd_a1(d): return s128(d % M256)
