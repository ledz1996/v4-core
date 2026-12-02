"""z3 proofs: MLOAD, MSTORE, CALLER, ADDRESS, CALLVALUE, RETURNDATASIZE and GAS as lowered by the Monad x86 emitter
(commit 2690448babbf) read and write the EVM value: byte order of memory words, the bounds test of the offset, the
address that is dereferenced, the registers assumed preserved across monad_vm_runtime_increase_memory_raw_*.

Entry points: mload :3345, mstore :3362, touch_memory :6277, is_bounded_by_bits :6197, read_mem_be :2346,
mov_stack_elem_to_mem_be :2360, bswap_to_ymm :2315, caller :3131, address :3125, callvalue :3137,
returndatasize :3152, gas :3106 and what they call (emport.py).

Model of the raw memory-increase routine (runtime/context.S, read in this cycle): reached only when the `jae` after
the size compare is not taken; scratch rdi, rsi, rcx, rdx, ymm5..ymm15; preserved rax, rsp, rbp, rbx, r8..r15,
ymm0..ymm4; the memory data pointer in the context may change.

Obligations (per layout, all values symbolic):
  E  the jumps to the Error label are taken exactly when the offset is >= 2^28        (runtime::Memory::offset_bits)
  A  on the non-error path the dereferenced address is  memory.data (as loaded after the possible increase)
     + offset, and the increase routine is called exactly when memory.size < offset + 32, with rdi = offset + 32
  V  MLOAD: result = big-endian word at that address;   MSTORE: the 32 bytes there = big-endian value
  L  every element still on the stack holds its value afterwards in every location it claims
  S  structural (protected registers, base register unchanged between touch and access, C++ path check)

usage: python3 -I z3_mem.py [--negctl nobswap|volatile|bound] [--quick] [--seed 49] [--sites results/ledger_sites.json]
negative controls:
  nobswap    movbe treated as a plain move in the machine (byte order lost)
  volatile   release_volatile_general_reg is skipped (a value in rcx/rsi/rdx/rdi is assumed to survive the call)
  bound      the bounds mask of is_bounded_by_bits is built for 31 bits instead of 28
"""
import sys, os, time, json, itertools, random, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import mach
from mach import limbs, cat, bswap, M64, W256
import emport
from emport import Emitter, Elem, Lit, GPQ, default_cpp, OFFSET_BITS
from cpptext import Cpp
from transcribe import Checker

ARGS = sys.argv[1:]


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


NEG = arg("--negctl")
QUICK = "--quick" in ARGS
SEED = int(arg("--seed", "49"))

NONLIT = [("n", g, s, a, lv) for g in (None, 0, 1, 2) for s in (None, "Gpr", "Avx") for a in (False, True) for lv in (False, True)
          if g is not None or s or a]
LIT_OFFSETS = [0, 0x20, 0x40, 0x80, 4, 0x24, 0x1f, (1 << 28) - 1, 1 << 28, (1 << 64) + 5, 1 << 255]
LIT_VALUES = [0, 1, W256, 0xa9059cbb << 224, 0x7fffffff, 0xffffffff, (1 << 64) - 1, (1 << 128) - 1, (1 << 160) - 1, 0x1234 << 200,
              0x0102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f20, 1 << 255]


def mk(em, name, spec, avx_ix):
    e = Elem(BitVec(name, 256))
    e.name = name
    if spec[0] == "n":
        _, g, s, a, lv = spec
    else:
        _, val, lv = spec
        g = s = None
        a = False
        e.lit = Lit(name, value=val)
    e.greg = g
    if s:
        e.soff, e.mf = "S_" + name, s
    if a:
        e.avx = avx_ix
    e.on_stack = lv
    em.place(e)
    return e


def bystanders(em, fill, avx_fill):
    others = []
    for r, kind in sorted(fill.items()):
        if kind == "f" or em.st.g[r] is not None:
            continue
        e = Elem(BitVec("G%d" % r, 256))
        e.name = "G%d" % r
        e.greg, e.on_stack = r, True
        em.place(e)
        others.append(e)
    for i in avx_fill:
        if em.st.a[i] is None:
            e = Elem(BitVec("V%d" % i, 256))
            e.name = "V%d" % i
            e.avx, e.on_stack = i, True
            em.place(e)
            others.append(e)
    return others


