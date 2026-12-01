"""z3 port of the Monad x86 emitter's lowering of SHL/SHR/SAR with a non-literal count and of BYTE with a
non-literal index (category-labs/monad @ 2690448babbf, category/vm/compiler/ir/x86/emitter.cpp):

  destructive_mov_stack_elem_to_bounded_rax :4122      test_high_bits192 :6158
  shift_literal_by_non_literal :5254 (+ RoData::add96 :362)   shift_general_reg_by_non_literal :5329
  shift_avx_reg_by_non_literal :5479      alloc_or_release_general_reg :1204   Stack::spill_general_reg :583
  byte_non_literal_ix_literal_or_stack_offset_src :4228   byte_non_literal_ix_general_reg_src :4334
  byte_non_literal_ix_avx_reg_src :4434

Proved for every layout: result == EVM SHL/SHR/SAR/BYTE for all 256-bit operands, every element that is still
live keeps its value in every location it has, rbx (reg_context) and rcx are restored, pushes are balanced, the
register table is restored, and no load reads outside its 32/96-byte object.

usage: python3 -I z3_shift_byte.py [--negctl NAME] [--only a,b,..]
negative controls (each must report SAT / a failed check):
  bound      bounded rax: the high-limb test is skipped (count >= 2^64 treated as its low limb)
  carry      shift_literal_by_non_literal: the carry load is not shifted back by 8 bits
  fill       shift_literal_by_non_literal<SAR>: zero fill for a negative literal
  word       shift_general_reg_by_non_literal: the `cmp rcx, 192` step is dropped
  signedshr  shift_general_reg_by_non_literal<SHR> uses sarx on the top limb
  countlive  test_high_bits192 treats a count element that is still on the stack as dead (destructive or)
  (samelive: count == value element not treated as live in test_high_bits192.  NOT a fault: 0 SAT, because the
   destroyed limb 1 only changes when limbs 1..3 are non-zero, and then the count is >= 2^64 and every result limb is
   the fill.  Kept as a documented non-control.)
  norestore  shift_general_reg_by_non_literal: rcx is not restored from rax
  avxmask    shift_avx_reg_by_non_literal<SHR>: the out-of-range mask is not applied
  byteswap   BYTE: index used as little-endian byte index (31 - ix dropped)
  bytehigh   BYTE: the high-192-bit test of the index is dropped
"""
import sys, os, time, itertools, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # -I drops the script directory
from z3 import *
from x86sym import X86, Mem, R32, limbs, cat, M64

NEG = sys.argv[sys.argv.index("--negctl") + 1] if "--negctl" in sys.argv else None
ONLY = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
GPQ = [["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rdx", "rdi"]]
W256 = (1 << 256) - 1

stats = {"proved": 0, "sat": 0, "unknown": 0, "layouts": 0, "distinct_arith": 0}
fails = []


def prove(label, cons, bad, timeout=600000):
    s = SolverFor("QF_BV")
    s.set("timeout", timeout)
    s.add(*cons)
    s.add(Or(*bad) if isinstance(bad, list) else bad)
    r = s.check()
    if r == unsat:
        stats["proved"] += 1
        return True
    if r == sat:
        stats["sat"] += 1
        if len(fails) < 30:
            mdl = s.model()
            fails.append((label, {str(d): hex(mdl[d].as_long()) for d in mdl.decls() if "!" not in str(d)}))
    else:
        stats["unknown"] += 1
        fails.append((label, "unknown"))
    return False


def fail(label, why):
    stats["sat"] += 1
    if len(fails) < 30:
        fails.append((label, why))


# ----------------------------------------------------------------------------------------- EVM specification
def spec_shift(kind, value, shift):
    big = UGE(shift, 256)
    if kind == "SHL":
        return If(big, BitVecVal(0, 256), value << shift)
    if kind == "SHR":
        return If(big, BitVecVal(0, 256), LShR(value, shift))
    return If(big, If(value < 0, BitVecVal(W256, 256), BitVecVal(0, 256)), value >> shift)


def spec_byte(ix, value):
    return If(UGE(ix, 32), BitVecVal(0, 256), LShR(value, (31 - ix) * 8) & 0xff)


# ----------------------------------------------------------------------------------------- elements / allocator
class E:
    n = 0

    def __init__(self, value=None, greg=None, soff=False, avx=None, on_stack=False, lit=None):
        E.n += 1
        self.id = E.n
        self.value, self.greg, self.avx, self.on_stack, self.lit = value, greg, avx, on_stack, lit
        self.soff = ("S%d" % self.id) if soff else None


