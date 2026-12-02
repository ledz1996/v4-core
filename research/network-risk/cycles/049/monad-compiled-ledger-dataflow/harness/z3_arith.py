"""z3 proofs: ADD, SUB, AND, OR, XOR, NOT as lowered by the Monad x86 emitter equal the EVM value, for all operand
values and every operand layout.

Entry points proved (emitter.cpp @ 2690448babbf): add :2490/:2499, sub :2447/:2456, and_ :2738/:2747, or_ :2799/:2808,
xor_ :2862/:2871, not_ :3065, with everything they call (see emport.py).

A layout fixes, for each operand: literal or not; which of the three general registers, a stack slot (written from a
general register or not) and an AVX register hold it (any non-empty subset); whether it stays on the EVM stack after
the pop (DUP'd) or dies; for a literal the class of each 64-bit limb (zero / all ones / fits imm32 / wider, plus the
uint32 split of limb 0 that picks the AVX load form).  It also fixes what the other general registers hold (free, a
live value held only in the register, a live value also held in a slot) and whether an AVX register is free.

Obligations per layout (one solver call, all operand values symbolic):
  R  every location the result element claims holds op(a, b)                       (EVM stack top = a)
  L  every element still on the stack (DUP'd operands, bystanders) still holds its value in every location it claims
  S  structural: no write to rbx/rbp/rsp, register tables consistent, at least one location per live element,
     no failed C++ line lookup, recorded call tree is a path through the C++ (transcribe.Checker)

usage: python3 -I z3_arith.py [--ops ADD,SUB,...] [--sets A,B,C,D,E,F,U] [--negctl NAME] [--quick] [--jobs N] [--seed 49]
negative controls (each must give SAT or a mismatch):
  adc2add     limb 2 of the ADD chain uses add instead of adc          (table read from the macro, entry replaced)
  dropborrow  limb 2 of the SUB chain uses sub instead of sbb
  skipzero    a zero literal limb is skipped after the chain started   (carry / borrow lost)
  avxnotmask  NOT on an AVX register: the all-ones mask is never built
  nobswap     (used by z3_mem.py)
"""
import sys, os, time, json, itertools, random, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import mach
from mach import limbs, cat, W256
import emport
from emport import Emitter, Elem, Lit, GPQ, default_cpp
from cpptext import Cpp
from transcribe import Checker

ARGS = sys.argv[1:]


def arg(name, default=None):
    if name in ARGS:
        return ARGS[ARGS.index(name) + 1]
    return default


NEG = arg("--negctl")
QUICK = "--quick" in ARGS
SEED = int(arg("--seed", "49"))
CPP_PATH = arg("--cpp", default_cpp())
N_AVX = 4

SPEC = {"ADD": lambda a, b: a + b, "SUB": lambda a, b: a - b, "AND": lambda a, b: a & b, "OR": lambda a, b: a | b,
        "XOR": lambda a, b: a ^ b}
METHOD = {"ADD": "add", "SUB": "sub", "AND": "and_", "OR": "or_", "XOR": "xor_"}

# ---------------------------------------------------------------------------------------------- layout space
NONLIT = [("n", g, s, a, lv) for g in (None, 0, 1, 2) for s in (None, "Gpr", "Avx") for a in (False, True) for lv in (False, True)
          if g is not None or s or a]
NONLIT_R = [("n", 0, None, False, False), ("n", 2, None, False, True), ("n", None, "Gpr", False, False), ("n", None, "Avx", False, True),
            ("n", None, None, True, False), ("n", None, None, True, True), ("n", 1, "Avx", False, True), ("n", None, "Avx", True, False)]


def lit_classes():
    out = []
    for c in itertools.product("ZFBX", repeat=4):
        c = "".join(c)
        if c[1:] == "ZZZ":
            continue
        out.append(c)
    out += [c + "ZZZ" for c in "ZFPNVU"]
    return out


LITCLS = lit_classes()
LITCLS_R = ["PZZZ", "NZZZ", "VZZZ", "UZZZ", "ZBZZ", "ZZZX", "BZBZ", "XZXZ", "FFFZ", "ZFFF", "FFZZ", "BBBB", "XXXX", "FZFB", "ZZBX", "XBFZ"]
LITLOC = [(g, s, a) for g in (None, 0, 1, 2) for s in (None, "Gpr", "Avx") for a in (False, True)]


def lit(cls, g=None, s=None, a=False, lv=False):
    return ("l", cls, g, s, a, lv)


