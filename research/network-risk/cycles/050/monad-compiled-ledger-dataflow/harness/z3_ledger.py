"""z3 equality proofs: Monad x86 lowering == EVM semantics, at the ledger sites' opcodes, over all operand layouts.

usage: python3 -I z3_ledger.py <section> [--fault NAME] [--quick] [--out FILE] [--shard i/n]
sections: binop-nonlit, binop-lit, not, shift, signext, mload, mstore, all

A layout proof asserts the class constraints of any literal and asks z3 for an assignment where the result
(in every location it claims) differs from the EVM value, or any other live element lost its value.
UNSAT = equal for all operands.  With --fault the same enumeration is run on a port with a planted fault and
the number of SAT layouts is reported (negative control).
"""
import sys, os, json, time, itertools, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
sys.setrecursionlimit(100000)
import port
from port import Emu, Elem, Lit, ConstLit, W, CLASSES, bounded32
from layouts import mk, fill, contents, obligations, prove, evm, NONLIT_LOCS, LIT_LOCS
from x86m import Y, M

BINOPS = ["add", "sub", "and_", "or_", "xor_"]
FREE = [(True, True), (True, False), (False, True), (False, False)]
LIT_SAMPLE = ["ZZZZ", "MMMM", "PZZZ", "ZPZZ", "NMMM", "UZZZ", "WZZZ", "MMZZ", "PNUW", "WWWW", "ZWZN", "MZMZ"]


class Stats:
    def __init__(self):
        self.d = dict(layouts=0, unsat=0, sat=0, unknown=0, skipped_fold=0, paths={})
        self.sat_examples = []

    def add(self, r, desc, bad):
        self.d["layouts"] += 1
        self.d[r if r in ("unsat", "sat") else "unknown"] += 1
        if r != "unsat" and len(self.sat_examples) < 5:
            self.sat_examples.append(dict(layout=desc, result=r, failed=bad[:6]))


def run_binop(op, a_spec, b_spec, live, free, swap, faults, same=False):
    emu = Emu(faults)
    a = mk(emu, "a", a_spec[0], a_spec[1])
    b = a if same else mk(emu, "b", b_spec[0], b_spec[1])
    others = []
    if live[0]:
        emu.stack.append(a)
    if live[1] and not same:
        emu.stack.append(b)
    fillers = fill(emu, *free)
    others = list(emu.stack)
    expected = evm(op, a.value, b.value)
    cons = (a.lit.cons if a.lit is not None else []) + (b.lit.cons if b.lit is not None else [])
    if op in ("add", "sub"):
        r, path = emu.op_add_sub(op, a, b, (), swap)
    else:
        r, path = emu.op_logic(op, a, b, (), swap)
    return emu, r, path, expected, cons, others


def sec_binop_nonlit(st, faults, quick, ops=None):
    for op in (ops or BINOPS):
        locs = NONLIT_LOCS if not quick else ["G", "A", "Sg", "Sa"]
        for la, lb in itertools.product(locs, locs + ["same"]):
            for live in itertools.product([False, True], repeat=2):
                for free in FREE:
                    for swap in ((False, True) if op != "sub" else (False,)):
                        same = lb == "same"
                        emu, r, path, exp, cons, others = run_binop(op, (la, None), (lb if not same else la, None), live, free, swap, faults, same)
                        res, bad, _ = prove(cons, obligations(emu, r, exp, others))
                        st.add(res, dict(op=op, a=la, b=lb, live=live, free=free, swap=swap, path=path), bad)
                        st.d["paths"][path] = st.d["paths"].get(path, 0) + 1


def patterns(quick):
    if quick:
        return LIT_SAMPLE
    return ["".join(p) for p in itertools.product(CLASSES, repeat=4)]


LIT_LAYOUTS = [("L", "G", (True, True)), ("L", "Sg", (True, True)), ("L", "A", (True, True)), ("LA", "Sa", (True, True)),
               ("LG", "Sg", (True, True)), ("L", "G", (False, False))]