class VS:
    def __init__(self, m, pref=(0, 1, 2)):
        self.m = m
        self.T = [list(g) for g in GPQ]
        self.owner = [None, None, None]
        self.pref = list(pref)
        self.avx_next = 8
        self.elems = []
        self.ro = 0

    def add(self, e):
        m = self.m
        self.elems.append(e)
        if e.greg is not None:
            assert self.owner[e.greg] is None
            self.owner[e.greg] = e
            for r, v in zip(GPQ[e.greg], limbs(e.value)):
                m.reg[r] = v
        if e.soff:
            for i, v in enumerate(limbs(e.value)):
                m.mem[(e.soff, 8 * i)] = v
        if e.avx is not None:
            m.ymm[e.avx] = e.value
        return e

    def drop(self, e):
        """last reference of a dead element goes away: ~StackElem frees its registers"""
        if e.greg is not None and self.owner[e.greg] is e:
            self.owner[e.greg] = None
            e.greg = None

    def has_free(self):
        return any(o is None for o in self.owner)

    def is_general_reg_on_stack(self, g):
        return self.owner[g] is not None and self.owner[g].on_stack

    def alloc_general_reg(self, reserved=()):
        e = E()
        fr = [g for g in self.pref if self.owner[g] is None]
        if fr:
            g = fr[0]
        else:
            best, bi = -1, None                          # Stack::spill_general_reg :583
            for i in range(3):
                o = self.owner[i]
                if o is None or any(o is r for r in reserved):
                    continue
                score = (4 if o.soff else 0) | (2 if o.lit is not None else 0) | (1 if o.avx is not None else 0)
                if score > best:
                    best, bi = score, i
            assert bi is not None, "MONAD_ASSERT(best_score >= 0)"
            victim = self.owner[bi]
            self.owner[bi] = None
            victim.greg = None
            if not (victim.soff or victim.avx is not None or victim.lit is not None):
                victim.soff = "S%d" % victim.id
                for i in range(4):                       # Emitter::alloc_general_reg :1139 mov_general_reg_to_mem
                    self.m.mov(Mem(victim.soff, 8 * i), self.T[bi][i])
            g = bi
        e.greg = g
        self.owner[g] = e
        return e

    def alloc_or_release_general_reg(self, elem, live=()):      # :1204
        if elem.on_stack or any(elem is l for l in live):
            if self.has_free() or (not elem.soff and elem.avx is None and elem.lit is None):
                return self.alloc_general_reg(reserved=(elem,))
        r = E(greg=elem.greg)
        self.owner[elem.greg] = r
        elem.greg = None
        return r

    def alloc_avx(self):
        e = E()
        e.avx = self.avx_next
        self.avx_next += 1
        return e

    def rodata(self, limbs_):
        self.ro += 1
        name = "RO%d" % self.ro
        for i, v in enumerate(limbs_):
            self.m.mem[(name, 8 * i)] = v if not isinstance(v, int) else BitVecVal(v, 64)
        return name

    # -------------------------------------------------------------------- :6158
    def test_high_bits192(self, elem, live):
        m, T = self.m, self.T
        if NEG == "bytehigh" and "BYTE" in live:
            m.xor_(R32("rax"), R32("rax"))               # leaves ZF = 1
            return
        is_live = elem.on_stack or any(elem is l for l in live)
        if NEG == "countlive":
            is_live = False
        if elem.greg is not None:
            g = T[elem.greg]
            if is_live:
                m.mov("rax", g[1]); m.or_("rax", g[2]); m.or_("rax", g[3])
            else:
                m.or_(g[1], g[2]); m.or_(g[1], g[3])
        elif elem.avx is not None:
            m.vptest(m.yget(elem.avx), BitVecVal(W256 ^ M64, 256))
        else:
            m.mov("rax", Mem(elem.soff, 8)); m.or_("rax", Mem(elem.soff, 16)); m.or_("rax", Mem(elem.soff, 24))

    # -------------------------------------------------------------------- :4122
    def destructive_mov_stack_elem_to_bounded_rax(self, e, bound, live=()):
        m, T = self.m, self.T
        is_live = e.on_stack or any(e is l for l in live)
        if e.greg is not None:
            g = T[e.greg]
            m.cmp(g[0], bound)
            if not is_live:
                m.cmov("a", g[1], g[0])
                if NEG != "bound":
                    m.or_(g[2], g[3])
                    m.or_(g[2], g[1])
                else:
                    m.test(g[1], g[1])
            else:
                m.mov("rax", g[1])
                m.cmov("a", "rax", g[0])
                m.or_("rax", g[2])
                m.or_("rax", g[3])
            m.mov(R32("rax"), bound)
            m.cmov("z", R32("rax"), R32(g[0]))
        elif e.avx is not None:
            y = m.yget(e.avx)
            if bin(bound + 1).count("1") == 1:
                shift = bound.bit_length()
                m.vptest(y, BitVecVal((W256 << shift) & W256, 256))
            else:
                # vpsubusw tmp, y, [bound - 1]: unsigned saturating subtraction of sixteen 16-bit words
                c = bound - 1
                words = []
                for i in range(16):
                    a = Extract(16 * i + 15, 16 * i, y)
                    b = BitVecVal((c >> (16 * i)) & 0xffff, 16)
                    words.append(If(UGT(a, b), a - b, BitVecVal(0, 16)))
                t = Concat(*reversed(words))
                m.avx("vpsubusw")
                m.vptest(t, t)
            m.avx("vmovd")
            m.setr("rax", ZeroExt(32, Extract(31, 0, y)))
            if self.has_free():
                q = self.alloc_general_reg()
                q0 = self.T[q.greg][0]
                m.mov(R32(q0), bound)
                m.cmov("nz", R32("rax"), R32(q0))
                self.drop(q)
            else:
                m.cmov("nz", R32("rax"), BitVecVal(bound, 64))
        else:
            mem = e.soff
            m.mov("rax", Mem(mem, 8)); m.or_("rax", Mem(mem, 16)); m.or_("rax", Mem(mem, 24))
            m.mov(R32("rax"), bound)
            if self.has_free():
                q = self.alloc_general_reg()
                q0 = self.T[q.greg][0]
                m.mov(R32(q0), R32("rax"))
                m.cmov("z", "rax", Mem(mem, 0))
                m.cmp("rax", q0)
                m.cmov("a", R32("rax"), R32(q0))
                self.drop(q)
            else:
                m.cmov("z", "rax", Mem(mem, 0))
                m.cmp("rax", bound)
                m.cmov("a", R32("rax"), BitVecVal(bound, 64))

    # -------------------------------------------------------------------- :5329
    def shift_general_reg_by_non_literal(self, kind, shift, value):
        m, T = self.m, self.T
        restore_rcx_from_rax = self.is_general_reg_on_stack(2)
        self.test_high_bits192(shift, () if NEG == "samelive" else (value,))
        if restore_rcx_from_rax or value.greg == 2:
            m.mov("rax", "rcx")
        # mov_stack_elem_low64_to_gpq(std::move(shift), rcx) :2010
        if shift.greg is not None:
            if T[shift.greg][0] != "rcx":
                m.mov("rcx", T[shift.greg][0])
        elif shift.avx is not None:
            m.avx("vmovq")
            m.setr("rcx", Extract(63, 0, m.yget(shift.avx)))
        else:
            m.mov("rcx", Mem(shift.soff, 0))
        if not shift.on_stack and shift is not value:
            self.drop(shift)
        m.cmov("nz", "rcx", BitVecVal(256, 64))
        T[2][0] = "rax"
        tmp_value_gpq = T[value.greg]
        dst = self.alloc_or_release_general_reg(value)
        dst_gpq = T[dst.greg]
        if dst.greg == 2:
            restore_rcx_from_rax = True
        if dst_gpq is not tmp_value_gpq:
            for i in range(4):
                m.mov(dst_gpq[i], tmp_value_gpq[i])
        restore_reg_context = False
        sign = ("gpq", "rax")
        if restore_rcx_from_rax:
            if self.has_free():
                tmp = self.alloc_general_reg()
                t0 = T[tmp.greg][0]
                sign = ("gpq", t0)
                if kind == "SAR":
                    m.mov(t0, dst_gpq[3]); m.sar(t0, 63)
                else:
                    m.xor_(R32(t0), R32(t0))
                self.drop(tmp)
            else:
                if kind == "SAR":
                    restore_reg_context = True
                    m.push("rbx")
                    sign = ("gpq", "rbx")
                    m.mov("rbx", dst_gpq[3]); m.sar("rbx", 63)
                else:
                    sign = ("mem", BitVecVal(0, 64))
        else:
            if kind == "SAR":
                m.mov("rax", dst_gpq[3]); m.sar("rax", 63)
            else:
                m.xor_(R32("rax"), R32("rax"))
        d = dst_gpq
        if kind == "SHL":
            m.cmp("rcx", 64)
            m.cmov("ae", d[3], d[2]); m.cmov("ae", d[2], d[1]); m.cmov("ae", d[1], d[0])
            sign_gpq = d[0]
            if sign[0] == "gpq":
                sign_gpq = sign[1]
                m.cmov("ae", d[0], sign_gpq)
            else:
                m.cmov("ae", d[0], sign[1])
            m.cmp("rcx", 128)
            m.cmov("ae", d[3], d[2]); m.cmov("ae", d[2], d[1]); m.cmov("ae", d[1], sign_gpq)
            if NEG != "word":
                m.cmp("rcx", 192)
                m.cmov("ae", d[3], d[2]); m.cmov("ae", d[2], sign_gpq)
            m.cmp("rcx", 256)
            m.cmov("ae", d[3], sign_gpq)
            m.shld_cl(d[3], d[2]); m.shld_cl(d[2], d[1]); m.shld_cl(d[1], d[0])
            m.shlx(d[0], d[0], "rcx")
        else:
            m.cmp("rcx", 64)
            m.cmov("ae", d[0], d[1]); m.cmov("ae", d[1], d[2]); m.cmov("ae", d[2], d[3])
            sign_gpq = d[3]
            if sign[0] == "gpq":
                sign_gpq = sign[1]
                m.cmov("ae", d[3], sign_gpq)
            else:
                m.cmov("ae", d[3], sign[1])
            m.cmp("rcx", 128)
            m.cmov("ae", d[0], d[1]); m.cmov("ae", d[1], d[2]); m.cmov("ae", d[2], sign_gpq)
            if NEG != "word":
                m.cmp("rcx", 192)
                m.cmov("ae", d[0], d[1]); m.cmov("ae", d[1], sign_gpq)
            m.cmp("rcx", 256)
            m.cmov("ae", d[0], sign_gpq)
            m.shrd_cl(d[0], d[1]); m.shrd_cl(d[1], d[2]); m.shrd_cl(d[2], d[3])
            if kind == "SHR" and NEG != "signedshr":
                m.shrx(d[3], d[3], "rcx")
            else:
                m.sarx(d[3], d[3], "rcx")
        if restore_reg_context:
            m.pop("rbx")
        if restore_rcx_from_rax and NEG != "norestore":
            m.mov("rcx", "rax")
        assert T[2][0] == "rax"
        T[2][0] = "rcx"
        return dst


