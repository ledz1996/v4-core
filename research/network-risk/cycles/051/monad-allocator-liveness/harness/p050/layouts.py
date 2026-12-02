"""Layout construction and value checks shared by the z3 driver and the transcription check."""
from z3 import *
from port import Emu, Elem, Lit, ConstLit, W, CLASSES
from x86m import Y, M, cat

NONLIT_LOCS = ["G", "A", "Sg", "Sa", "GSg", "ASa", "GA", "GASg"]
LIT_LOCS = ["L", "LA", "LG", "LSa"]


def mk(emu, name, locs, pattern=None, value=None):
    lit = None
    if pattern is not None:
        lit = Lit(pattern, name + "_lit") if not isinstance(pattern, int) else ConstLit(pattern)
        value = lit.term
    elif value is None:
        value = BitVec(name, 256)
    e = Elem(value, lit, name)
    g = a = s = None
    if "G" in locs:
        g = emu.gslot.index(None)
    if "A" in locs:
        a = emu.aslot.index(None)
    if "S" in locs:
        s = emu.new_off()
    emu.place(e, g=g, a=a, s=s)
    if "Sg" in locs:
        e.moved_from = "gpr"
    elif "Sa" in locs:
        e.moved_from = "avx"
    return e


def fill(emu, free_g, free_a):
    """occupy every remaining register with a live filler element when the layout has no free register"""
    fillers = []
    if not free_g:
        while None in emu.gslot:
            f = mk(emu, "fillg%d" % len(fillers), "G")
            emu.stack.append(f)
            fillers.append(f)
    if not free_a:
        while None in emu.aslot:
            f = mk(emu, "filla%d" % len(fillers), "A")
            emu.stack.append(f)
            fillers.append(f)
    emu.free_g, emu.free_a = True, True        # has_free_* now reads the slots
    return fillers


def contents(emu, e):
    """every (location, 256-bit term) the element claims"""
    out = []
    if e.g is not None:
        out.append(("G%d" % e.g, cat([emu.m.get(r) for r in emu.G[e.g]])))
    if e.a is not None:
        out.append(("A%d" % e.a, emu.m.yget(Y(e.a))))
    if e.s is not None:
        out.append(("S%d" % e.s, emu.m.load(emu.so_mem(e.s), 32)))
    if e.lit is not None:
        out.append(("L", e.lit.term))
    return out


def obligations(emu, result, expected, others):
    obs = []
    for loc, t in contents(emu, result):
        obs.append(("result@" + loc, t == expected))
    for o in others:
        for loc, t in contents(emu, o):
            obs.append(("%s@%s" % (o.name, loc), t == o.value))
    return obs


def prove(cons, obs, timeout=60000):
    s = Solver()
    s.set("timeout", timeout)
    s.add(cons)
    s.add(Not(And([c for _, c in obs])))
    r = s.check()
    if r == sat:
        m = s.model()
        bad = [n for n, c in obs if is_false(m.eval(c, model_completion=True))]
        return "sat", bad, m
    return str(r), [], None


def evm(op, a, b=None, k=None):
    if op == "add":
        return a + b
    if op == "sub":
        return a - b
    if op == "and_":
        return a & b
    if op == "or_":
        return a | b
    if op == "xor_":
        return a ^ b
    if op == "not":
        return ~a
    if op == "SHL":
        return a << k if k < 256 else BitVecVal(0, 256)
    if op == "SHR":
        return LShR(a, k) if k < 256 else BitVecVal(0, 256)
    if op == "SAR":
        return a >> min(k, 255)
    if op == "SIGNEXTEND":
        if k >= 31:
            return a
        bits = 8 * k + 8
        return SignExt(256 - bits, Extract(bits - 1, 0, a))
    raise KeyError(op)
