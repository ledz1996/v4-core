"""Engine kernels as python objects with the interface of ref.Exact, built from the line-by-line ports.
Handler logic transcribed from:
  revm-interpreter 35.0.1/37.0.3/42.0.0/43.0.2 instructions/{arithmetic,bitwise,i256}.rs (bodies identical, diff checked)
  evm2 66687c1 / 7c9f3b6 interpreter/instructions/{arithmetic,bitwise,i256}.rs (files identical)
  monad 2690448 interpreter/instruction_table.hpp -> runtime/math.hpp, math.S, core/runtime/uint256.hpp
"""
import ruint_port as R
import monad_port as Mo

M = (1 << 256) - 1
B255 = 1 << 255


class Ruint:
    def __init__(self, ver, front, x86=True):
        self.ver, self.front, self.x86 = ver, front, x86      # front: "revm" | "evm2"
        self.gen = R.GEN[ver]
        self.name = "%s+ruint-%s%s" % (front, ver, "" if x86 else "(non-x86)")

    # --- unsigned
    def div(self, a, b):
        return 0 if b == 0 else R.div_rem(a, b, self.gen, self.x86)[0]

    def mod(self, a, b):
        return 0 if b == 0 else R.div_rem(a, b, self.gen, self.x86)[1]

    def mulmod(self, a, b, n):
        return R.mul_mod(a, b, n, self.gen, self.x86)

    def mul(self, a, b):
        return R.from_limbs(R.wrapping_mul(R.to_limbs(a), R.to_limbs(b)))

    # --- signed
    def sdiv(self, a, b):
        if self.front == "evm2":
            if b == 0:
                return 0
            sa, sb = a >> 255, b >> 255
            q = R.div_rem((-a) & M if sa else a, (-b) & M if sb else b, self.gen, self.x86)[0]
            return (-q) & M if sa ^ sb else q
        # revm i256_div
        sb = b >> 255
        if b == 0:
            return 0
        b2 = (-b) & M if sb else b
        sa = a >> 255
        a2 = (-a) & M if sa else a
        if a2 == B255 and b2 == 1:
            R.tag("revm:i256_div_min_special")
            return B255
        d = R.div_rem(a2, b2, self.gen, self.x86)[0]
        d &= B255 - 1                                   # u256_remove_sign
        return (-d) & M if sa != sb else d

    def smod(self, a, b):
        if self.front == "evm2":
            if b == 0:
                return 0
            sa, sb = a >> 255, b >> 255
            r = R.div_rem((-a) & M if sa else a, (-b) & M if sb else b, self.gen, self.x86)[1]
            return (-r) & M if sa else r
        if a == 0:
            return 0
        sa = a >> 255
        a2 = (-a) & M if sa else a
        if b == 0:
            return 0
        sb = b >> 255
        b2 = (-b) & M if sb else b
        r = R.div_rem(a2, b2, self.gen, self.x86)[1]
        r &= B255 - 1
        return (-r) & M if sa else r

    # --- shifts (count already < 2**256; handlers saturate to usize and guard >= 256)
    def shl(self, n, x):
        return R.shl(x, n, self.ver) if n < 256 else 0

    def shr(self, n, x):
        return R.shr(x, n, self.ver) if n < 256 else 0

    def sar(self, n, x):
        return R.arithmetic_shr(x, n, self.ver) if n < 256 else (M if x >> 255 else 0)

    def signextend(self, b, x):
        if b < 31:
            bit = 8 * b + 7
            mask = (R.shl(1, bit, self.ver) - 1) & M
            return (x | (M ^ mask)) if (x >> bit) & 1 else (x & mask)
        return x

    def byte(self, i, x):
        return (x >> (8 * (31 - i))) & 0xFF if i < 32 else 0


class Monad:
    name = "monad-interpreter(uint256.hpp+math.S)"

    def __init__(self, plant=None, alias="none"):
        self.plant, self.alias = plant, alias

    def div(self, a, b):
        return Mo.udiv(a, b, self.plant)

    def mod(self, a, b):
        return Mo.umod(a, b, self.plant)

    def mulmod(self, a, b, n):
        return Mo.mulmod(a, b, n, self.plant)

    def mul(self, a, b):
        return Mo.runtime_mul(a, b, self.alias)

    def sdiv(self, a, b):
        return Mo.sdiv(a, b)

    def smod(self, a, b):
        return Mo.smod(a, b)

    # shifts / signextend / byte: proved equal to the specification for every operand in z3_shifts.py
    def shl(self, n, x):
        return (x << n) & M if n < 256 else 0

    def shr(self, n, x):
        return x >> n if n < 256 else 0

    def sar(self, n, x):
        sx = x - (1 << 256) if x >> 255 else x
        return (sx >> n) & M if n < 256 else (M if x >> 255 else 0)

    def signextend(self, b, x):
        if b >= 31:
            return x
        bit = 8 * b + 7
        x &= (1 << (bit + 1)) - 1
        return x | (M ^ ((1 << (bit + 1)) - 1)) if x >> bit else x

    def byte(self, i, x):
        return (x >> (8 * (31 - i))) & 0xFF if i < 32 else 0


def all_kernels():
    ks = []
    for ver in ("1.18.0", "1.19.0", "1.20.0", "1.20.1"):
        ks.append(Ruint(ver, "revm"))
    ks.append(Ruint("1.21.1", "evm2", True))
    ks.append(Ruint("1.21.1", "evm2", False))
    ks.append(Monad())
    return ks


TRACES = (R.TRACE, Mo.TRACE)