# ----------------------------------------------------------------------------------------- checks shared by layouts
def machine():
    m = X86()
    for g in GPQ:
        for r in g:
            m.get(r)
    for r in ("rax", "rbx", "rbp"):
        m.get(r)
    return m


def preserved(vs, m, init_rbx, label, skip=()):
    """obligations: live elements keep their value in every location, rbx restored, pushes balanced, table restored"""
    bad = []
    if vs.T != GPQ:
        fail(label, "register table not restored: %s" % vs.T)
    if m.stack:
        fail(label, "unbalanced push/pop")
    bad.append(m.get("rbx") != init_rbx)
    for e in vs.elems:
        if not e.on_stack or any(e is s for s in skip):
            continue
        if e.greg is None and not e.soff and e.avx is None and e.lit is None:
            fail(label, "live element %d lost every location" % e.id)
        if e.greg is not None:
            bad.append(cat([m.get(r) for r in vs.T[e.greg]]) != e.value)
        if e.soff:
            bad.append(cat([m.val(Mem(e.soff, 8 * i)) for i in range(4)]) != e.value)
        if e.avx is not None:
            bad.append(m.yget(e.avx) != e.value)
    return bad


# ----------------------------------------------------------------------------------------- 1. bounded rax
def run_bounded_rax():
    for bound in (256, 31):
        for loc in ("G0", "G1", "G2", "S", "A"):
            for live in (False, True):
                for free in (False, True):
                    m = machine()
                    vs = VS(m)
                    sh = BitVec("shift", 256)
                    e = vs.add(E(sh, greg=int(loc[1]) if loc[0] == "G" else None, soff=loc == "S", avx=0 if loc == "A" else None, on_stack=live))
                    if not free:
                        for g in range(3):
                            if vs.owner[g] is None:
                                vs.add(E(BitVec("o%d" % g, 256), greg=g, on_stack=True))
                    rbx = m.get("rbx")
                    vs.destructive_mov_stack_elem_to_bounded_rax(e, bound)
                    label = "bounded_rax bound=%d loc=%s live=%s free=%s" % (bound, loc, live, free)
                    stats["layouts"] += 1
                    want = If(ULT(sh, bound), Extract(63, 0, sh), BitVecVal(bound, 64))
                    prove(label, [], [m.get("rax") != want] + preserved(vs, m, rbx, label))


