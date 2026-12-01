"""Cycle 41. Symbolic executor for one straight-line block of EVM bytecode on z3 256 bit terms, written from the opcode
definitions of the Ethereum execution specification (Cancun). It is the reference side of the block proofs and shares
no code with x86z3.py (only the helper function names in ufs.py) and none with tools/opdiff/pyevm.py.
The stack is indexed as the compiler's virtual stack is: the top at block entry has index `top`, deeper items lower."""
import z3

W = 256
BV = lambda v: z3.BitVecVal(v % (1 << W), W)
ONE = BV(1); ZERO = BV(0)


class Unsupported(Exception):
    pass


def boolw(c): return z3.If(c, ONE, ZERO)


class Block:
    def __init__(self, entry_word, top, ufs, storage, env=None):
        self.entry_word = entry_word; self.top = top; self.ufs = ufs; self.storage = storage
        self.stk = {}; self.events = []; self.low = top + 1; self.env = env or {}

    def peek(self, i):
        if i not in self.stk: self.stk[i] = self.entry_word(i)
        self.low = min(self.low, i)
        return self.stk[i]

    def pop(self):
        v = self.peek(self.top); del self.stk[self.top]; self.top -= 1; return v

    def push(self, v):
        self.top += 1; self.stk[self.top] = v

    def run(self, body):
        pc = 0; u = self.ufs
        while pc < len(body):
            op = body[pc]; pc += 1
            if op == 0x5b: continue
            if op == 0x5f: self.push(ZERO); continue
            if 0x60 <= op <= 0x7f:
                n = op - 0x5f; self.push(BV(int.from_bytes(body[pc:pc + n], 'big'))); pc += n; continue
            if 0x80 <= op <= 0x8f: self.push(self.peek(self.top - (op - 0x80))); continue
            if 0x90 <= op <= 0x9f:
                k = op - 0x8f; a = self.peek(self.top); b = self.peek(self.top - k)
                self.stk[self.top] = b; self.stk[self.top - k] = a; continue
            if op == 0x50: self.pop(); continue
            if op in (0x15, 0x19):
                a = self.pop(); self.push(boolw(a == 0) if op == 0x15 else ~a); continue
            if op in BIN:
                a = self.pop(); b = self.pop(); self.push(BIN[op](a, b, u)); continue
            if op == 0x09:
                a = self.pop(); b = self.pop(); n = self.pop(); self.push(u.mulmod(a, b, n)); continue
            if op == 0x54:
                k = self.pop(); v = z3.Select(self.storage, k); self.events.append(('sload', k, v)); self.push(v); continue
            if op == 0x55:
                k = self.pop(); v = self.pop(); self.storage = z3.Store(self.storage, k, v); self.events.append(('sstore', k, v)); continue
            if op == 0x5c:
                if 'tstorage' not in self.env: raise Unsupported('no transient storage')
                k = self.pop(); v = z3.Select(self.env['tstorage'], k); self.events.append(('tload', k, v)); self.push(v); continue
            if op in (0x33, 0x34, 0x36):
                nm = {0x33: 'caller', 0x34: 'callvalue', 0x36: 'calldatasize'}[op]
                if nm not in self.env: raise Unsupported('no environment word %s' % nm)
                self.push(self.env[nm]); continue
            raise Unsupported('opcode 0x%02x at offset %d' % (op, pc - 1))
        return self


def _shl(s, v, u): return z3.If(z3.ULT(s, BV(256)), v << s, ZERO)
def _shr(s, v, u): return z3.If(z3.ULT(s, BV(256)), z3.LShR(v, s), ZERO)
def _sar(s, v, u): return z3.If(z3.ULT(s, BV(256)), v >> s, z3.If(v < 0, BV(-1), ZERO))
def _signext(k, x, u):
    r = x
    for i in range(30, -1, -1):
        bits = 8 * (i + 1)
        r = z3.If(k == BV(i), z3.SignExt(W - bits, z3.Extract(bits - 1, 0, x)), r)
    return r
def _byte(i, x, u):
    r = ZERO
    for k in range(32):
        r = z3.If(i == BV(k), z3.ZeroExt(W - 8, z3.Extract(255 - 8 * k, 248 - 8 * k, x)), r)
    return r


BIN = {
    0x01: lambda a, b, u: a + b,
    0x02: lambda a, b, u: u.mul(a, b),
    0x03: lambda a, b, u: a - b,
    0x04: lambda a, b, u: u.div(a, b),
    0x06: lambda a, b, u: z3.If(b == 0, ZERO, z3.URem(a, b)),
    0x0b: _signext,
    0x10: lambda a, b, u: boolw(z3.ULT(a, b)),
    0x11: lambda a, b, u: boolw(z3.UGT(a, b)),
    0x12: lambda a, b, u: boolw(a < b),
    0x13: lambda a, b, u: boolw(a > b),
    0x14: lambda a, b, u: boolw(a == b),
    0x16: lambda a, b, u: a & b,
    0x17: lambda a, b, u: a | b,
    0x18: lambda a, b, u: a ^ b,
    0x1a: _byte,
    0x1b: _shl, 0x1c: _shr, 0x1d: _sar,
}
