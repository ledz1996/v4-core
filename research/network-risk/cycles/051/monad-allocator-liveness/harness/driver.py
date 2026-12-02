"""Drive the allocator port (alloc.py) over the PoolManager's real basic blocks, opcode by opcode.

Lowerings ported at allocation level from category-labs/monad @ 2690448babbf emitter.cpp (line = C++ definition):
  PUSH/DUP/SWAP/POP (2389-2412), ADD/SUB (2456/2499 + get_general_dest_and_source 5723, prepare 5643,
  order index 1781), AND/OR/XOR (2747/2808/2871 + get_avx_or_general_arguments_commutative 6061, prepare 5917),
  EQ (2912), ISZERO (2967-3027), LT/GT (4008), SLT/SGT (4054, issigned 3030), NOT (3065, get_una_arguments 5872),
  SHL/SHR/SAR by literal (2621-2690, shift_by_literal 5169, 4944, 5082), SIGNEXTEND by literal (2592, 4555, 4492),
  MLOAD/MSTORE (3344-3373, touch_memory 6276, is_bounded_by_bits 6197, read_mem_be 2346, mov_stack_elem_to_mem_be
  2360), runtime calls (call_runtime_impl 3476, RuntimeImpl::pass 474, call_impl 483) for KECCAK256, TLOAD, TSTORE,
  SLOAD, SSTORE, CALL, STATICCALL, DELEGATECALL, LOGn, MUL (spill_avx=false), DIV/MOD/... , JUMP (3488), JUMPI
  (3499, jumpi_comparison 3768, jumpi_spill_fallthrough_stack 3824, jumpi_keep_fallthrough_stack 3869,
  jump_stack_elem_dest 3590, non_literal_jump_dest_operand 3635, jump_non_literal_dest 3669), FallThrough (3522),
  RETURN/REVERT (3573), write_to_final_stack_offsets (1384, in alloc.py).
Generic lowering (abstraction, marked GENERIC in the output): BYTE, non-literal shifts and SIGNEXTEND, CALLDATALOAD,
  context reads, EXP and the remaining ops: discharge with operands reserved, read every operand from a recorded
  location (checked), result in alloc_general_reg (spill emitted), operands dropped.

usage: python3 -I driver.py <PoolManager.json> <out.json> [--fault NAME] [--synthetic N] [--seed S]
"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alloc import Stack, Violation, fresh, VOLATILE_GENERAL_REG
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "p050"))
from sites_ledger import blocks_of, OPS

W = (1 << 256) - 1


def s256(x):
    return x - (1 << 256) if x >> 255 else x


def bounded32(x):
    s = x - (1 << 64) if x >> 63 else x
    return -(1 << 31) <= s <= (1 << 31) - 1


def lit_bounded(v):          # is_literal_bounded: every limb fits sign-extended int32
    return all(bounded32((v >> (64 * i)) & ((1 << 64) - 1)) for i in range(4))


RUNTIME = {"KECCAK256", "TLOAD", "TSTORE", "SLOAD", "SSTORE", "CALL", "STATICCALL", "DELEGATECALL", "CALLCODE",
           "LOG0", "LOG1", "LOG2", "LOG3", "LOG4", "BALANCE", "EXTCODESIZE", "EXTCODEHASH", "EXTCODECOPY",
           "CALLDATACOPY", "CODECOPY", "RETURNDATACOPY", "BLOCKHASH", "SELFBALANCE", "BLOBHASH", "MCOPY",
           "CREATE", "CREATE2", "DIV", "SDIV", "MOD", "SMOD", "ADDMOD", "MULMOD", "EXP", "MUL"}


class Emitter:
    def __init__(self, faults=()):
        self.S = Stack(faults)
        self.keep = False
        self.folds = []
        self.generic_counts = {}
        self.dead = False
        self.events = {}

    # ------------------------------------------------------------------ helpers
    def ev(self, k):
        self.events[k] = self.events.get(k, 0) + 1

    def push_new(self, e):
        self.S.push(e)

    def fold(self, name, args, res):
        self.folds.append((self.S.where, name, [hex(a) for a in args], hex(res & W)))
        self.S.push_literal(res & W)

    # ------------------------------------------------------------------ ADD / SUB
    def order_index(self, e, live):                       # 1781
        S = self.S
        if e.g is not None:
            l = S.is_live(e, live)
            if e.lit is not None:
                if not l:
                    return 2
                if e.a is not None or e.so is not None:
                    return 3
                return 5
            if not l:
                return 0
            if e.a is not None or e.so is not None:
                return 1
            return 4
        if e.lit is not None:
            return 9 if lit_bounded(e.lit) else 6
        if e.so is not None:
            return 7
        return 8

    def prepare_general(self, comm, dst, src, live):      # 5643
        S = self.S
        o1, o2 = dst, src
        S.reserve(o1, o2)
        try:
            if dst is src:
                if dst.g is None:
                    S.mov_stack_elem_to_general_reg(dst)
                return dst, "G", src, "G"
            if comm:
                if self.order_index(src, live) < self.order_index(dst, live):
                    dst, src = src, dst
            if dst.g is None:
                if dst.lit is not None:
                    S.mov_literal_to_general_reg(dst)
                elif dst.so is not None:
                    S.mov_stack_offset_to_general_reg(dst)
                else:
                    S.mov_avx_reg_to_general_reg(dst)
            if src.g is not None:
                return dst, "G", src, "G"
            if src.lit is not None and lit_bounded(src.lit):
                return dst, "G", src, "L"
            if src.so is not None:
                return dst, "G", src, "S"
            if src.lit is not None:
                return dst, "G", src, "L"
            S.mov_avx_reg_to_stack_offset(src)
            return dst, "G", src, "S"
        finally:
            S.unreserve(o1, o2)          # RegReserv destructors of the original arguments

    def get_general(self, comm, pre_dst, pre_src, live=()):   # 5723
        S = self.S
        dst, dl, src, sl = self.prepare_general(comm, pre_dst, pre_src, live)
        S.reserve(dst, src)
        dtag = dst.tag
        nd = S.release_general_reg(dst, live)
        # general_bin_instr reads the destination register (now owned by nd) and the source location
        if S.M.g[nd.g] != dtag and not dst.pending:
            S.flag("bin dst register %d holds %r, expected %r" % (nd.g, S.M.g[nd.g], dtag))
        if src is not dst:
            self.read_src(src, sl)
        S.unreserve(dst, src)
        if dst is src:
            return nd, dl, nd, sl, [nd]
        return nd, dl, src, sl, [nd]

    def read_src(self, src, loc):
        S = self.S
        if loc == "G":
            S._rd("g", src.g, src, "src gpr")
        elif loc == "A":
            S._rd("a", src.a, src, "src avx")
        elif loc == "S":
            S._rd("m", src.so[0], src, "src stack offset")

    def op_addsub(self, name):
        S = self.S
        a, b = S.pop(), S.pop()
        try:
            if name == "ADD":
                if a.lit is not None and b.lit is not None:
                    return self.fold("ADD", [a.lit, b.lit], a.lit + b.lit)
                if a.lit == 0:
                    return S.push(S.hold(b))
                if b.lit == 0:
                    return S.push(S.hold(a))
            else:
                if a.lit is not None and b.lit is not None:
                    return self.fold("SUB", [a.lit, b.lit], a.lit - b.lit)
                if a.lit is None and b.lit == 0:
                    return S.push(S.hold(a))
            S.reserve(a, b)
            S.discharge()
            S.unreserve(a, b)
            nd, dl, src, sl, tmp = self.get_general(name == "ADD", a, b, ())
            S.define(nd)
            S.push(nd)
        finally:
            S.drop(a)
            S.drop(b)

    # ------------------------------------------------------------------ AND / OR / XOR / EQ
    def prepare_avx_or_general(self, dst, src, live):     # 5917
        S = self.S
        if dst is src:
            if dst.a is not None:
                return dst, "A", src, "A"
            if dst.g is not None:
                return dst, "G", src, "G"
            if dst.lit is not None:
                S.mov_literal_to_avx_reg(dst)
                return dst, "A", src, "A"
            if dst.so[1] == "GprReg":
                S.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "G"
            S.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "A"
        if dst.a is not None and src.a is not None:
            return dst, "A", src, "A"
        if dst.a is not None and src.lit is not None:
            return dst, "A", src, "L"
        if dst.lit is not None and src.a is not None:
            return src, "A", dst, "L"
        if dst.a is not None and src.so is not None:
            return dst, "A", src, "S"
        if dst.so is not None and src.a is not None:
            return src, "A", dst, "S"
        if dst.lit is not None and src.so is not None:
            S.mov_literal_to_avx_reg(dst)
            return dst, "A", src, "S"
        if dst.so is not None and src.lit is not None:
            S.mov_literal_to_avx_reg(src)
            return src, "A", dst, "S"
        if dst.so is not None and src.so is not None:
            if dst.so[1] == "GprReg" or src.so[1] == "GprReg":
                S.mov_stack_offset_to_general_reg(dst)
                return dst, "G", src, "S"
            S.mov_stack_offset_to_avx_reg(dst)
            return dst, "A", src, "S"
        return self.prepare_general(True, dst, src, live)

    def get_avx_or_general(self, pre_dst, pre_src, live=()):   # 6061
        S = self.S
        S.reserve(pre_dst, pre_src)
        dst, dl, src, sl = self.prepare_avx_or_general(pre_dst, pre_src, live)
        S.unreserve(pre_dst, pre_src)
        S.reserve(dst, src)
        try:
            dtag, stag = dst.tag, src.tag
            if dl == "G":
                nd = S.release_general_reg(dst, live)
                if S.M.g[nd.g] != dtag:
                    S.flag("logic dst register %d holds %r, expected %r" % (nd.g, S.M.g[nd.g], dtag))
                if src is not dst:
                    self.read_src(src, sl)
                return nd, "G"
            ar, sa = dst.a, (src.a if sl == "A" else None)
            if S.is_live(dst, live):
                if not S.is_live(src, live) and sl == "A":
                    n = S.release_avx_reg_stack(src)
                else:
                    n = S.alloc_avx_reg()
            else:
                n = S.release_avx_reg_stack(dst)
            # vpand/vpor/vpxor dst <- left, right: read after the allocation
            if S.M.a[ar] != dtag:
                S.flag("logic left avx %d holds %r, expected %r" % (ar, S.M.a[ar], dtag))
            if src is not dst:
                if sl == "A":
                    if S.M.a[sa] != stag:
                        S.flag("logic right avx %d holds %r, expected %r" % (sa, S.M.a[sa], stag))
                elif sl == "S":
                    S._rd("m", src.so[0], src, "logic right mem")
            return n, "A"
        finally:
            S.unreserve(dst, src)

    def op_logic(self, name):
        S = self.S
        a, b = S.pop(), S.pop()
        try:
            if name == "XOR" and a is b:
                return S.push_literal(0)
            if a.lit is not None and b.lit is not None:
                f = {"AND": a.lit & b.lit, "OR": a.lit | b.lit, "XOR": a.lit ^ b.lit}[name]
                return self.fold(name, [a.lit, b.lit], f)
            for x, y in ((a, b), (b, a)):
                if x.lit is not None:
                    if name == "AND" and x.lit == W:
                        return S.push(S.hold(y))
                    if name == "AND" and x.lit == 0:
                        return S.push_literal(0)
                    if name == "OR" and x.lit == 0:
                        return S.push(S.hold(y))
                    if name == "OR" and x.lit == W:
                        return S.push_literal(W)
                    if name == "XOR" and x.lit == 0:
                        return S.push(S.hold(y))
            S.reserve(a, b)
            S.discharge()
            S.unreserve(a, b)
            n, _ = self.get_avx_or_general(a, b, ())
            S.define(n)
            S.push(n)
        finally:
            S.drop(a)
            S.drop(b)

    def op_eq(self):
        S = self.S
        a, b = S.pop(), S.pop()
        try:
            if a is b:
                return S.push_literal(1)
            if a.lit is not None and b.lit is not None:
                return self.fold("EQ", [a.lit, b.lit], int(a.lit == b.lit))
            if a.lit == 0:
                return self.push_iszero(b)
            if b.lit == 0:
                return self.push_iszero(a)
            S.reserve(a, b)
            S.discharge()
            S.unreserve(a, b)
            n, _ = self.get_avx_or_general(a, b, ())
            S.define(n)
            S.drop(n)                       # dst only feeds the flags
            S.push_deferred_comparison("Equal")
        finally:
            S.drop(a)
            S.drop(b)

    # ------------------------------------------------------------------ ISZERO (2967)
    def get_una(self, mutated, dst, live):                # 5872
        S = self.S
        S.reserve(dst)
        try:
            if dst.a is None:
                if dst.g is not None:
                    if not mutated:
                        return S.hold(dst), S.hold(dst), "G"
                    S._rd("g", dst.g, dst, "una gpr")
                    n = S.release_general_reg(dst, live)
                    return n, S.hold(n), "G"
                if dst.so[1] == "GprReg":
                    S.mov_stack_offset_to_general_reg(dst)
                    if not mutated:
                        return S.hold(dst), S.hold(dst), "G"
                    n = S.release_general_reg(dst, live)
                    return n, S.hold(n), "G"
                S.mov_stack_offset_to_avx_reg(dst)
            if not mutated:
                return S.hold(dst), S.hold(dst), "A"
            S._rd("a", dst.a, dst, "una avx")
            if not S.is_live(dst, live):
                n = S.release_avx_reg_stack(dst)
                return n, S.hold(n), "A"
            n = S.alloc_avx_reg()
            return n, S.hold(dst), "A"
        finally:
            S.unreserve(dst)

    def push_iszero(self, e):
        S = self.S
        if e.lit is not None:
            return self.fold("ISZERO", [e.lit], int(e.lit == 0))
        neg = S.negate_if_deferred_comparison(e)
        if neg is not None:
            S.push(neg)
            return
        S.reserve(e)
        S.discharge()
        S.unreserve(e)
        l, r, loc = self.get_una(False, e, ())
        if loc == "A":
            S._rd("a", l.a, l, "iszero vptest")
        else:
            S._rd("g", l.g, l, "iszero or")
            if not S.is_live(l, ()):
                S.w_g(l.g, ("garbage", "iszero-or-reduce"))       # or_ into gpq[0], gpq[2]
                self.ev("iszero destructive or on non-live gpr")
        S.drop(l)
        S.drop(r)
        S.push_deferred_comparison("Equal")

    def op_iszero(self):
        S = self.S
        e = S.pop()
        try:
            self.push_iszero(e)
        finally:
            S.drop(e)

    # ------------------------------------------------------------------ LT / GT / SLT / SGT (4008/4054)
    def op_cmp(self, name):
        S = self.S
        a, b = S.pop(), S.pop()
        try:
            signed = name in ("SLT", "SGT")
            pre_dst, pre_src = (a, b) if name in ("LT", "SLT") else (b, a)
            if pre_dst is pre_src:
                return S.push_literal(0)
            if pre_dst.lit is not None and pre_src.lit is not None:
                if signed:
                    return self.fold(name, [a.lit, b.lit], int(s256(pre_dst.lit) < s256(pre_src.lit)))
                return self.fold(name, [a.lit, b.lit], int(pre_dst.lit < pre_src.lit))
            if not signed:
                S.reserve(pre_dst, pre_src)
                S.discharge()
                S.unreserve(pre_dst, pre_src)
            created = []
            if pre_dst.lit is not None:
                ne = S.new_elem()
                ne.lit = (pre_dst.lit + 1) & W
                ne.tag = ("lit", ne.lit)
                created.append(ne)
                pre_dst, pre_src = pre_src, ne
            if not signed and pre_src.lit == 0:
                for x in created:
                    S.drop(x)
                return S.push_literal(0)
            if signed and pre_src.lit == 1 << 255:
                for x in created:
                    S.drop(x)
                return S.push_literal(0)
            if signed and pre_src.lit == 0:
                dc = (S.dc_e, S.dc_ne)
                if pre_dst is dc[0] or pre_dst is dc[1]:
                    for x in created:
                        S.drop(x)
                    return S.push_literal(1 if created else 0)
                S.reserve(pre_dst)
                S.discharge()
                S.unreserve(pre_dst)
                S.val_of(pre_dst, "issigned")
                for x in created:
                    S.drop(x)
                return S.push_deferred_comparison("Less")
            if signed:
                S.reserve(pre_dst, pre_src)
                S.discharge()
                S.unreserve(pre_dst, pre_src)
            nd, dl, src, sl, tmp = self.get_general(False, pre_dst, pre_src, ())
            S.w_g(nd.g, ("garbage", "cmp/sbb"))     # sbb writes dst limbs 1..3
            nd.pending = True
            S.drop(nd)
            for x in created:
                S.drop(x)
            S.push_deferred_comparison("Below")
        finally:
            S.drop(a)
            S.drop(b)

    # ------------------------------------------------------------------ NOT (3065)
    def op_not(self):
        S = self.S
        e = S.pop()
        try:
            if e.lit is not None:
                return self.fold("NOT", [e.lit], e.lit ^ W)
            S.reserve(e)
            S.discharge()
            S.unreserve(e)
            left, right, loc = self.get_una(True, e, ())
            if loc == "A":
                S._rd("a", right.a, right, "not src") if right is not left else None
                if S.free_avx:
                    t = S.alloc_avx_reg()
                    S.w_a(t.a, ("lit", W))
                    S.drop(t)
            S.define(left)
            S.drop(right)
            S.push(left)
        finally:
            S.drop(e)

    # ------------------------------------------------------------------ shifts (2621-2690, 5169)
    def op_shift(self, name):
        S = self.S
        sh, v = S.pop(), S.pop()
        try:
            if sh.lit is not None and v.lit is not None:
                i, x = sh.lit, v.lit
                if name == "SHL":
                    r = (x << i) & W if i < 256 else 0
                elif name == "SHR":
                    r = x >> i if i < 256 else 0
                else:
                    r = (s256(x) >> min(i, 255)) & W
                return self.fold(name, [i, x], r)
            if sh.lit is None:
                if v.lit is not None and (v.lit == 0):
                    return S.push(S.hold(v))
                return self.generic_vals(name, [S.hold(sh), S.hold(v)])
            k = sh.lit
            if k >= 256:
                if name in ("SHL", "SHR"):
                    return S.push_literal(0)
                k = 256
            elif k == 0:
                return S.push(S.hold(v))
            S.reserve(v)
            S.discharge()
            S.unreserve(v)
            if v.a is not None:                              # shift_avx_reg_by_literal 5082
                S.reserve(v)
                S._rd("a", v.a, v, "shift avx src")
                res = S.alloc_avx_reg()
                S.reserve(res)
                tmps = []
                if k != 256:
                    for _ in range(2 + (name == "SAR")):
                        t = S.alloc_avx_reg()
                        S.reserve(t)
                        S.w_a(t.a, ("garbage", "shift tmp"))
                        tmps.append(t)
                S._rd("a", v.a, v, "shift avx src after temps")
                S.define(res)
                for t in tmps:
                    S.unreserve(t)
                    S.drop(t)
                S.unreserve(res)
                S.unreserve(v)
                S.push(res)
                return
            # shift_general_reg_or_stack_offset_by_literal 4944
            if v.g is not None:
                S._rd("g", v.g, v, "shift gpr src")
                dst = S.alloc_or_release_general_reg(v, ())
                S._rd("g", v.g, v, "shift gpr src after alloc") if v.g is not None and v.g != dst.g else None
            else:
                S._rd("m", v.so[0], v, "shift mem src")
                dst = S.alloc_general_reg()
                S._rd("m", v.so[0], v, "shift mem src after alloc")
            S.define(dst)
            S.push(dst)
        finally:
            S.drop(sh)
            S.drop(v)

    # ------------------------------------------------------------------ SIGNEXTEND (2592)
    def op_signextend(self):
        S = self.S
        ix, src = S.pop(), S.pop()
        try:
            if ix.lit is not None and src.lit is not None:
                i, x = ix.lit, src.lit
                if i < 31:
                    bit = 8 * i + 7
                    x &= (1 << (bit + 1)) - 1
                    if x >> bit:
                        x |= W ^ ((1 << (bit + 1)) - 1)
                return self.fold("SIGNEXTEND", [ix.lit, src.lit], x)
            S.reserve(ix, src)
            S.discharge()
            S.unreserve(ix, src)
            if ix.lit is None:
                return self.generic_vals("SIGNEXTEND", [S.hold(ix), S.hold(src)], discharged=True)
            if ix.lit >= 31:
                return S.push(S.hold(src))
            if src.a is not None:                            # 4492
                S.reserve(src)
                S._rd("a", src.a, src, "signextend avx src")
                dst = S.alloc_avx_reg()
                S.reserve(dst)
                t = S.alloc_avx_reg()
                S.w_a(t.a, ("garbage", "shuffle mask"))
                S._rd("a", src.a, src, "signextend avx src (blend)")
                S.define(dst)
                S.drop(t)
                S.unreserve(dst)
                S.unreserve(src)
                return S.push(dst)
            if src.g is not None:                            # 4555
                S._rd("g", src.g, src, "signextend gpr src")
                dst = S.alloc_or_release_general_reg(src, ())
            else:
                dst = S.alloc_general_reg()
                S._rd("m", src.so[0], src, "signextend mem src")
            S.define(dst)
            S.push(dst)
        finally:
            S.drop(ix)
            S.drop(src)

    # ------------------------------------------------------------------ memory (3344, 6276)
    def is_bounded(self, e, live):                          # 6197
        S = self.S
        if e.lit is not None:
            return ("lit", e.lit) if e.lit < (1 << 28) else None
        if e.g is not None:
            S._rd("g", e.g, e, "is_bounded_by_bits gpr")
            if not S.is_live(e, live):
                S.w_g(e.g, ("garbage", "is_bounded_by_bits destructive"))
                self.ev("is_bounded destructive on non-live gpr")
            return ("reg",)
        if e.a is not None:
            S._rd("a", e.a, e, "is_bounded_by_bits avx")
            return ("reg",)
        S._rd("m", e.so[0], e, "is_bounded_by_bits mem")
        return ("reg",)

    def touch_memory(self, off, size, live=()):
        """takes ownership of off (StackElemRef passed by value)"""
        S = self.S
        S.reserve(off)
        S.discharge()
        S.unreserve(off)
        if off.lit is None:
            if off.touched >= size:
                S.val_of(off, "touched offset low64")
                S.drop(off)
                return True
            off.touched = size
        r = self.is_bounded(off, live)
        S.drop(off)                  # is_bounded_by_bits takes the offset by value
        if r is None:
            return False
        S.release_volatile_general_reg(live)
        S.spill_avx_reg_range(5)
        # monad_vm_runtime_increase_memory_raw_*: scratch rdi,rsi,rcx,rdx (group 2) and ymm5..ymm15
        S.w_g(VOLATILE_GENERAL_REG, ("garbage", "increase_memory_raw"))
        for i in range(5, 16):
            S.w_a(i, ("garbage", "increase_memory_raw"))
        return True

    def op_mload(self):
        S = self.S
        off = S.pop()
        ok = self.touch_memory(off, 32)
        if not ok:
            return S.push_literal(0)
        if S.free_gen:
            d = S.alloc_general_reg()
        else:
            d = S.alloc_avx_reg()
        S.define(d)
        S.push(d)

    def op_mstore(self, name="MSTORE"):
        S = self.S
        off = S.pop()
        ok = self.touch_memory(off, 32 if name == "MSTORE" else 1)
        v = S.pop()
        try:
            if not ok:
                return
            if v.lit is not None:
                if name == "MSTORE":
                    t = S.alloc_avx_reg()
                    S.w_a(t.a, ("lit-bswap", v.lit))
                    S.drop(t)
            elif v.g is not None:
                S._rd("g", v.g, v, "mstore gpr value")
            else:
                S.reserve(v)
                if name == "MSTORE":
                    t = S.alloc_avx_reg()
                    S.val_of(v, "mstore value bswap src")
                    S.w_a(t.a, ("garbage", "bswap"))
                    S.drop(t)
                else:
                    if v.a is not None:
                        S._rd("a", v.a, v, "mstore8 avx")
                    else:
                        if S.free_gen:
                            t = S.alloc_general_reg()
                        else:
                            t = S.alloc_avx_reg()
                        S._rd("m", v.so[0], v, "mstore8 mem")
                        S.drop(t)
                S.unreserve(v)
        finally:
            S.drop(v)

    # ------------------------------------------------------------------ runtime calls (3476, 474, 483)
    def call_runtime(self, name, n_in, has_result, spill_avx=True):
        S = self.S
        S.discharge()
        S.spill_caller_save_regs(spill_avx)
        args = []
        for _ in range(n_in):
            e = S.pop()
            if e.so is None and e.lit is None:
                S.mov_stack_elem_to_stack_offset(e)
            args.append(e)
        # the runtime function reads its arguments through pointers during the call; the explicit arguments
        # are cleared (and their offsets possibly freed) before the call is made (call_impl 512)
        arg_vals = []
        for e in args:
            if e.so is not None:
                arg_vals.append((e.so[0], e.tag, repr(e)))
            else:
                arg_vals.append((None, e.tag, repr(e)))
        for e in args:
            S.drop(e)
        res = None
        if has_result:
            res = S.alloc_stack_offset(S.top + 1, "GprReg")
        # the call: read arguments (alias-safe runtime functions read all inputs before writing the result)
        for off, tag, r in arg_vals:
            if off is not None and S.M.mem.get(off) != tag:
                S.flag("runtime %s reads arg %s at offset %d: holds %r" % (name, r, off, S.M.mem.get(off)))
        # clobbers: caller-save gpr groups 1, 2 (rax too); ymm all if vzeroupper/C call
        for g in (1, 2):
            S.w_g(g, ("garbage", "runtime call " + name))
        if spill_avx:
            for i in range(16):
                S.w_a(i, ("garbage", "runtime call " + name))
        else:
            # monad_vm_runtime_mul (math.S): writes r8-r11 (group 1), rcx, rdx (group 2); no vector register
            pass
        if res is not None:
            S.w_m(res.so[0], res.tag)
            if any(off == res.so[0] for off, _, _ in arg_vals):
                self.ev("runtime %s result aliases a freed argument offset" % name)
            S.push(res)

    # ------------------------------------------------------------------ generic
    def generic_vals(self, name, ops, discharged=False):
        """ops already popped (caller owns refs); result in a fresh general register"""
        S = self.S
        self.generic_counts[name] = self.generic_counts.get(name, 0) + 1
        try:
            S.reserve(*ops)
            if not discharged:
                S.discharge()
            for e in ops:
                S.val_of(e, "generic " + name)
            d = S.alloc_general_reg()
            for e in ops:
                S.val_of(e, "generic %s after alloc" % name)
            S.unreserve(*ops)
            S.define(d)
            S.push(d)
        finally:
            for e in ops:
                S.drop(e)

    def generic(self, name, pops, pushes):
        S = self.S
        ops = [S.pop() for _ in range(pops)]
        if pushes:
            return self.generic_vals(name, ops)
        self.generic_counts[name] = self.generic_counts.get(name, 0) + 1
        try:
            S.reserve(*ops)
            S.discharge()
            for e in ops:
                S.val_of(e, "generic " + name)
            S.unreserve(*ops)
        finally:
            for e in ops:
                S.drop(e)

    def context_read(self, name):
        S = self.S
        d = S.alloc_general_reg()
        S.define(d)
        S.push(d)

    # ------------------------------------------------------------------ terminators
    def jumpi_comparison(self, cond, dest):                 # 3768
        S = self.S
        e, ne, comp = S.stack_discharge_dc()
        for x in (e, ne):
            if x is not None and (x is dest or x.is_on_stack()):
                S.reserve(cond, dest)
                S.discharge_deferred_comparison_elem(x)
                S.unreserve(cond, dest)
        if cond is e or cond is ne:
            return
        if cond.a is not None:
            S._rd("a", cond.a, cond, "jumpi vptest")
        elif cond.g is not None:
            S._rd("g", cond.g, cond, "jumpi or-reduce")
            if not S.is_live(cond, (dest,)):
                S.w_g(cond.g, ("garbage", "jumpi destructive or"))
        else:
            S.reserve(dest)
            S.mov_stack_offset_to_avx_reg(cond)
            S.unreserve(dest)
            S._rd("a", cond.a, cond, "jumpi vptest")

    def non_literal_jump_dest_operand(self, dest, live):    # 3635
        S = self.S
        spill = "none"
        op = None
        if dest.so is not None:
            if S.is_live(dest, live) or dest.so[0] <= S.top:
                if dest.g is None:
                    spill = S.revertible_mov_stack_offset_to_general_reg(dest)
            else:
                op = ("mem", dest.so[0], dest.tag)
        if dest.g is not None:
            op = ("gpr", dest.g, dest.tag)
        elif dest.so is None:
            S._rd("a", dest.a, dest, "jump dest avx to temp word")
            op = ("tempword", None, dest.tag)
        return op, spill

    def jump_stack_elem_dest(self, dest, live=()):          # 3590, takes ownership of dest
        S = self.S
        if dest.lit is not None:
            S.drop(dest)             # moved into literal_jump_dest_operand
            S.write_to_final_stack_offsets()
            return
        op, spill = self.non_literal_jump_dest_operand(dest, live)
        S.write_to_final_stack_offsets()
        # jump_non_literal_dest: read the destination operand after the final writes
        kind, loc, tag = op
        if kind == "gpr":
            S._rd("g", loc, None, "")
            if S.M.g[loc] != tag:
                S.flag("jump dest gpr %d clobbered by write_to_final: %r" % (loc, S.M.g[loc]))
        elif kind == "mem":
            if S.M.mem.get(loc) != tag:
                S.flag("jump dest mem %d clobbered: %r" % (loc, S.M.mem.get(loc)))
        if spill != "none":
            if spill is not None:
                S.move_general_reg(dest, spill)
                spill.remove_stack_offset()
            else:
                dest.remove_general_reg()
        S.drop(dest)

    def snapshot_locs(self):
        S = self.S
        return {e.id: (e.g, e.a, e.so, e.lit) for e in S.alive.values()}

    def term_jump(self):
        S = self.S
        e = S.pop()
        S.reserve(e)
        S.discharge()
        S.unreserve(e)
        self.jump_stack_elem_dest(e)

    def term_jumpi(self, ft_block, jumpdests, ft_ninstr, ft_term):
        S = self.S
        spill = ft_block["offset"] in jumpdests or (ft_term == "JumpI" and S.missing_spill_count() > 3 + ft_ninstr)
        dest, cond = S.pop(), S.pop()
        if spill:
            self.ev("jumpi spill")
            if cond.lit is not None:
                S.reserve(dest)
                S.discharge()
                S.unreserve(dest)
                S.drop(cond)
                if cond.lit == 0:
                    S.drop(dest)
                    S.write_to_final_stack_offsets()
                else:
                    self.jump_stack_elem_dest(dest)
                self.keep = False
                return
            self.jumpi_comparison(cond, dest)
            S.drop(cond)
            if dest.lit is not None:
                S.drop(dest)
                S.write_to_final_stack_offsets()
            else:
                self.jump_stack_elem_dest(dest)
            self.keep = False
            return
        # keep
        self.ev("jumpi keep")
        self.keep = True
        if cond.lit is not None:
            S.reserve(dest)
            S.discharge()
            S.unreserve(dest)
            S.drop(cond)
            if cond.lit != 0:
                self.jump_stack_elem_dest(dest)
                # unconditional jump emitted; the fall-through block (not a jump destination) is unreachable
                self.dead = True
                self.ev("jumpi keep literal-true: fall-through unreachable")
            else:
                S.drop(dest)
            return
        self.jumpi_comparison(cond, dest)
        S.drop(cond)
        if dest.lit is not None and S.delta == 0 and S.missing_spill_count() == 0:
            # target block reads its inputs from the final offsets: check them on the taken edge
            for i in range(S.min_delta, S.top + 1):
                e = S.slots[i]
                if S.M.mem.get(i) != e.tag:
                    S.flag("jumpi keep (no spill): offset %d holds %r for %r" % (i, S.M.mem.get(i), e))
            S.drop(dest)
            self.ev("jumpi keep no-write")
            return
        # taken edge code: runs on a copy of the machine; the fall-through edge keeps the original machine
        saved = S.M
        S.M = saved.copy()
        did = dest.id
        before = self.snapshot_locs()
        self.jump_stack_elem_dest(dest)
        S.M = saved
        after = self.snapshot_locs()
        for k, v in after.items():
            if k in before and before[k] != v and k != did:
                b = before[k]
                # allowed: a location dropped (restoration of a spill whose element kept another location)
                dropped_only = all(v[j] is None or v[j] == b[j] for j in range(4))
                if not dropped_only:
                    S.flag("jumpi keep: taken-edge code changed virtual location of elem %d: %r -> %r" % (k, b, v))
                else:
                    self.ev("jumpi keep: location dropped on restore")

    def term_fallthrough(self):
        S = self.S
        S.discharge()
        S.write_to_final_stack_offsets()

    def term_return(self):
        S = self.S
        off, size = S.pop(), S.pop()
        S.reserve(off, size)
        S.discharge()
        S.val_of(off, "return offset")
        S.val_of(size, "return size")
        S.unreserve(off, size)
        S.drop(off)
        S.drop(size)

    # ------------------------------------------------------------------ instruction dispatch
    def instr(self, pc, op, imm):
        S = self.S
        name = OPS[op][0]
        if name.startswith("PUSH"):
            return S.push_literal(imm)
        if name.startswith("DUP"):
            return S.dup(S.top + 1 - (op - 0x7f))
        if name.startswith("SWAP"):
            return S.swap(S.top - (op - 0x8f))
        if name == "POP":
            return S.drop(S.pop())
        if name in ("ADD", "SUB"):
            return self.op_addsub(name)
        if name in ("AND", "OR", "XOR"):
            return self.op_logic(name)
        if name == "EQ":
            return self.op_eq()
        if name == "ISZERO":
            return self.op_iszero()
        if name in ("LT", "GT", "SLT", "SGT"):
            return self.op_cmp(name)
        if name == "NOT":
            return self.op_not()
        if name in ("SHL", "SHR", "SAR"):
            return self.op_shift(name)
        if name == "SIGNEXTEND":
            return self.op_signextend()
        if name == "MLOAD":
            return self.op_mload()
        if name in ("MSTORE", "MSTORE8"):
            return self.op_mstore(name)
        if name in RUNTIME:
            pops, pushes = OPS[op][1], OPS[op][2]
            if name in ("MUL", "DIV", "SDIV", "MOD", "SMOD", "EXP", "ADDMOD", "MULMOD"):
                tops = [S.slots[S.top - i] for i in range(pops)]
                if all(t.lit is not None for t in tops):
                    vals = [t.lit for t in tops]
                    for _ in range(pops):
                        S.drop(S.pop())
                    a, b = vals[0], vals[1]
                    r = {"MUL": a * b, "DIV": a // b if b else 0, "MOD": a % b if b else 0,
                         "EXP": pow(a, b, 1 << 256)}.get(name)
                    if r is None:
                        return S.push_literal(0) if False else self.generic_vals(name, [])
                    return self.fold(name, vals, r)
                if any(t.lit is not None for t in tops):
                    # literal operand: the emitter has optimised lowerings (shifts, masks, mul_optimized)
                    return self.generic(name, pops, pushes)
            return self.call_runtime(name, pops, pushes == 1, spill_avx=(name != "MUL"))
        if name in ("CODESIZE", "PC"):
            return S.push_literal(imm if False else 0x1234)
        if OPS[op][1] == 0 and OPS[op][2] == 1:
            return self.context_read(name)
        return self.generic(name, OPS[op][1], OPS[op][2])


def block_deltas(b):
    mn = d = mx = 0
    for _, op, _ in b["instrs"]:
        pops, pushes = OPS[op][1], OPS[op][2]
        d -= pops
        mn = min(mn, d)
        d += pushes
        mx = max(mx, d)
    d -= {"JumpI": 2, "Jump": 1, "Return": 2, "Revert": 2, "SelfDestruct": 1}.get(b["term"], 0)
    mn = min(mn, d)
    return mn, d, mx


def run_block(em, b, nxt, jumpdests, synthetic=None):
    try:
        _run_block(em, b, nxt, jumpdests, synthetic)
    except (AssertionError, Violation, KeyError, TypeError) as ex:
        em.S.flag("assert(abort): %s %r" % (type(ex).__name__, ex))
        em.keep = False


def _run_block(em, b, nxt, jumpdests, synthetic=None):
    S = em.S
    mn, d, mx = block_deltas(b)
    if synthetic is not None:
        synthetic(S)
        S.continue_block(mn, d, mx)
    elif em.keep:
        S.continue_block(mn, d, mx)
    else:
        S.begin_new_block(mn, d, mx)
        em.dead = False
    em.keep = False
    nv = len(S.violations)
    if S.max_delta - S.min_delta > 1024:
        return
    for pc, op, imm in b["instrs"]:
        S.where = (b["offset"], pc, OPS[op][0])
        try:
            em.instr(pc, op, imm)
        except Violation as v:
            S.flag("abort: %s" % v)
            return
        S.check()
    t = b["term"]
    S.where = (b["offset"], b.get("term_pc"), t)
    try:
        if t == "JumpI":
            em.term_jumpi(nxt, jumpdests, len(nxt["instrs"]) if nxt else 0, nxt["term"] if nxt else None)
        elif t == "Jump":
            em.term_jump()
        elif t == "FallThrough":
            em.term_fallthrough()
        elif t in ("Return", "Revert"):
            em.term_return()
        elif t == "SelfDestruct":
            em.call_runtime("SELFDESTRUCT", 1, False)
    except Violation as v:
        S.flag("abort: %s" % v)
        return
    if em.keep:
        S.check()
    else:
        em.ev("post-terminator state discarded (next block begins fresh)")
    if em.dead and len(S.violations) > nv:
        em.ev("violations in unreachable code ignored")
        del S.violations[nv:]


# ---------------------------------------------------------------------------------------------- block selection
RANGES = {"src/libraries/CurrencyDelta.sol": [(10, 39)], "src/libraries/NonzeroDeltaCount.sol": [(19, 32)],
          "src/PoolManager.sol": [(291, 377)], "src/ERC6909.sol": [(26, 28), (41, 43), (80, 86)],
          "src/types/Currency.sol": [(45, 73)], "src/types/BalanceDelta.sol": [(14, 70)],
          "src/libraries/Hooks.sol": [(248, 315)]}


def ledger_blocks(art_path, code, blocks):
    art = json.load(open(art_path))
    srcmap = art["deployedBytecode"]["sourceMap"].split(";")
    build_dir = os.path.dirname(os.path.dirname(os.path.abspath(art_path)))
    root = os.path.dirname(build_dir)
    id2path = {}
    bi = os.path.join(build_dir, "build-info")
    for f in os.listdir(bi):
        j = json.load(open(os.path.join(bi, f)))
        for k, v in (j.get("source_id_to_path") or {}).items():
            id2path[int(k)] = v
        if "output" in j and "sources" in j["output"]:
            for p, dd in j["output"]["sources"].items():
                id2path[dd["id"]] = p
    pc2idx = {}
    pc = i = 0
    while pc < len(code):
        pc2idx[pc] = i
        op = code[pc]
        pc += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)
        i += 1
    cur = [0, 0, -1, "-", 0]
    ents = []
    for ent in srcmap:
        parts = ent.split(":")
        for k, p in enumerate(parts):
            if p != "":
                cur[k] = p if k == 3 else int(p)
        ents.append(tuple(cur))
    texts = {}

    def loc(pc):
        ix = pc2idx.get(pc)
        if ix is None or ix >= len(ents):
            return None
        s, l, f, _, _ = ents[ix]
        p = id2path.get(f)
        if p is None:
            return None
        if p not in texts:
            try:
                texts[p] = open(os.path.join(root, p), "rb").read()
            except OSError:
                texts[p] = b""
        line = texts[p].count(b"\n", 0, s) + 1
        return p, line
    sel = {}
    for b in blocks:
        hits = set()
        for pc, op, imm in b["instrs"] + ([(b["term_pc"], None, None)] if b.get("term_pc") is not None else []):
            r = loc(pc)
            if r and r[0] in RANGES and any(lo <= r[1] <= hi for lo, hi in RANGES[r[0]]):
                hits.add("%s:%d" % r)
        if hits:
            sel[b["offset"]] = sorted(hits)
    return sel


# ---------------------------------------------------------------------------------------------- synthetic entries
LOC_CHOICES = ["S", "So", "G", "A", "GS", "AS", "L", "LG", "LA", "LAS", "GA"]


def make_synthetic(b, rng, cfg):
    """returns a function that builds an entry virtual stack + machine for block b"""
    mn, d, mx = block_deltas(b)
    n_in = -mn

    def build(S):
        S.begin_new_block(0, 0, 0)          # clears everything
        S.M = type(S.M)()
        extra = cfg["deep"]
        tot = n_in + extra
        S.min_delta = -tot
        S.delta = 0
        S.max_delta = cfg["pos"]
        S.top = -1
        offs_free_pos = list(range(0, cfg["pos"]))
        rng.shuffle(offs_free_pos)
        owned = set()
        elems = {}
        for i in range(-1, -tot - 1, -1):
            if i in elems:
                continue
            e = S.new_elem()
            e.tag = ("in", i, fresh())
            choice = cfg["locs"](i)
            if "L" in choice:
                e.lit = cfg["litval"](i)
                e.tag = ("lit", e.lit)
            if "S" in choice and "So" not in choice:
                e.so = (i, rng.choice(["Unknown", "GprReg", "AvxReg"]))
            if "So" in choice and offs_free_pos:
                o = offs_free_pos.pop()
                e.so = (o, rng.choice(["GprReg", "AvxReg"]))
            if "G" in choice and S.free_gen:
                e.insert_general_reg()
            if "A" in choice and S.free_avx:
                e.insert_avx_reg()
            if e.g is None and e.a is None and e.so is None and e.lit is None:
                e.so = (i, "Unknown")
            e.touched = rng.choice([0, 0, 32])
            if e.so is not None:
                owned.add(e.so[0])
                S.M.mem[e.so[0]] = e.tag
            if e.g is not None:
                S.M.g[e.g] = e.tag
            if e.a is not None:
                S.M.a[e.a] = e.tag
            e.indices.add(i)
            S.slots[i] = e
            elems[i] = e
            # dup aliasing: the same element also at a deeper index
            j = cfg["alias"](i)
            if j is not None and -tot <= j < i and j not in elems:
                e.indices.add(j)
                S.slots[j] = S.hold(e)
                elems[j] = e
        S.available = set(range(-tot, cfg["pos"])) - owned
        # pressure: fill registers with live deep elements already done through locs; extra pressure elements
        for k in range(cfg["gpr_pressure"]):
            if not S.free_gen:
                break
            # give a register to some deep element (stays live, on stack)
            cand = [e for e in elems.values() if e.g is None and e.lit is None]
            if not cand:
                break
            e = rng.choice(cand)
            e.insert_general_reg()
            S.M.g[e.g] = e.tag
        for k in range(cfg["avx_pressure"]):
            if not S.free_avx:
                break
            cand = [e for e in elems.values() if e.a is None]
            if not cand:
                break
            e = rng.choice(cand)
            e.insert_avx_reg()
            S.M.a[e.a] = e.tag
        S.check()
    return build


def synth_configs(rng, n):
    cfgs = []
    uniform = ["S", "G", "A", "GS", "AS", "L", "So", "LA", "GA"]
    for u in uniform:
        for gp, ap in ((0, 0), (3, 16), (3, 0), (0, 16), (2, 13)):
            cfgs.append(dict(name="uniform-%s-g%d-a%d" % (u, gp, ap), deep=(18 if ap >= 13 else 4), pos=3,
                             locs=(lambda i, u=u: u), litval=lambda i: (i * 0x1000193) & W,
                             alias=lambda i: None, gpr_pressure=gp, avx_pressure=ap))
    for k in range(n):
        seed = rng.randrange(1 << 30)
        r2 = random.Random(seed)
        lm = {}
        al = {}

        def locs(i, lm=lm, r2=r2):
            if i not in lm:
                lm[i] = r2.choice(LOC_CHOICES)
            return lm[i]

        def alias(i, al=al, r2=r2):
            if i not in al:
                al[i] = (i - r2.randint(1, 4)) if r2.random() < 0.25 else None
            return al[i]
        litpool = [0, 1, W, (1 << 160) - 1, 0x20, 0x40, (1 << 255), 0xff, 1 << 128, r2.randrange(1 << 256)]
        cfgs.append(dict(name="random-%d-seed%d" % (k, seed), deep=r2.choice([0, 2, 6, 12, 18]), pos=r2.randint(0, 4),
                         locs=locs, litval=(lambda i, r2=r2, lp=litpool: r2.choice(lp)), alias=alias,
                         gpr_pressure=r2.randint(0, 3), avx_pressure=r2.choice([0, 4, 12, 15, 16])))
    return cfgs


def main():
    art_path = sys.argv[1]
    out = sys.argv[2]
    faults = []
    if "--fault" in sys.argv:
        faults = sys.argv[sys.argv.index("--fault") + 1].split(",")
    n_syn = int(sys.argv[sys.argv.index("--synthetic") + 1]) if "--synthetic" in sys.argv else 0
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 51
    only_ledger = "--only-ledger-synthetic" not in sys.argv or True
    art = json.load(open(art_path))
    code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
    blocks = blocks_of(code)
    jumpdests = {b["offset"] for b in blocks if b["jumpdest"]}
    led = ledger_blocks(art_path, code, blocks)
    # 1. real chains in compile order
    em = Emitter(faults)
    n_instr = 0
    for bi, b in enumerate(blocks):
        nxt = blocks[bi + 1] if bi + 1 < len(blocks) else None
        n_instr += len(b["instrs"]) + 1
        run_block(em, b, nxt, jumpdests)
    real_viol = list(em.S.violations)
    real_ledger_viol = [v for v in real_viol if v["where"] and v["where"][0] in led]
    # 2. synthetic entry states on every ledger block
    rng = random.Random(seed)
    cfgs = synth_configs(rng, n_syn)
    syn_viol = []
    syn_cases = 0
    syn_events = {}
    syn_cov = {}
    by_off = {b["offset"]: (i, b) for i, b in enumerate(blocks)}
    for off in sorted(led):
        i, b = by_off[off]
        nxt = blocks[i + 1] if i + 1 < len(blocks) else None
        for cfg in cfgs:
            e2 = Emitter(faults)
            try:
                build = make_synthetic(b, random.Random(hash((off, cfg["name"])) & 0xffffffff), cfg)
                run_block(e2, b, nxt, jumpdests, synthetic=build)
            except Violation as v:
                e2.S.flag("abort(build): %s" % v)
            syn_cases += 1
            for v in e2.S.violations:
                syn_viol.append(dict(cfg=cfg["name"], **v))
            for k, c in e2.events.items():
                syn_events[k] = syn_events.get(k, 0) + c
            for k, c in e2.S.cov.items():
                syn_cov[k] = syn_cov.get(k, 0) + c
    res = dict(faults=faults, seed=seed, blocks=len(blocks), instructions=n_instr, ledger_blocks=len(led),
               ledger_block_sources=led, real_violations=real_viol[:200], n_real_violations=len(real_viol),
               n_real_ledger_violations=len(real_ledger_viol), events=em.events, generic_ops=em.generic_counts,
               folds=em.folds, synthetic_configs=len(cfgs), synthetic_cases=syn_cases,
               n_synthetic_violations=len(syn_viol), synthetic_violations=syn_viol[:200], synthetic_events=syn_events,
               real_coverage=em.S.cov, synthetic_coverage=syn_cov, leaks=em.S.leaks)
    json.dump(res, open(out, "w"), indent=1, default=str)
    print(json.dumps(dict(faults=faults, blocks=len(blocks), instructions=n_instr, ledger_blocks=len(led),
                          n_real_violations=len(real_viol), n_real_ledger_violations=len(real_ledger_viol),
                          synthetic_cases=syn_cases, n_synthetic_violations=len(syn_viol), events=em.events,
                          real_cov=em.S.cov, syn_cov=syn_cov, leaks=em.S.leaks,
                          generic=em.generic_counts, n_folds=len(em.folds)), default=str))
    kinds = {}
    for v in real_viol + syn_viol:
        k = v["msg"].split(":")[0][:40] if v["msg"].startswith("assert") else v["msg"][:3] if v["msg"].startswith("(") else v["msg"].split(" ")[0]
        kinds[k] = kinds.get(k, 0) + 1
    print("VIOLATION KINDS", json.dumps(kinds))
    for v in (real_viol[:3] + [x for x in real_viol + syn_viol if not x["msg"].startswith("assert")][:3]):
        print("VIOLATION", v)


if __name__ == "__main__":
    main()