# ----------------------------------------------------------------------------------------- 2. literal by non-literal
def table96(x0, x1, x2):
    """RoData::add96: three 32-byte values stored contiguously, little-endian; returned as a 768-bit vector"""
    return Concat(x2, x1, x0)


def load256(tbl, byte_off, label):
    if byte_off < 0 or byte_off + 32 > tbl.size() // 8:
        fail(label, "load outside the 96-byte table at byte %d" % byte_off)
        return BitVecVal(0, 256)
    return Extract(8 * byte_off + 255, 8 * byte_off, tbl)


def perq(v, f):
    return cat([f(q) for q in limbs(v)])


def shift_literal_by_non_literal(kind, value, eax, negative, label):
    """:5254 with eax = bounded count (concrete 0..256), value symbolic.  returns the 256-bit result"""
    v = lambda x: BitVecVal(x, 256)
    if kind == "SHL":
        tbl = table96(v(7), v(0), value)
        bit_mask_off, window = 0, 64
    else:
        fill = v(W256) if (negative and NEG != "fill") else v(0)
        third = Concat(BitVecVal(0, 64), BitVecVal(7, 64), Extract(127, 0, fill))
        tbl = table96(value, fill, third)
        bit_mask_off, window = 80, 0
    mask128 = Extract(8 * bit_mask_off + 127, 8 * bit_mask_off, tbl)
    b = simplify(ZeroExt(96, BitVecVal(eax, 32)) & mask128)            # vmovd tmp1, eax ; vpand tmp1, [bit_mask]
    cnt = simplify(Extract(63, 0, b))                                    # shift count operand: low 64 bits of the xmm
    k = eax >> 3                                                        # shr eax, 3
    if kind == "SHL":
        out = load256(tbl, window - k, label)                           # neg rax ; [base + rax]
        t2 = load256(tbl, window - k - 1, label)                        # carry_offset = -1
        sh = lambda q: If(UGE(cnt, 64), BitVecVal(0, 64), q << cnt)
        out = perq(out, sh)
        t2 = perq(t2, sh)
        if NEG != "carry":
            t2 = perq(t2, lambda q: LShR(q, 8))
    else:
        out = load256(tbl, window + k, label)
        t2 = load256(tbl, window + k + 1, label)
        sh = lambda q: If(UGE(cnt, 64), BitVecVal(0, 64), LShR(q, cnt))
        out = perq(out, sh)
        t2 = perq(t2, sh)
        if NEG != "carry":
            t2 = perq(t2, lambda q: q << 8)
    return out | t2


