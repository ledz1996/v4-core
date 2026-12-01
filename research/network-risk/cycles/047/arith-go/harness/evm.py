# Minimal EVM interpreter (my own code) used to run the SrcProbe runtime with a pluggable arithmetic backend:
#   ExactOps  : python integers, Yellow Paper semantics (the specification)
#   GoOps     : limb-level port of holiman/uint256 (u256go.py) behind the geth-family handlers
#               style 'geth' = nitro/bsc/celo (v132), 'libevm' = avalanche (v124), 'bor' = v132 + mulmod memo
import u256go as G

M256 = (1 << 256) - 1


def s256(x):
    return x - (1 << 256) if x >> 255 else x


# ---------------- keccak-256 (pure python) ----------------
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
       0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
       0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
       0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & _M if n else x


def _f(A):
    for rc in _RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], _ROT[x][y])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A


def keccak256(data):
    rate = 136
    p = bytearray(data)
    p.append(0x01)
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], 'little')
        A = _f(A)
    out = b''
    for i in range(4):
        out += A[i % 5][i // 5].to_bytes(8, 'little')
    return out


# ---------------- arithmetic backends ----------------
class ExactOps:
    name = 'exact'

    def reset(self):
        pass

    def ADD(s, a, b): return (a + b) & M256
    def SUB(s, a, b): return (a - b) & M256
    def MUL(s, a, b): return (a * b) & M256
    def DIV(s, a, b): return a // b if b else 0

    def SDIV(s, a, b):
        if b == 0:
            return 0
        x, y = s256(a), s256(b)
        q = abs(x) // abs(y)
        if (x < 0) != (y < 0):
            q = -q
        return q & M256

    def MOD(s, a, b): return a % b if b else 0

    def SMOD(s, a, b):
        if b == 0:
            return 0
        x, y = s256(a), s256(b)
        r = abs(x) % abs(y)
        if x < 0:
            r = -r
        return r & M256

    def ADDMOD(s, a, b, m): return (a + b) % m if m else 0
    def MULMOD(s, a, b, m): return (a * b) % m if m else 0
    def EXP(s, a, b): return pow(a, b, 1 << 256)

    def SIGNEXTEND(s, k, x):
        if k >= 31:
            return x
        bit = 8 * k + 7
        m = (1 << (bit + 1)) - 1
        return (x | (M256 ^ m)) if (x >> bit) & 1 else (x & m)

    def LT(s, a, b): return int(a < b)
    def GT(s, a, b): return int(a > b)
    def SLT(s, a, b): return int(s256(a) < s256(b))
    def SGT(s, a, b): return int(s256(a) > s256(b))
    def EQ(s, a, b): return int(a == b)
    def ISZERO(s, a): return int(a == 0)
    def AND(s, a, b): return a & b
    def OR(s, a, b): return a | b
    def XOR(s, a, b): return a ^ b
    def NOT(s, a): return a ^ M256
    def BYTE(s, i, x): return (x >> (8 * (31 - i))) & 0xff if i < 32 else 0
    def SHL(s, n, x): return (x << n) & M256 if n < 256 else 0
    def SHR(s, n, x): return x >> n if n < 256 else 0

    def SAR(s, n, x):
        v = s256(x)
        if n >= 256:
            return M256 if v < 0 else 0
        return (v >> n) & M256


class GoOps:
    """geth-family handlers (core/vm/instructions.go of each fork) on top of the uint256 port."""

    def __init__(self, ver, style):
        self.ver, self.style = ver, style
        self.name = 'go-%s-%s' % (style, ver)
        self.memo = None

    def reset(self):
        self.memo = None                # a fresh EVM per eth_call

    def _b(self, f, a, b):
        return G.to_int(f(G.to_limbs(a), G.to_limbs(b)))

    def ADD(s, a, b): return s._b(G.add, a, b)
    def SUB(s, a, b): return s._b(G.sub, a, b)
    def MUL(s, a, b): return G.to_int(G.mul(G.to_limbs(a), G.to_limbs(b), s.ver))
    def DIV(s, a, b): return G.to_int(G.div(G.to_limbs(a), G.to_limbs(b), s.ver))
    def SDIV(s, a, b): return G.to_int(G.sdiv(G.to_limbs(a), G.to_limbs(b), s.ver))
    def MOD(s, a, b): return G.to_int(G.mod(G.to_limbs(a), G.to_limbs(b), s.ver))
    def SMOD(s, a, b): return G.to_int(G.smod(G.to_limbs(a), G.to_limbs(b), s.ver))

    def ADDMOD(s, a, b, m):
        raise NotImplementedError('ADDMOD is not used by the PoolManager runtime nor by the probe')

    def MULMOD(s, a, b, m):
        x, y, z = G.to_limbs(a), G.to_limbs(b), G.to_limbs(m)
        if s.style == 'bor':            # core/vm/mulmod_memo.go:55 (bor v2.13.0-beta2 6976194f9eef)
            if z[3] != 0:
                if 'bor_memo_cmp_top_limb' in G.FAULT:
                    miss = s.memo is None or s.memo[0][3] != z[3]      # planted: compares one limb only
                elif 'bor_memo_cmp_low_limb' in G.FAULT:
                    miss = s.memo is None or s.memo[0][0] != z[0]
                elif 'bor_memo_never_refresh' in G.FAULT:
                    miss = s.memo is None
                else:
                    miss = s.memo is None or s.memo[0] != z
                if miss:
                    G.tag('bor.memo_miss')
                    s.memo = (list(z), G.reciprocal(z, s.ver))
                else:
                    G.tag('bor.memo_hit')
                return G.to_int(G.mulmod(x, y, z, s.ver, mu=s.memo[1]))
            G.tag('bor.memo_bypass_narrow')
        return G.to_int(G.mulmod(x, y, z, s.ver))

    def EXP(s, a, b):
        raise NotImplementedError('EXP is not used by the PoolManager runtime nor by the probe')

    def SIGNEXTEND(s, k, x): return G.to_int(G.extend_sign(G.to_limbs(x), G.to_limbs(k), s.ver))
    def LT(s, a, b): return int(G.lt(G.to_limbs(a), G.to_limbs(b)))
    def GT(s, a, b): return int(G.gt(G.to_limbs(a), G.to_limbs(b)))
    def SLT(s, a, b): return int(G.slt(G.to_limbs(a), G.to_limbs(b)))
    def SGT(s, a, b): return int(G.sgt(G.to_limbs(a), G.to_limbs(b)))
    def EQ(s, a, b): return int(G.eq(G.to_limbs(a), G.to_limbs(b)))
    def ISZERO(s, a): return int(G.is_zero(G.to_limbs(a)))
    def AND(s, a, b): return a & b
    def OR(s, a, b): return a | b
    def XOR(s, a, b): return a ^ b
    def NOT(s, a): return G.to_int(G.not_(G.to_limbs(a)))
    def BYTE(s, i, x): return G.to_int(G.byte(G.to_limbs(x), G.to_limbs(i), s.ver))

    def SHL(s, n, x):
        sh = G.to_limbs(n)
        if G.lt_uint64(sh, 256):
            return G.to_int(G.lsh(G.to_limbs(x), sh[0], s.ver))
        G.tag('opSHL.shift_ge256')
        return 0

    def SHR(s, n, x):
        sh = G.to_limbs(n)
        if G.lt_uint64(sh, 256):
            return G.to_int(G.rsh(G.to_limbs(x), sh[0], s.ver))
        G.tag('opSHR.shift_ge256')
        return 0

    def SAR(s, n, x):
        sh, v = G.to_limbs(n), G.to_limbs(x)
        if G.gt_uint64(sh, 256):
            G.tag('opSAR.shift_gt256')
            return 0 if G.sign(v) >= 0 else M256
        if sh[0] == 256:
            G.tag('opSAR.shift_eq256')
        return G.to_int(G.srsh(v, sh[0], s.ver))


# ---------------- interpreter ----------------
class Revert(Exception):
    def __init__(self, data):
        self.data = data


class EvmError(Exception):
    pass


BIN = {0x01: 'ADD', 0x02: 'MUL', 0x03: 'SUB', 0x04: 'DIV', 0x05: 'SDIV', 0x06: 'MOD', 0x07: 'SMOD', 0x0a: 'EXP',
       0x0b: 'SIGNEXTEND', 0x10: 'LT', 0x11: 'GT', 0x12: 'SLT', 0x13: 'SGT', 0x14: 'EQ', 0x16: 'AND', 0x17: 'OR',
       0x18: 'XOR', 0x1a: 'BYTE', 0x1b: 'SHL', 0x1c: 'SHR', 0x1d: 'SAR'}
TRACED = {'MUL', 'DIV', 'SDIV', 'MOD', 'SMOD', 'MULMOD', 'SIGNEXTEND', 'BYTE', 'SHL', 'SHR', 'SAR'}


def run(code, calldata, ops, trace=None, storage=None, address=0xb0b0cafe, caller=0, max_steps=2_000_000, reset=True):
    """returns ('return', bytes) or ('revert', bytes). trace: list receiving (pc, opname, operands, result, tags).
    reset=False keeps the backend state (bor mulmod memo) from the previous run, as inside one block."""
    if reset:
        ops.reset()
    stack = []
    mem = bytearray()
    storage = {} if storage is None else storage
    tstore = {}
    pc = 0
    jumpdests = set()
    i = 0
    while i < len(code):
        o = code[i]
        if o == 0x5b:
            jumpdests.add(i)
        if 0x60 <= o <= 0x7f:
            i += o - 0x5f
        i += 1

    def mext(off, size):
        if size == 0:
            return
        need = off + size
        if need > 1 << 24:
            raise EvmError('memory too large')
        if need > len(mem):
            mem.extend(b'\x00' * (((need + 31) // 32) * 32 - len(mem)))

    steps = 0
    push, pop = stack.append, stack.pop
    while True:
        steps += 1
        if steps > max_steps:
            raise EvmError('step limit')
        op = code[pc] if pc < len(code) else 0
        if op in BIN:
            a = pop(); b = pop()
            name = BIN[op]
            if trace is not None and name in TRACED:
                G.TAGS = set()
                r = getattr(ops, name)(a, b)
                trace.append((pc, name, (a, b), r, frozenset(G.TAGS)))
                G.TAGS = None
            else:
                r = getattr(ops, name)(a, b)
            push(r)
        elif 0x60 <= op <= 0x7f:
            n = op - 0x5f
            push(int.from_bytes(code[pc + 1:pc + 1 + n].ljust(n, b'\x00'), 'big'))
            pc += n
        elif op == 0x5f:
            push(0)
        elif 0x80 <= op <= 0x8f:
            push(stack[-(op - 0x7f)])
        elif 0x90 <= op <= 0x9f:
            n = op - 0x8f
            stack[-1], stack[-1 - n] = stack[-1 - n], stack[-1]
        elif op == 0x50:
            pop()
        elif op == 0x15:
            push(ops.ISZERO(pop()))
        elif op == 0x19:
            push(ops.NOT(pop()))
        elif op == 0x09:
            a = pop(); b = pop(); m = pop()
            if trace is not None:
                G.TAGS = set()
                r = ops.MULMOD(a, b, m)
                trace.append((pc, 'MULMOD', (a, b, m), r, frozenset(G.TAGS)))
                G.TAGS = None
            else:
                r = ops.MULMOD(a, b, m)
            push(r)
        elif op == 0x08:
            a = pop(); b = pop(); m = pop()
            push(ops.ADDMOD(a, b, m))
        elif op == 0x56:
            d = pop()
            if d not in jumpdests:
                raise EvmError('bad jump')
            pc = d
            continue
        elif op == 0x57:
            d = pop(); c = pop()
            if c:
                if d not in jumpdests:
                    raise EvmError('bad jump')
                pc = d
                continue
        elif op == 0x5b:
            pass
        elif op == 0x51:
            off = pop(); mext(off, 32)
            push(int.from_bytes(mem[off:off + 32], 'big'))
        elif op == 0x52:
            off = pop(); v = pop(); mext(off, 32)
            mem[off:off + 32] = v.to_bytes(32, 'big')
        elif op == 0x53:
            off = pop(); v = pop(); mext(off, 1)
            mem[off] = v & 0xff
        elif op == 0x35:
            off = pop()
            push(int.from_bytes(calldata[off:off + 32].ljust(32, b'\x00'), 'big') if off < len(calldata) else 0)
        elif op == 0x36:
            push(len(calldata))
        elif op == 0x37:
            d = pop(); o_ = pop(); n = pop(); mext(d, n)
            if n:
                chunk = calldata[o_:o_ + n] if o_ < len(calldata) else b''
                mem[d:d + n] = chunk.ljust(n, b'\x00')
        elif op == 0x38:
            push(len(code))
        elif op == 0x39:
            d = pop(); o_ = pop(); n = pop(); mext(d, n)
            if n:
                chunk = code[o_:o_ + n] if o_ < len(code) else b''
                mem[d:d + n] = chunk.ljust(n, b'\x00')
        elif op == 0x5e:
            d = pop(); s_ = pop(); n = pop(); mext(max(d, s_), n)
            if n:
                mem[d:d + n] = bytes(mem[s_:s_ + n])
        elif op == 0x20:
            off = pop(); n = pop(); mext(off, n)
            push(int.from_bytes(keccak256(bytes(mem[off:off + n])), 'big'))
        elif op == 0x30:
            push(address)
        elif op == 0x33:
            push(caller)
        elif op == 0x34:
            push(0)
        elif op == 0x3d:
            push(0)
        elif op == 0x54:
            push(storage.get(pop(), 0))
        elif op == 0x55:
            k = pop(); storage[k] = pop()
        elif op == 0x5c:
            push(tstore.get(pop(), 0))
        elif op == 0x5d:
            k = pop(); tstore[k] = pop()
        elif op == 0x58:
            push(pc)
        elif op == 0x59:
            push(len(mem))
        elif op == 0x5a:
            push(10_000_000)
        elif op == 0xf3 or op == 0xfd:
            off = pop(); n = pop(); mext(off, n)
            return ('return' if op == 0xf3 else 'revert', bytes(mem[off:off + n]))
        elif op == 0x00:
            return ('return', b'')
        elif op == 0xfe:
            return ('revert', b'')          # INVALID: all gas consumed, empty data
        else:
            raise EvmError('unsupported opcode 0x%02x at pc %d' % (op, pc))
        pc += 1