def reg_fill(used):
    """what the general registers not used by the operands hold: every free / live-in-register-only combination,
    plus the combination where each holds a live value that also has a stack slot"""
    free = [i for i in range(3) if i not in used]
    out = [dict(zip(free, combo)) for combo in itertools.product("fb", repeat=len(free))]
    if free:
        out.append(dict(zip(free, "s" * len(free))))
        if len(free) > 1:
            out.append(dict(zip(free, "sb" + "f" * (len(free) - 2))))
    return out


def reg_fill_small(used):
    free = [i for i in range(3) if i not in used]
    return [dict(zip(free, combo)) for combo in ({"f" * len(free), "b" * len(free)})]


def greg_of(s):
    return s[1] if s[0] == "n" else (None if s[0] == "v" else s[2])


def cases(op, sets):
    """yield (op, A, B, same, fill, avxfree)"""
    binary = op != "NOT"
    if not binary:
        if "U" in sets:
            for a in NONLIT:
                for fill in reg_fill({a[1]} - {None}):
                    for af in (True, False):
                        yield (op, a, None, False, fill, af)
            for c in LITCLS_R:
                yield (op, lit(c), None, False, {}, True)
        return
    if "A" in sets:      # non-literal x non-literal, every layout
        for a in NONLIT:
            for b in NONLIT:
                if a[1] is not None and a[1] == b[1]:
                    continue
                used = {a[1], b[1]} - {None}
                for fill in reg_fill(used):
                    for af in (True, False):
                        yield (op, a, b, False, fill, af)
    if "B" in sets:      # the same element twice (DUP1 op)
        for a in NONLIT:
            for fill in reg_fill({greg_of(a)} - {None}):
                for af in (True, False):
                    yield (op, a, a, True, fill, af)
        for a in [lit(c, g, s, x, lv) for c in LITCLS_R for (g, s, x) in LITLOC for lv in (False, True)]:
            for k, fill in enumerate(reg_fill_small({greg_of(a)} - {None})):
                yield (op, a, a, True, fill, k == 0)
    if "C" in sets:      # pure literal in every limb class x representative non-literal layouts, both orders
        for c in LITCLS:
            for lv in (False, True):
                for n in NONLIT_R:
                    for fill in reg_fill_small({n[1]} - {None}):
                        yield (op, lit(c, lv=lv), n, False, fill, not lv)
                        yield (op, n, lit(c, lv=lv), False, fill, lv)
    if "D" in sets:      # literal that is also held in registers / a slot x representative non-literal layouts
        for c in LITCLS_R:
            for (g, s, x) in LITLOC:
                if g is None and not s and not x:
                    continue
                for lv in (False, True):
                    for n in NONLIT_R[(1 if lv else 0)::2]:
                        if n[1] is not None and n[1] == g:
                            continue
                        fill = reg_fill_small({n[1], g} - {None})[-1 if lv else 0]
                        yield (op, lit(c, g, s, x, lv), n, False, fill, True)
                        yield (op, n, lit(c, g, s, x, lv), False, fill, False)
    if "E" in sets:      # every non-literal layout x representative literal classes, both orders
        for n in NONLIT:
            for c in LITCLS_R:
                for fill in reg_fill_small({n[1]} - {None}):
                    yield (op, lit(c), n, False, fill, True)
                    yield (op, n, lit(c, lv=True), False, fill, False)
    if "F" in sets:      # random sample of the full cross product (literal with any locations x any non-literal x fills)
        rnd = random.Random(SEED * 1000 + sum(map(ord, op)))
        for _ in range(4000 if not QUICK else 300):
            c = rnd.choice(LITCLS)
            g, s, x = rnd.choice(LITLOC)
            n = rnd.choice(NONLIT)
            if n[1] is not None and n[1] == g:
                continue
            l = lit(c, g, s, x, rnd.random() < 0.5)
            fill = rnd.choice(reg_fill({n[1], g} - {None}))
            af = rnd.random() < 0.5
            if rnd.random() < 0.5:
                yield (op, l, n, False, fill, af)
            else:
                yield (op, n, l, False, fill, af)
    if "S" in sets:      # the literal operands of this checkout's PoolManager, as concrete values, at their operand position
        sj = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "ledger_sites.json")))
        seen = set()
        for st in sj["sites"]:
            if st["op"] != op or not st.get("emits") or not st.get("literal"):
                continue
            side = "a" if st["a"].startswith("lit:") else "b"
            v = int(st["literal"], 16)
            if (side, v) in seen:
                continue
            seen.add((side, v))
            for n in NONLIT:
                for k, fill in enumerate(reg_fill_small({n[1]} - {None})):
                    for lv in (False, True):
                        l = ("v", v, lv)
                        yield (op, l, n, False, fill, bool(k) ^ lv) if side == "a" else (op, n, l, False, fill, bool(k) ^ lv)
    if "G" in sets:      # literal x literal (folded by the compiler)
        for c1 in LITCLS_R:
            for c2 in LITCLS_R:
                yield (op, lit(c1), lit(c2), False, {}, True)