POOL_LITS = {"SHL": [0x1, 0xffffffff << 224, 0x8040405543005266443200005020610674053026020000107506200176117077],
             "SHR": [W256, 0x8421084210842108cc6318c6db6d54be], "SAR": []}


def run_literal_shift():
    for kind in ("SHL", "SHR", "SAR"):
        value = BitVec("value", 256)
        for negative in ((False, True) if kind == "SAR" else (False,)):
            cons = [(value < 0) if negative else (value >= 0)] if kind == "SAR" else []
            bad = []
            for eax in range(0, 257):
                label = "shift_literal_by_non_literal<%s> count=%d negative=%s" % (kind, eax, negative)
                got = shift_literal_by_non_literal(kind, value, eax, negative, label)
                want = spec_shift(kind, value, BitVecVal(eax, 256))
                bad.append(got != want)
            stats["layouts"] += 257
            prove("shift_literal_by_non_literal<%s> negative=%s all counts 0..256, symbolic literal" % (kind, negative), cons, bad)
        # the literals of this checkout's PoolManager, concretely, every count
        for lit in POOL_LITS[kind]:
            ok = True
            for eax in range(0, 257):
                got = simplify(shift_literal_by_non_literal(kind, BitVecVal(lit, 256), eax, False, "pool literal"))
                want = simplify(spec_shift(kind, BitVecVal(lit, 256), BitVecVal(eax, 256)))
                if got.as_long() != want.as_long():
                    ok = False
                    fail("%s literal %x count %d" % (kind, lit, eax), "got %x want %x" % (got.as_long(), want.as_long()))
            stats["layouts"] += 257
            if ok:
                stats["proved"] += 1


# ----------------------------------------------------------------------------------------- 3. general reg by non-literal
VL = [BitVec("v%d" % i, 64) for i in range(4)]
SL = [BitVec("s%d" % i, 64) for i in range(4)]
V256, S256 = cat(VL), cat(SL)
arith_cache = {}


def arith_proof(kind, res_limbs, label, same):
    key = (kind, same, tuple(l.sexpr() for l in res_limbs))
    if key in arith_cache:
        return arith_cache[key]
    stats["distinct_arith"] += 1
    got = cat(res_limbs)
    shift = V256 if same else S256
    sl = VL if same else SL
    want = spec_shift(kind, V256, shift)
    hi = (sl[1] | sl[2] | sl[3]) != 0
    ok = True
    cases = [("count>=256", Or(hi, UGE(sl[0], 256)))] + [("word=%d" % w, And(Not(hi), UGE(sl[0], 64 * w), ULT(sl[0], 64 * w + 64))) for w in range(4)]
    for nm, c in cases:
        ok &= prove("%s [%s]" % (label, nm), [c], [got != want])
    arith_cache[key] = ok
    return ok