def prove(cons, obl, cache):
    claim = And([o for _, o in obl]) if obl else BoolVal(True)
    key = hashlib.sha1(And(cons + [Not(claim)]).sexpr().encode()).hexdigest()
    if key not in cache:
        s = SolverFor("QF_BV")
        s.set("timeout", 120000)
        s.add(cons)
        s.add(Not(claim))
        cache[key] = str(s.check())
    st = cache[key]
    failed = []
    if st == "sat":
        s = SolverFor("QF_BV")
        s.add(cons)
        s.add(Not(claim))
        s.check()
        md = s.model()
        failed = [n for n, o in obl if is_false(md.eval(o, model_completion=True))]
    return st, failed


def live_obligations(em, elems, structural):
    obl = []
    seen = set()
    for e in elems:
        if e is None or id(e) in seen or not e.on_stack or e.dead:
            continue
        seen.add(id(e))
        ls = em.holds(e)
        if not ls:
            structural.append("live element %s has no location" % e.name)
        if e.greg is not None and em.st.g[e.greg] is not e:
            structural.append("general register table mismatch for %s" % e.name)
        if e.avx is not None and em.st.a[e.avx] is not e:
            structural.append("AVX register table mismatch for %s" % e.name)
        for where, term in ls:
            obl.append(("L:%s:%s" % (e.name, where), term == e.value))
    return obl


def run_mem(kind, off_spec, val_spec, same, cached, fill, avx_fill, cpp, chk, cache, neg):
    Elem.n = 0
    mach._fresh[0] = 0
    em = Emitter(cpp, n_avx=16, neg=neg if neg in ("nobswap",) else None)
    em.neg2 = neg
    if neg == "volatile":
        em.release_volatile_general_reg = lambda live=(): em.cur.ch.append(emport.Node("release_volatile_general_reg", 1186))
    off = mk(em, "OFF", off_spec, 9 if (fill.get("hi_avx")) else 1)
    val = None
    if kind == "MSTORE":
        val = off if same else mk(em, "VAL", val_spec, 11 if fill.get("hi_avx") else 3)
    if cached:
        off.tms = 32
    others = bystanders(em, {k: v for k, v in fill.items() if isinstance(k, int)}, avx_fill)
    m = em.m
    size0 = m.cell("CTX_memory_size", 0)
    data0 = m.cell("CTX_memory_data", 0)
    offv = off.value
    try:
        if neg == "bound":
            orig = em.is_bounded_by_bits
            em.is_bounded_by_bits = lambda bits, e, skip, live=(): orig(31, e, skip, live)
        if kind == "MLOAD":
            r = em.mload(off)
        else:
            r = None
            em.mstore(off, val)
    except AssertionError as ex:
        return dict(status="port-assert", detail=str(ex))
    structural = list(m.violations) + list(em.errors) + chk.check(em.root)
    bounded = ULT(offv, BitVecVal(1 << OFFSET_BITS, 256))
    err = Or([c for mn, lbl, c in m.branches if lbl == "Error"]) if any(lbl == "Error" for _, lbl, _ in m.branches) else BoolVal(False)
    t = em.touch
    obl = []
    cons = list(em.cons)
    if t["kind"] == "always-error":
        obl.append(("E", And(Not(bounded), err)))
        st, failed = prove(cons, obl, cache)
        return dict(status=st if not structural else "structural", failed=failed, detail=structural[:3], path="always-error")
    if t["kind"] == "cached":
        # the element was bounds-checked and the memory grown by an earlier touch in the same block
        cons.append(bounded)
        addr = data0 + Extract(63, 0, offv)
    else:
        obl.append(("E", err == Not(bounded)))
        called = em.called_increase
        need = ULT(Extract(31, 0, size0), Extract(31, 0, offv) + 32)
        obl.append(("A:called", Implies(bounded, called == need)))
        callsnap = m.calls[0]
        obl.append(("A:rdi", Implies(And(bounded, called), Extract(31, 0, callsnap["reg"]["rdi"]) == Extract(31, 0, offv) + 32)))
        addr = If(called, em.data_after, data0) + Extract(63, 0, offv)
    # address actually dereferenced: base register snapshot + displacement of the returned operand
    lit_disp = t.get("lit") or 0
    deref = em.last_mem_base + lit_disp
    obl.append(("A:addr", Implies(bounded, deref == addr)))
    base = lit_disp
    img_now = cat([m.cell("EVM", base + 8 * i) for i in range(4)])
    if kind == "MLOAD":
        locs = em.holds(r)
        if not locs:
            structural.append("result has no location")
        img0 = cat([BitVec("mem_EVM_%d" % (base + 8 * i), 64) for i in range(4)])
        for where, term in locs:
            obl.append(("V:" + where, Implies(bounded, term == bswap(img0))))
        obl += [(n, Implies(bounded, o)) for n, o in live_obligations(em, [off] + others, structural)]
    else:
        obl.append(("V:store", Implies(bounded, img_now == bswap(val.value))))
        obl += [(n, Implies(bounded, o)) for n, o in live_obligations(em, [off, val] + others, structural)]
    if structural:
        return dict(status="structural", detail=structural[:3], trace=m.trace[-14:])
    st, failed = prove(cons, obl, cache)
    out = dict(status=st, failed=failed, path=t["kind"])
    if st == "sat":
        out["trace"] = m.trace[-18:]
    return out


