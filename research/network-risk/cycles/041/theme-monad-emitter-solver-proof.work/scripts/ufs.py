"""Cycle 41. The only code the x86 translator (x86z3.py) and the EVM translator (evmz3.py) share: the names of the
runtime helpers as z3 functions. In 'uf' mode MUL, MULMOD and DIV are uninterpreted functions on 256 bit words, so a
proof says 'the stream equals the bytecode if each helper returns what the opcode returns'. In 'concrete' mode they are
the mathematical operations as z3 terms, used when a term is evaluated on operands for the comparison with the CPU."""
import z3

W = 256


class UFs:
    def __init__(self, mode='uf'):
        self.mode = mode
        B = z3.BitVecSort(W)
        self.MULF = z3.Function('MULF', B, B, B)
        self.MULMODF = z3.Function('MULMODF', B, B, B, B)
        self.DIVF = z3.Function('DIVF', B, B, B)
        self.apps = []          # every application made, for commutativity instances
        # the 64x64 -> 128 bit product of mulx and the 32 bit product of imul r32, as the compiler's inline MULMOD by a
        # literal power of two uses them; uninterpreted in 'uf' mode so that equal operands give equal products by
        # congruence and no solver has to compare two multiplier circuits
        self.MUL64F = z3.Function('MUL64F', z3.BitVecSort(64), z3.BitVecSort(64), z3.BitVecSort(128))
        self.MUL32F = z3.Function('MUL32F', z3.BitVecSort(32), z3.BitVecSort(32), z3.BitVecSort(32))

    def mul(self, a, b):
        if self.mode == 'concrete': return a * b
        self.apps.append(('mul', a, b))
        return self.MULF(a, b)

    def mulmod(self, a, b, n):
        if self.mode == 'concrete':
            p = z3.URem(z3.ZeroExt(W, a) * z3.ZeroExt(W, b), z3.ZeroExt(W, n))
            return z3.If(n == 0, z3.BitVecVal(0, W), z3.Extract(W - 1, 0, p))
        self.apps.append(('mulmod', a, b, n))
        return self.MULMODF(a, b, n)

    def div(self, a, b):
        if self.mode == 'concrete':
            return z3.If(b == 0, z3.BitVecVal(0, W), z3.UDiv(a, b))
        self.apps.append(('div', a, b))
        return self.DIVF(a, b)

    def mul64(self, a, b):
        if self.mode == 'concrete': return z3.ZeroExt(64, a) * z3.ZeroExt(64, b)
        self.apps.append(('mul64', a, b))
        return self.MUL64F(a, b)

    def mul32(self, a, b):
        if self.mode == 'concrete': return a * b
        self.apps.append(('mul32', a, b))
        return self.MUL32F(a, b)

    def commutativity(self):
        """MUL and MULMOD are symmetric in their first two arguments; one instance per application."""
        out = []
        for ap in self.apps:
            if ap[0] == 'mul': out.append(self.MULF(ap[1], ap[2]) == self.MULF(ap[2], ap[1]))
            elif ap[0] == 'mulmod': out.append(self.MULMODF(ap[1], ap[2], ap[3]) == self.MULMODF(ap[2], ap[1], ap[3]))
            elif ap[0] == 'mul64': out.append(self.MUL64F(ap[1], ap[2]) == self.MUL64F(ap[2], ap[1]))
            elif ap[0] == 'mul32': out.append(self.MUL32F(ap[1], ap[2]) == self.MUL32F(ap[2], ap[1]))
        return out