def run_general_shift():
    n = 0
    others_opts = ["free", "live", "live+mem"]
    for kind in ("SHL", "SHR", "SAR"):
        for vreg in range(3):
            for vmode in ("dead", "live", "live+mem", "live+avx", "dead+mem"):
                shift_opts = ["same", "S", "A"] + ["G%d%s" % (g, s) for g in range(3) if g != vreg for s in ("dead", "live", "live+mem")]
                for sopt in shift_opts:
                    rest = [g for g in range(3) if g != vreg and not (sopt[0] == "G" and int(sopt[1]) == g)]
                    for other in itertools.product(others_opts, repeat=len(rest)):
                        for pref in ((0, 1, 2), (2, 1, 0)):
                            m = machine()
                            vs = VS(m, pref)
                            value = vs.add(E(V256, greg=vreg, soff="mem" in vmode, avx=0 if "avx" in vmode else None, on_stack=vmode.startswith("live")))
                            if sopt == "same":
                                shift = value
                            elif sopt == "S":
                                shift = vs.add(E(S256, soff=True, on_stack=True))
                            elif sopt == "A":
                                shift = vs.add(E(S256, avx=1, on_stack=False))
                            else:
                                shift = vs.add(E(S256, greg=int(sopt[1]), soff=sopt.endswith("+mem"), on_stack="live" in sopt))
                            for g, o in zip(rest, other):
                                if o != "free":
                                    vs.add(E(BitVec("o%d" % g, 256), greg=g, soff=o.endswith("+mem"), on_stack=True))
                            rbx, rcx0 = m.get("rbx"), m.get("rcx")
                            label = "shift_general_reg<%s> value=G%d/%s count=%s others=%s pref=%s" % (kind, vreg, vmode, sopt, dict(zip(rest, other)), pref)
                            try:
                                dst = vs.shift_general_reg_by_non_literal(kind, shift, value)
                            except AssertionError as ex:
                                fail(label, "model assert: %s" % ex)
                                continue
                            n += 1
                            stats["layouts"] += 1
                            res = [m.get(r) for r in vs.T[dst.greg]]
                            arith_proof(kind, res, label, sopt == "same")
                            bad = preserved(vs, m, rbx, label)
                            # rcx must be unchanged unless it now belongs to the result
                            if dst.greg != 2 and vs.owner[2] is not None and vs.owner[2].on_stack:
                                pass        # covered by the element check
                            bad = [b for b in bad if not is_false(simplify(b))]
                            if bad:
                                prove(label + " [preservation]", [], bad)
                            else:
                                stats["proved"] += 1
    return n


# ----------------------------------------------------------------------------------------- 4. AVX by non-literal
def dws(y):
    return [Extract(32 * i + 31, 32 * i, y) for i in range(8)]


def from_dws(d):
    return Concat(*reversed(d))


def vpermd(idx, src):
    s = dws(src)
    out = []
    for i in dws(idx):
        j = simplify(i & 7)
        out.append(s[j.as_long()])
    return from_dws(out)


def shift_avx_reg_by_non_literal(kind, inp, eax):
    """:5479 with eax = bounded count (concrete), `inp` symbolic.  All vector indices are concrete."""
    c32 = lambda x: BitVecVal(x & 0xffffffff, 32)
    w = eax >> 5
    tmp1 = from_dws([c32(w)] * 8)
    b = eax & 31
    nb = (32 - b) & 0xffffffff

    def sll(y, cnt):
        return from_dws([(d << cnt) if cnt < 32 else c32(0) for d in dws(y)])

    def srl(y, cnt):
        return from_dws([LShR(d, cnt) if cnt < 32 else c32(0) for d in dws(y)])

    def sra31(y):
        return from_dws([d >> 31 for d in dws(y)])

    def sub(a, b_):
        return from_dws([simplify(x - y) for x, y in zip(dws(a), dws(b_))])

    def add(a, b_):
        return from_dws([simplify(x + y) for x, y in zip(dws(a), dws(b_))])

    if kind == "SHL":
        tmp2 = from_dws([c32(i) for i in range(8)])                    # vpmovzxbd 0x0706050403020100
        out = sub(tmp2, tmp1)
        tmp2 = simplify(sra31(out))
        out = vpermd(out, inp)
        tmp2 = ~tmp2 & out                                              # vpandn tmp2, tmp2, out
        out = from_dws([c32(i - 1) for i in range(8)])                  # vpmovsxbd 0x06050403020100ff
        tmp1 = sub(out, tmp1)
        out = simplify(sra31(tmp1))
        tmp1 = vpermd(tmp1, inp)
        out = ~out & tmp1
        tmp2 = sll(tmp2, b)
        out = srl(out, nb)
        return out | tmp2
    tmp3 = from_dws([c32(7)] * 8)
    out = add(tmp1, from_dws([c32(i) for i in range(8)]))               # perm1_off
    tmp2 = vpermd(out, inp)
    gt = lambda a, c: from_dws([c32(-1) if simplify(x).as_signed_long() > simplify(y).as_signed_long() else c32(0) for x, y in zip(dws(a), dws(c))])
    mask = gt(out, tmp3)
    if NEG != "avxmask":
        tmp2 = ~mask & tmp2
    out = add(tmp1, from_dws([c32(i + 1) for i in range(8)]))           # perm2_off
    tmp1 = vpermd(out, inp)
    out = gt(out, tmp3)
    if kind == "SAR":
        tmp3 = vpermd(tmp3, inp)
        tmp3 = sra31(tmp3)
        tmp3 = out & tmp3
    out = ~out & tmp1
    tmp2 = srl(tmp2, b)
    out = sll(out, nb)
    out = out | tmp2
    if kind == "SAR":
        t1 = sll(tmp3, nb)
        t2 = tmp3 & mask
        out = out | t1 | t2
    return out