def sec_binop_lit(st, faults, quick, shard=(0, 1), ops=None):
    """one operand a literal: every limb-class pattern (ADD/SUB: Z,P,B,X - all 2^256 values; AND/OR/XOR:
    Z,P,U,W,N,M - all values) on the layouts that reach each literal-consuming emitter path"""
    for op in (ops or BINOPS):
        cl = port.ARITH_CLASSES if op in ("add", "sub") else CLASSES
        pats = ["".join(p) for p in itertools.product(cl, repeat=4)]
        if quick:
            pats = pats[::37]
        for pi, pat in enumerate(pats):
            if pi % shard[1] != shard[0]:
                continue
            for lit_side in (0, 1):
                for llocs, olocs, free in LIT_LAYOUTS:
                    for swap in ((False, True) if op != "sub" else (False,)):
                        lit_spec = (llocs, pat)
                        o_spec = (olocs, None)
                        a_spec, b_spec = (lit_spec, o_spec) if lit_side == 0 else (o_spec, lit_spec)
                        emu, r, path, exp, cons, others = run_binop(op, a_spec, b_spec, (False, False), free, swap, faults)
                        res, bad, _ = prove(cons, obligations(emu, r, exp, others))
                        st.add(res, dict(op=op, pat=pat, lit_side=lit_side, llocs=llocs, olocs=olocs,
                                         free=free, swap=swap, path=path), bad)
                        st.d["paths"][path] = st.d["paths"].get(path, 0) + 1


def sec_not(st, faults, quick):
    for loc in NONLIT_LOCS:
        for live in (False, True):
            for free in FREE:
                emu = Emu(faults)
                a = mk(emu, "a", loc)
                if live:
                    emu.stack.append(a)
                fill(emu, *free)
                others = list(emu.stack)
                r, path = emu.op_not(a)
                res, bad, _ = prove([], obligations(emu, r, evm("not", a.value), others))
                st.add(res, dict(op="not", loc=loc, live=live, free=free, path=path), bad)
    # literal operand: folded by the compiler (no code); recorded
    st.d["paths"]["not literal -> compile-time fold"] = 1


def sec_shift(st, faults, quick):
    shifts = list(range(0, 257)) + [300, (1 << 255) + 7]
    if quick:
        shifts = [1, 63, 64, 65, 127, 128, 129, 191, 192, 255, 256, 300]
    for kind in ("SAR", "SHL", "SHR"):
        for k in shifts:
            for loc in (["G", "A", "Sg", "Sa", "GSg", "ASa", "GA"] if not quick else ["G", "A", "Sg"]):
                for live in (False, True):
                    for free in ([(True, True), (False, False)] if loc in ("G", "A") else [(True, True)]):
                        emu = Emu(faults)
                        v = mk(emu, "v", loc)
                        if live:
                            emu.stack.append(v)
                        fill(emu, *free)
                        others = list(emu.stack)
                        r, path = emu.shift_by_literal(kind, k, v)
                        exp = evm(kind, v.value, k=k if k < 256 else 256)
                        res, bad, _ = prove([], obligations(emu, r, exp, others))
                        st.add(res, dict(op=kind, k=k if k < 1000 else "2^255+7", loc=loc, live=live, free=free, path=path), bad)


def sec_signext(st, faults, quick):
    ixs = list(range(0, 33)) + [1 << 200]
    if quick:
        ixs = [0, 1, 2, 3, 7, 8, 15, 16, 30, 31]
    for k in ixs:
        for loc in (NONLIT_LOCS if not quick else ["G", "A", "Sg"]):
            for live in (False, True):
                for free in ([(True, True), (False, False)] if loc in ("G", "A") else [(True, True)]):
                    emu = Emu(faults)
                    v = mk(emu, "v", loc)
                    if live:
                        emu.stack.append(v)
                    fill(emu, *free)
                    others = list(emu.stack)
                    r, path = emu.op_signextend(k, v)
                    exp = evm("SIGNEXTEND", v.value, k=k if k < 31 else 31)
                    res, bad, _ = prove([], obligations(emu, r, exp, others))
                    st.add(res, dict(op="SIGNEXTEND", k=k if k < 1000 else "2^200", loc=loc, live=live, free=free, path=path), bad)


def evm_bytes_be(v):
    """EVM memory image of a 256-bit word: byte 0 = most significant"""
    return [Extract(255 - 8 * i, 248 - 8 * i, v) for i in range(32)]


def sec_mload(st, faults, quick):
    """MLOAD value path: read_mem_be from EVM memory bytes b0..b31 at the touched address"""
    for free_g in (True, False):
        emu = Emu(faults)
        fill(emu, free_g, True)
        others = list(emu.stack)
        base = M("evmmem", 0, 8)
        bs = [emu.m.membyte("evmmem", i) for i in range(32)]
        exp = Concat(*bs)                       # b0 most significant
        r = emu.read_mem_be(base)
        res, bad, _ = prove([], obligations(emu, r, exp, others))
        st.add(res, dict(op="MLOAD", free_g=free_g), bad)