# ---------------------------------------------------------------------------------------------- one layout
CPP = None
CHK = None
CACHE = {}


def mk(em, name, spec, avx_ix):
    e = Elem(BitVec(name, 256))
    e.name = name
    if spec[0] == "n":
        _, g, s, a, lv = spec
    elif spec[0] == "v":
        _, val, lv = spec
        g = s = None
        a = False
        e.lit = Lit(name, value=val)
    else:
        _, cls, g, s, a, lv = spec
        e.lit = Lit(name, cls)
    e.greg = g
    if s:
        e.soff, e.mf = "S_" + name, s
    if a:
        e.avx = avx_ix
    e.on_stack = lv
    em.place(e)
    return e


def run(case, neg=None):
    op, sa, sb, same, fill, avxfree = case
    Elem.n = 0
    mach._fresh[0] = 0
    em = Emitter(CPP, n_avx=N_AVX, neg=neg)
    A = mk(em, "A", sa, 0)
    B = A if same else (mk(em, "B", sb, 1) if sb is not None else None)
    others = []
    for r, kind in sorted(fill.items()):
        if kind == "f":
            continue
        e = Elem(BitVec("G%d" % r, 256))
        e.name = "G%d" % r
        e.greg, e.on_stack = r, True
        if kind == "s":
            e.soff, e.mf = "S_G%d" % r, "Gpr"
        em.place(e)
        others.append(e)
    if not avxfree:
        for i in range(N_AVX):
            if em.st.a[i] is None:
                e = Elem(BitVec("V%d" % i, 256))
                e.name = "V%d" % i
                e.avx, e.on_stack = i, True
                em.place(e)
                others.append(e)
    try:
        if op == "NOT":
            r = em.not_(A)
            spec = ~A.value
        else:
            r = getattr(em, METHOD[op])(A, B)
            spec = SPEC[op](A.value, B.value)
    except AssertionError as ex:
        return dict(status="port-assert", detail=str(ex))
    structural = list(em.m.violations) + list(em.errors)
    structural += CHK.check(em.root)
    obl = []
    locs = em.holds(r)
    if not locs:
        structural.append("result element has no location")
    for where, term in locs:
        obl.append(("R:" + where, term == spec))
    livelist = [e for e in [A, B] + others if e is not None and e.on_stack and e is not r]
    seen = set()
    for e in livelist:
        if id(e) in seen:
            continue
        seen.add(id(e))
        ls = em.holds(e)
        if not ls:
            structural.append("live element %s has no location" % e.name)
        for where, term in ls:
            obl.append(("L:%s:%s" % (e.name, where), term == e.value))
    # register tables: one owner per register, owner agrees
    for e in [r] + livelist:
        if e.greg is not None and em.st.g[e.greg] is not e:
            structural.append("general register %d owner mismatch" % e.greg)
        if e.avx is not None and em.st.a[e.avx] is not e:
            structural.append("AVX register %d owner mismatch" % e.avx)
    claims = [(e.greg, e.avx, e.soff) for e in {id(x): x for x in [r] + livelist}.values()]
    for k in range(3):
        vals = [c[k] for c in claims if c[k] is not None]
        if len(vals) != len(set(vals)):
            structural.append("two live elements claim the same %s" % ("general register", "AVX register", "stack slot")[k])
    if structural:
        return dict(status="structural", detail=structural[:3], trace=em.m.trace)
    cons = em.cons
    claim = And([o for _, o in obl]) if obl else BoolVal(True)
    key = hashlib.sha1((Solver().sexpr() + And(cons + [Not(claim)]).sexpr()).encode()).hexdigest()
    if key in CACHE:
        st = CACHE[key]
    else:
        s = SolverFor("QF_BV")
        s.set("timeout", 120000)
        s.add(cons)
        s.add(Not(claim))
        st = str(s.check())
        CACHE[key] = st
    out = dict(status=st, key=key)
    if st == "sat":
        s = SolverFor("QF_BV")
        s.add(cons)
        s.add(Not(claim))
        s.check()
        md = s.model()
        failed = [n for n, o in obl if is_false(md.eval(o, model_completion=True))]
        out["failed"] = failed
        out["witness"] = {str(d): hex(md[d].as_long()) for d in md.decls() if str(d) in ("A", "B")}
        out["trace"] = em.m.trace
    return out