def run_avx_shift():
    inp = BitVec("value", 256)
    for kind in ("SHL", "SHR", "SAR"):
        bad = []
        for eax in range(0, 257):
            bad.append(shift_avx_reg_by_non_literal(kind, inp, eax) != spec_shift(kind, inp, BitVecVal(eax, 256)))
        stats["layouts"] += 257
        prove("shift_avx_reg_by_non_literal<%s> all counts 0..256" % kind, [], bad)


# ----------------------------------------------------------------------------------------- 5. BYTE
def run_byte():
    ix = BitVec("ix", 256)
    src = BitVec("src", 256)
    one, = [BitVecVal(1, 64)]
    # --- :4228 literal (rodata) or stack-offset source
    for src_kind in ("literal", "stack"):
        for iloc in ("G0", "G1", "G2", "S", "A"):
            for ilive in (False, True):
                for full in (False, True):
                    m = machine()
                    vs = VS(m)
                    ie = vs.add(E(ix, greg=int(iloc[1]) if iloc[0] == "G" else None, soff=iloc == "S", avx=0 if iloc == "A" else None, on_stack=ilive))
                    se = vs.add(E(src, soff=src_kind == "stack", on_stack=True, lit=True if src_kind == "literal" else None))
                    if full:
                        for g in range(3):
                            if vs.owner[g] is None:
                                vs.add(E(BitVec("o%d" % g, 256), greg=g, on_stack=True))
                    rbx = m.get("rbx")
                    label = "byte_non_literal_ix_%s_src ix=%s live=%s regs_full=%s" % (src_kind, iloc, ilive, full)
                    dst = vs.alloc_general_reg(reserved=(ie,))
                    d = vs.T[dst.greg]
                    for i in (1, 2, 3):
                        m.xor_(R32(d[i]), R32(d[i]))
                    zero_reg = d[1]
                    m.mov(R32(d[0]), 31)
                    if ie.greg is not None:
                        m.sub(d[0], vs.T[ie.greg][0])
                    elif ie.soff:
                        m.sub(d[0], Mem(ie.soff, 0))
                    else:
                        m.avx("vmovq")
                        m.setr("rax", Extract(63, 0, m.yget(ie.avx)))
                        m.sub(d[0], "rax")
                    m.cmov("b", d[0], zero_reg)
                    idx = m.get(d[0])
                    if NEG == "byteswap":
                        idx = 31 - idx
                    oob = UGT(idx, 31)
                    # movzx dst0, byte [src + dst0]   (stack offset, or rodata via lea rax)
                    if src_kind == "literal":
                        m.lea("rax", BitVec("rodata_addr", 64))
                    m._ins("movzx", False)
                    m.setr(d[0], ZeroExt(56, Extract(7, 0, LShR(src, ZeroExt(192, idx) * 8))))
                    m.cmov("b", d[0], zero_reg)
                    vs.test_high_bits192(ie, (dst, "BYTE"))
                    m.cmov("nz", d[0], zero_reg)
                    stats["layouts"] += 1
                    got = cat([m.get(r) for r in d])
                    prove(label, [], [got != spec_byte(ix, src), oob] + preserved(vs, m, rbx, label))
    # --- :4334 general-register source
    for sreg in range(3):
        for smode in ("dead", "live", "live+mem", "same"):
            iopts = ["same"] if smode == "same" else ["S", "A"] + ["G%d%s" % (g, s) for g in range(3) if g != sreg for s in ("dead", "live")]
            for iopt in iopts:
                for full in (False, True):
                    m = machine()
                    vs = VS(m)
                    se = vs.add(E(src, greg=sreg, soff="mem" in smode, on_stack=smode.startswith("live")))
                    if iopt == "same":
                        ie = se
                        cons = [ix == src]
                    else:
                        cons = []
                        if iopt in ("S", "A"):
                            ie = vs.add(E(ix, soff=iopt == "S", avx=0 if iopt == "A" else None, on_stack=iopt == "S"))
                        else:
                            ie = vs.add(E(ix, greg=int(iopt[1]), on_stack="live" in iopt))
                    if full:
                        for g in range(3):
                            if vs.owner[g] is None:
                                vs.add(E(BitVec("o%d" % g, 256), greg=g, on_stack=True))
                    rbx = m.get("rbx")
                    label = "byte_non_literal_ix_general_reg_src src=G%d/%s ix=%s regs_full=%s" % (sreg, smode, iopt, full)
                    sg = list(vs.T[se.greg])
                    dst = vs.alloc_or_release_general_reg(se, live=(ie,))
                    d = vs.T[dst.greg]
                    if ie.greg is not None:
                        ix0 = vs.T[ie.greg][0]
                    elif ie.soff:
                        m.mov("rax", Mem(ie.soff, 0)); ix0 = "rax"
                    else:
                        m.avx("vmovq"); m.setr("rax", Extract(63, 0, m.yget(ie.avx))); ix0 = "rax"
                    if sg[0] != d[0]:
                        m.mov(d[0], sg[0])
                    m.cmp(ix0, 24); m.cmov("b", d[0], sg[1])
                    m.cmp(ix0, 16); m.cmov("b", d[0], sg[2])
                    m.cmp(ix0, 8); m.cmov("b", d[0], sg[3])
                    m.mov(R32(d[1]), 31)
                    m.xor_(R32(d[2]), R32(d[2])); m.xor_(R32(d[3]), R32(d[3]))
                    m.sub(d[1], ix0)
                    m.cmov("b", d[0], d[2])
                    vs.test_high_bits192(ie, (dst, "BYTE"))
                    m.cmov("nz", d[0], d[2])
                    m.and_(d[1], 7)
                    m.shl(d[1], 3)
                    m.shrx(d[0], d[0], d[1])
                    m.movzx8(R32(d[0]), d[0])
                    m.xor_(R32(d[1]), R32(d[1]))
                    stats["layouts"] += 1
                    got = cat([m.get(r) for r in d])
                    prove(label, cons, [got != spec_byte(ix, src)] + preserved(vs, m, rbx, label))
    # --- :4434 AVX source: result byte selected with vpermps + vpshufb
    for iloc in ("G0", "S", "A"):
        for ilive in (False, True):
            m = machine()
            vs = VS(m)
            ie = vs.add(E(ix, greg=0 if iloc == "G0" else None, soff=iloc == "S", avx=1 if iloc == "A" else None, on_stack=ilive))
            se = vs.add(E(src, avx=0, on_stack=True))
            rbx = m.get("rbx")
            label = "byte_non_literal_ix_avx_reg_src ix=%s live=%s" % (iloc, ilive)
            vs.test_high_bits192(ie, (se, "BYTE"))
            if ie.greg is not None:
                m.mov("rax", vs.T[ie.greg][0])
            elif ie.soff:
                m.mov("rax", Mem(ie.soff, 0))
            else:
                m.avx("vmovq"); m.setr("rax", Extract(63, 0, m.yget(ie.avx)))
            m.cmov("nz", "rax", BitVecVal(32, 64))
            m.sub("rax", 31)
            m.cmov("a", "rax", BitVecVal(1, 64))
            m.neg("rax")
            eax = Extract(31, 0, m.get("rax"))
            sel = LShR(eax, 2) & 7                                   # vmovd ; vpsrld 2 ; vpermps index (low 3 bits)
            sdw = dws(src)
            dw = sdw[7]
            for j in range(6, -1, -1):
                dw = If(sel == j, sdw[j], dw)
            m.and_(R32("rax"), 0xe3)
            ctl = Extract(7, 0, m.get("rax"))                        # vpinsrb scratch, eax, 0 ; other control bytes 0xff
            # vpshufb xmm: byte0 = ctl[7] ? 0 : dst.xmm[ctl & 15]; bytes 0..3 of dst.xmm are `dw`, 4..15 are permuted dword 0 of
            # scratch = src[0] (indices of the other dwords are 0) -- model the whole low xmm
            xmm = Concat(sdw[0], sdw[0], sdw[0], dw)
            b0 = Extract(7, 0, LShR(xmm, ZeroExt(120, ctl & 15) * 8))
            res = ZeroExt(248, If(Extract(7, 7, ctl) == 1, BitVecVal(0, 8), b0))
            stats["layouts"] += 1
            prove(label, [], [res != spec_byte(ix, src)] + preserved(vs, m, rbx, label))


def main():
    t0 = time.time()
    out = {"negctl": NEG, "sections": {}}
    plan = [("bounded_rax", run_bounded_rax), ("literal_shift", run_literal_shift), ("general_shift", run_general_shift),
            ("avx_shift", run_avx_shift), ("byte", run_byte)]
    for name, fn in plan:
        if ONLY and name not in ONLY:
            continue
        before = dict(stats)
        fn()
        d = {k: stats[k] - before[k] for k in stats}
        d["seconds"] = round(time.time() - t0, 1)
        out["sections"][name] = d
        print("%-16s %s" % (name, d), flush=True)
    out["total"] = dict(stats)
    out["failures"] = [list(map(str, f)) for f in fails]
    out["seconds"] = round(time.time() - t0, 1)
    here = os.path.dirname(os.path.abspath(__file__))
    tag = ("_negctl_" + NEG) if NEG else ""
    if ONLY:
        tag += "_" + "-".join(ONLY)
    json.dump(out, open(os.path.join(here, "..", "results", "z3_shift_byte%s.json" % tag), "w"), indent=1)
    print("TOTAL", stats, "seconds", out["seconds"])
    for f in fails[:6]:
        print("  FAIL", str(f)[:500])


if __name__ == "__main__":
    main()