def sec_mstore(st, faults, quick):
    """MSTORE value path: mov_stack_elem_to_mem_be writes the EVM big-endian image"""
    def check(emu, v, others, cons, desc):
        base = M("evmmem", 0, 8)
        emu.mov_stack_elem_to_mem_be(v, base)
        img = [emu.m.membyte("evmmem", i) for i in range(32)]
        want = evm_bytes_be(v.value)
        obs = [("byte%d" % i, img[i] == want[i]) for i in range(32)]
        for o in others:
            for loc, t in contents(emu, o):
                obs.append(("%s@%s" % (o.name, loc), t == o.value))
        res, bad, _ = prove(cons, obs)
        st.add(res, desc, bad)

    for loc in NONLIT_LOCS:
        for free in FREE:
            emu = Emu(faults)
            v = mk(emu, "v", loc)
            emu.stack.append(v)
            fill(emu, *free)
            check(emu, v, list(emu.stack), [], dict(op="MSTORE", loc=loc, free=free))
    # literal value: the compiler stores bswap(literal) via mov_literal_to_ymm; enumerate the class pattern of the
    # swapped value (that is what selects the branch)
    for pat in patterns(quick):
        emu = Emu(faults)
        sw = Lit(pat, "sw")
        orig = Concat(*[Extract(8 * i + 7, 8 * i, sw.term) for i in range(32)])
        lit = Lit.__new__(Lit)
        lit.pattern, lit.term, lit.cons = None, orig, []
        lit.rep = int.from_bytes(sw.rep.to_bytes(32, "big"), "little")
        v = Elem(orig, lit, "vlit")
        check(emu, v, [], sw.cons, dict(op="MSTORE", loc="L", pattern_of_bswap=pat))


ABI_LOCS = ["L", "G0", "G1", "G2", "A", "Sg", "Sa", "G0A", "G1A", "G1Sg"]


def mk_arg(emu, name, loc, pattern="PNUW"):
    if loc == "L":
        return mk(emu, name, "L", pattern)
    e = Elem(BitVec(name, 256), None, name)
    g = int(loc[1]) if loc.startswith("G") else None
    sflag = "S" in loc
    if g is not None and emu.gslot[g] is not None:
        g, sflag = None, True                    # register taken by an earlier argument: keep it in memory
    emu.place(e, g=g, a=(emu.aslot.index(None) if "A" in loc else None), s=(emu.new_off() if sflag else None))
    e.moved_from = "gpr" if "Sg" in loc else ("avx" if "Sa" in loc else None)
    return e


def abi_check(emu, name, args_evm, result, passed, remaining):
    """after call_impl: every parameter register / stack slot holds what the runtime function expects"""
    sig = port.SIGS[name]
    obs = []
    ai = 0

    def param(i):
        if i < 6:
            r = port.ARG_REGS[i]
            return ("reg", r)
        return ("stk", ("rsp", port.SP_OFFSET_ARG[i - 6]))

    for i, k in enumerate(sig):
        kind, where = param(i)
        if k == "ctx":
            obs.append(("ctx", emu.m.get(where) == BitVec("init_rbx", 64) if kind == "reg" else BoolVal(False)))
        elif k == "gas":
            if kind == "reg":
                obs.append(("gas", emu.m.get(where) == BitVecVal(remaining & ((1 << 64) - 1), 64)))
            else:
                obs.append(("gas", emu.m.load(M(where[0], where[1], 8), 8) == BitVecVal(remaining & ((1 << 64) - 1), 64)))
        else:
            ptr = emu.m.ptr.get(where) if kind == "reg" else emu.m.mptr.get(where)
            if ptr is None:
                obs.append(("param%d-not-a-pointer" % i, BoolVal(False)))
                continue
            if k == "res":
                obs.append(("result-ptr", BoolVal(ptr == ("rbp", 32 * result.s))))
            else:
                v = emu.m.load(M(ptr[0], ptr[1], 8), 32)
                obs.append(("arg%d(%s)" % (ai, ["gas", "address", "value", "argsOffset", "argsSize", "retOffset", "retSize"][ai] if name == "call" else ai),
                            v == args_evm[ai]))
                ai += 1
    return obs