def work(chunk):
    global CPP, CHK
    if CPP is None:
        CPP = Cpp(CPP_PATH)
        CHK = Checker(CPP)
    res = dict(n=0, unsat=0, sat=0, unknown=0, structural=0, port_assert=0, solver_calls=0, bad=[], paths={})
    before = len(CACHE)
    for case in chunk:
        r = run(case, NEG)
        res["n"] += 1
        st = r["status"]
        if st == "unsat":
            res["unsat"] += 1
        elif st == "sat":
            res["sat"] += 1
            if len(res["bad"]) < 5:
                res["bad"].append(dict(case=repr(case), **{k: (v if k != "trace" else v[-12:]) for k, v in r.items()}))
        elif st == "structural":
            res["structural"] += 1
            if len(res["bad"]) < 5:
                res["bad"].append(dict(case=repr(case), detail=r["detail"]))
        elif st == "port-assert":
            res["port_assert"] += 1
            if len(res["bad"]) < 5:
                res["bad"].append(dict(case=repr(case), detail=r["detail"]))
        else:
            res["unknown"] += 1
            res["bad"].append(dict(case=repr(case), status=st))
    res["solver_calls"] = len(CACHE) - before
    res["chk"] = CHK.summary()
    res["hit"] = sorted(CHK.hit)
    res["fn_hit"] = sorted(CHK.fn_hit.items())
    res["mismatches"] = CHK.mismatches[:5]
    return res


def main():
    ops = arg("--ops", "ADD,SUB,AND,OR,XOR,NOT").split(",")
    sets = arg("--sets", "A,B,C,D,E,F,G,U").split(",")
    jobs = int(arg("--jobs", "2"))
    t0 = time.time()
    summary = {}
    allhit, fnhit = set(), {}
    for op in ops:
        cs = list(cases(op, sets))
        if QUICK:
            rnd = random.Random(SEED)
            rnd.shuffle(cs)
            cs = cs[:int(arg("--quick-n", "600"))]
        chunks = [cs[i::jobs * 4] for i in range(jobs * 4)]
        if jobs > 1:
            import multiprocessing as mp
            with mp.Pool(jobs) as pool:
                rs = pool.map(work, chunks)
        else:
            rs = [work(c) for c in chunks]
        tot = dict(layouts=0, unsat=0, sat=0, unknown=0, structural=0, port_assert=0, solver_calls=0, bad=[], mismatches=[])
        for r in rs:
            tot["layouts"] += r["n"]
            for k in ("unsat", "sat", "unknown", "structural", "port_assert", "solver_calls"):
                tot[k] += r[k]
            tot["bad"] += r["bad"]
            tot["mismatches"] += r["mismatches"]
            allhit |= {tuple(h) for h in r["hit"]}
            fnhit.update(dict(r["fn_hit"]))
        tot["bad"] = tot["bad"][:6]
        tot["mismatches"] = tot["mismatches"][:3]
        tot["seconds"] = round(time.time() - t0, 1)
        summary[op] = tot
        print(op, {k: v for k, v in tot.items() if k not in ("bad", "mismatches")}, flush=True)
        for b in tot["bad"][:2]:
            print("   ", json.dumps(b, default=str)[:900], flush=True)
    out = dict(negctl=NEG, quick=QUICK, seed=SEED, sets=sets, ops=summary, instruction_sites_hit=sorted(allhit),
               ported_methods_reached=sorted(fnhit.items()), cpp=os.path.relpath(CPP_PATH, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
    here = os.path.dirname(os.path.abspath(__file__))
    name = arg("--out", "z3_arith%s%s.json" % ("_negctl_" + NEG if NEG else "", "_quick" if QUICK else ""))
    json.dump(out, open(os.path.join(here, "..", "results", name), "w"), indent=1, default=str)
    print("total", sum(v["layouts"] for v in summary.values()), "layouts,", sum(v["sat"] for v in summary.values()), "SAT,",
          sum(v["unknown"] for v in summary.values()), "unknown,", sum(v["structural"] + v["port_assert"] for v in summary.values()),
          "structural, %.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