def mem_cases(kind, rnd, site_values, site_offsets):
    fills = [dict(zip((0, 1, 2), c)) for c in ("fff", "bbb", "fbf", "bfb", "ffb")]
    avxs = [(), (2, 7, 12), tuple(range(16))]
    offs = [("n",) + n[1:] for n in NONLIT] + [("l", v, lv) for v in sorted(set(LIT_OFFSETS) | set(site_offsets)) for lv in (False, True)]
    if kind == "MLOAD":
        for o in offs:
            for cached in ((False, True) if o[0] == "n" else (False,)):
                for fill in fills:
                    for av in avxs:
                        for hi in (False, True):
                            f = dict(fill)
                            f["hi_avx"] = hi
                            yield (kind, o, None, False, cached, f, av)
        return
    vals = [("n",) + n[1:] for n in NONLIT] + [("l", v, lv) for v in sorted(set(LIT_VALUES) | set(site_values)) for lv in (False, True)]
    allc = []
    for o in offs:
        for v in vals:
            if o[0] == "n" and v[0] == "n" and o[1] is not None and o[1] == v[1]:
                continue
            allc.append((o, v))
    rnd.shuffle(allc)
    full = allc if not QUICK else allc[:400]
    for k, (o, v) in enumerate(full):
        cached = o[0] == "n" and k % 3 == 0
        f = dict(fills[k % len(fills)])
        f["hi_avx"] = bool(k & 1)
        yield (kind, o, v, False, cached, f, avxs[(k // 2) % 3])
        if k % 4 == 0:
            f2 = dict(fills[(k + 2) % len(fills)])
            f2["hi_avx"] = not f["hi_avx"]
            yield (kind, o, v, False, False, f2, avxs[(k // 2 + 1) % 3])
    for o in offs:                       # mstore(x, x)
        if o[0] == "n":
            for cached in (False, True):
                for fill in fills[:3]:
                    for av in avxs:
                        f = dict(fill)
                        f["hi_avx"] = False
                        yield (kind, o, o, True, cached, f, av)


def run_ctx(kind, fill, avx_fill, cpp, chk, cache, neg):
    Elem.n = 0
    mach._fresh[0] = 0
    em = Emitter(cpp, n_avx=16, neg=neg if neg == "nobswap" else None)
    m = em.m
    others = bystanders(em, {k: v for k, v in fill.items() if isinstance(k, int)}, avx_fill)
    cons = []
    if kind in ("CALLER", "ADDRESS"):
        region = "CTX_env_sender" if kind == "CALLER" else "CTX_env_recipient"
        addr = BitVec("addr", 160)
        # evmc_address: 20 bytes, most significant first; cells are little-endian reads at byte offsets 0 (4 bytes), 4, 12
        m.mem[(region, 0)] = ZeroExt(32, bswap(Extract(159, 128, addr)))
        m.mem[(region, 4)] = bswap(Extract(127, 64, addr))
        m.mem[(region, 12)] = bswap(Extract(63, 0, addr))
        r = em.caller() if kind == "CALLER" else em.address()
        spec = ZeroExt(96, addr)
    elif kind == "CALLVALUE":
        v = BitVec("value", 256)
        img = bswap(v)                  # bytes32 in memory, most significant byte first
        for i, l in enumerate(limbs(img)):
            m.mem[("CTX_env_value", 8 * i)] = l
        r = em.callvalue()
        spec = v
    elif kind == "RETURNDATASIZE":
        rds = BitVec("return_data_size", 64)
        m.mem[("CTX_env_return_data_size", 0)] = rds
        cons.append(ULT(rds, 1 << 32))  # context.cpp copy_result_data: an output is at most 2^28 - 1 bytes
        r = em.returndatasize()
        spec = ZeroExt(192, rds)
    else:
        g = BitVec("gas_remaining", 64)
        m.mem[("CTX_gas_remaining", 0)] = g
        rbg = fill.get("rbg", 0)
        r = em.gas(rbg)
        spec = ZeroExt(192, g + rbg)
    structural = list(m.violations) + list(em.errors) + chk.check(em.root)
    obl = [("V:" + where, term == spec) for where, term in em.holds(r)]
    if not obl:
        structural.append("result has no location")
    obl += live_obligations(em, others, structural)
    if structural:
        return dict(status="structural", detail=structural[:3])
    st, failed = prove(cons + em.cons, obl, cache)
    return dict(status=st, failed=failed, trace=m.trace[-10:] if st == "sat" else None)


def main():
    cpp = Cpp(arg("--cpp", default_cpp()))
    chk = Checker(cpp)
    cache = {}
    site_values, site_offsets = [], []
    sp = arg("--sites", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "ledger_sites.json"))
    if os.path.exists(sp):
        sj = json.load(open(sp))
        site_values = [int(x, 16) for x in sj.get("mstore_literal_values", [])]
        site_offsets = [int(x, 16) for x in sj.get("memory_literal_offsets", [])]
    t0 = time.time()
    summary = {}
    for kind in ("MLOAD", "MSTORE"):
        rnd = random.Random(SEED * 31 + len(kind))
        tot = dict(layouts=0, unsat=0, sat=0, unknown=0, structural=0, port_assert=0, paths={}, bad=[])
        cs = list(mem_cases(kind, rnd, site_values, site_offsets))
        if QUICK:
            rnd.shuffle(cs)
            cs = cs[:500]
        for c in cs:
            r = run_mem(c[0], c[1], c[2], c[3], c[4], c[5], c[6], cpp, chk, cache, NEG)
            tot["layouts"] += 1
            key = {"unsat": "unsat", "sat": "sat", "structural": "structural", "port-assert": "port_assert"}.get(r["status"], "unknown")
            tot[key] += 1
            tot["paths"][r.get("path", "?")] = tot["paths"].get(r.get("path", "?"), 0) + 1
            if key != "unsat" and len(tot["bad"]) < 4:
                tot["bad"].append(dict(case=repr(c), **r))
        tot["seconds"] = round(time.time() - t0, 1)
        summary[kind] = tot
        print(kind, {k: v for k, v in tot.items() if k != "bad"}, flush=True)
        for b in tot["bad"][:2]:
            print("    ", json.dumps(b, default=str)[:900])
    for kind in ("CALLER", "ADDRESS", "CALLVALUE", "RETURNDATASIZE", "GAS"):
        tot = dict(layouts=0, unsat=0, sat=0, unknown=0, structural=0, bad=[])
        for combo in itertools.product("fb", repeat=3):
            for av in ((), (2, 7, 12), tuple(range(16))):
                for rbg in ((0, 37, 2147483647) if kind == "GAS" else (0,)):
                    fill = dict(zip((0, 1, 2), combo))
                    fill["rbg"] = rbg
                    r = run_ctx(kind, fill, av, cpp, chk, cache, NEG)
                    tot["layouts"] += 1
                    key = {"unsat": "unsat", "sat": "sat", "structural": "structural"}.get(r["status"], "unknown")
                    tot[key] += 1
                    if key != "unsat" and len(tot["bad"]) < 3:
                        tot["bad"].append(dict(case=repr((combo, av, rbg)), **r))
        summary[kind] = tot
        print(kind, {k: v for k, v in tot.items() if k != "bad"}, flush=True)
        for b in tot["bad"][:1]:
            print("    ", json.dumps(b, default=str)[:700])
    out = dict(negctl=NEG, quick=QUICK, seed=SEED, ops=summary, solver_calls=len(cache), transcription=chk.summary(),
               transcription_mismatches=chk.mismatches[:5], instruction_sites_hit=sorted(chk.hit),
               ported_methods_reached=sorted(chk.fn_hit.items()))
    name = arg("--out", "z3_mem%s%s.json" % ("_negctl_" + NEG if NEG else "", "_quick" if QUICK else ""))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", name), "w"), indent=1, default=str)
    print("total", sum(v["layouts"] for v in summary.values()), "layouts,", sum(v["sat"] for v in summary.values()), "SAT,",
          sum(v.get("structural", 0) + v.get("port_assert", 0) + v["unknown"] for v in summary.values()), "structural/unknown,",
          chk.summary(), "%.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