def sec_abi(st, faults, quick):
    import random
    rnd = random.Random(50)
    for name, sig in port.SIGS.items():
        n = sum(1 for k in sig if k == "in")
        combos = set()
        for j in range(n):                       # one argument swept over every location, the others rotating
            for li, loc in enumerate(ABI_LOCS):
                combos.add(tuple(loc if q == j else ABI_LOCS[(li + q + 1) % len(ABI_LOCS)] for q in range(n)))
        for _ in range(60 if not quick else 10):
            combos.add(tuple(rnd.choice(ABI_LOCS) for _ in range(n)))
        for combo in sorted(combos):
            for same in ([None] + ([(0, n - 1)] if n > 1 else [])):
                for free_a in (True, False):
                    emu = Emu(faults)
                    elems = []
                    for q, loc in enumerate(combo):
                        if same and q == same[1]:
                            elems.append(elems[same[0]])
                            continue
                        elems.append(mk_arg(emu, "arg%d" % q, loc))
                    keep = mk(emu, "keep", "Sg")         # a live element below the arguments
                    fillers = fill(emu, True, free_a)
                    emu.stack = fillers + [keep] + list(reversed(elems))    # elems[0] is the top of the EVM stack
                    others = [x for x in emu.stack if not any(x is e for e in elems)]
                    rem = 1234
                    args_evm = [e.value for e in elems]
                    cons = []
                    for e in elems:
                        if e.lit is not None:
                            cons += e.lit.cons
                    result, passed = emu.call_runtime(name, rem)
                    obs = abi_check(emu, name, args_evm, result, passed, rem)
                    # elements still on the stack below the arguments keep their values; caller-saved registers
                    # are dead after the call, so only stack offsets and callee-saved registers count
                    for o in others:
                        if o is result:
                            continue
                        for loc, t in contents(emu, o):
                            if loc.startswith("G") and int(loc[1:]) in (1, 2):
                                continue
                            obs.append(("%s@%s" % (o.name, loc), t == o.value))
                    res, bad, _ = prove(cons, obs)
                    st.add(res, dict(op=name, combo=combo, same=same, free_a=free_a), bad)


def sec_membound(st, faults, quick):
    """touch_memory's offset check (is_bounded_by_bits<28>, 6197): the code jumps to the error label iff the EVM
    offset is >= 2^28 (runtime get_memory_offset would also fail: types.hpp:347), else the returned register holds
    the offset; a live operand keeps its value."""
    bits = 28
    for loc in ["G", "A", "Sg", "Sa", "GSg", "GA"]:
        for live in (False, True):
            emu = Emu(faults)
            v = mk(emu, "v", loc)
            if live:
                emu.stack.append(v)
            others = list(emu.stack)
            ret = emu.is_bounded_by_bits(v, bits)
            jumped = Or([c for _, c in emu.m.branches]) if emu.m.branches else BoolVal(False)
            inb = ULT(v.value, 1 << bits)
            obs = [("jump<=>out-of-bounds", jumped == Not(inb))]
            reg = ret[1]
            obs.append(("offset-register", Implies(inb, emu.m.get(reg) == Extract(63, 0, v.value))))
            for o in others:
                for l, t in contents(emu, o):
                    obs.append(("%s@%s" % (o.name, l), t == o.value))
            res, bad, _ = prove([], obs)
            st.add(res, dict(op="is_bounded_by_bits", loc=loc, live=live), bad)
    for val in (0, (1 << bits) - 1, 1 << bits, 1 << 64, 1 << 255):
        emu = Emu(faults)
        v = mk(emu, "v", "L", val)
        ret = emu.is_bounded_by_bits(v, bits)
        ok = (ret is None) == (val >= 1 << bits) and (ret is None or ret[1] == val)
        st.add("unsat" if ok else "sat", dict(op="is_bounded_by_bits", literal=hex(val)), [] if ok else ["literal"])


SECTIONS = dict(binop_nonlit=sec_binop_nonlit, binop_lit=sec_binop_lit, not_=sec_not, shift=sec_shift,
                signext=sec_signext, mload=sec_mload, mstore=sec_mstore, abi=sec_abi, membound=sec_membound)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("section")
    ap.add_argument("--fault", action="append", default=[])
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--ops")
    a = ap.parse_args()
    secs = list(SECTIONS) if a.section == "all" else a.section.split(",")
    out = {}
    for s in secs:
        st = Stats()
        t0 = time.time()
        if s == "binop_lit":
            i, n = map(int, a.shard.split("/"))
            sec_binop_lit(st, a.fault, a.quick, (i, n), a.ops.split(",") if a.ops else None)
        elif s == "binop_nonlit" and a.ops:
            sec_binop_nonlit(st, a.fault, a.quick, a.ops.split(","))
        else:
            SECTIONS[s](st, a.fault, a.quick)
        st.d["seconds"] = round(time.time() - t0, 1)
        out[s] = dict(st.d, sat_examples=st.sat_examples, faults=a.fault, quick=a.quick, shard=a.shard)
        print(s, json.dumps({k: v for k, v in st.d.items() if k != "paths"}), flush=True)
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
