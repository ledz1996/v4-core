"""Runtime-call marshalling of the Monad x86 emitter (commit 2690448babbf): for KECCAK256, CALL, STATICCALL,
DELEGATECALL, TLOAD, TSTORE, SLOAD, SSTORE, RETURNDATACOPY, MCOPY, CALLDATACOPY, CODECOPY, LOG0..LOG4, SELFBALANCE,
BALANCE, EXTCODESIZE, EXTCODEHASH the argument the C++ runtime function receives in each parameter position is the
EVM operand with that role, in the limb order uint256_t uses, for every operand layout.

Three independent inputs meet here:
  EVM      the pop order of each opcode by role (table OPSPEC below, written from the EVM definition);
  C++ ABI  parameter order / implicit positions of the runtime function and the register table, read mechanically
           from the C++ (rtsig.py);
  emitter  the port of call_runtime_impl :3476, RuntimeImpl::pass :474, call_impl :483, mov_arg :554,
           spill_caller_save_regs :1073 and the moves they use (emport.py).

Obligations at the `call` instruction, per layout:
  P  for every explicit parameter position i (role r): the register or [rsp+k] cell of position i holds a pointer
     to a 32-byte region whose four 64-bit cells are limbs 0..3 of the operand the EVM pops in the place of role r
  C  the context position holds rbx, the remaining-gas position holds the immediate remaining_base_gas
  R  the result position points at the slot of the element pushed as the opcode's result; that slot belongs to no
     element that is still alive
  K  every element alive across the call (other stack entries, DUP'd operands) holds its value in a location the
     callee preserves: a stack slot, r12-r15 (SysV callee-saved) or a literal; nothing alive claims r8-r11,
     rcx/rsi/rdx/rdi or a ymm register; vzeroupper precedes the call
  S  no write to rbx/rbp/rsp, C++ line lookups succeed, call tree is a path through the C++ (transcribe.Checker)

usage: python3 -I z3_rtcall.py [--negctl callswap|limbrev] [--quick] [--seed 49]
negative controls:
  callswap  explicit arguments 0 and 2 exchanged in call_impl (CALL: gas and value)
  limbrev   spill of a caller-saved general register writes the limbs in reverse order (TSTORE key, any operand)
"""
import sys, os, time, json, itertools, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import mach
from mach import limbs, cat
import emport
from emport import Emitter, Elem, Lit, RuntimeCall, GPQ, default_cpp
from cpptext import Cpp
from transcribe import Checker
import rtsig

ARGS = sys.argv[1:]


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


NEG = arg("--negctl")
QUICK = "--quick" in ARGS
SEED = int(arg("--seed", "49"))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "monad@2690448babbf")

from z3_rtcall_spec import OPSPEC

# operand location kinds: (general register | None, slot?, avx index | None, literal?)
KINDS = [("g0",), ("g1",), ("g2",), ("s",), ("a",), ("l",), ("g0", "s"), ("g1", "s"), ("g2", "s"), ("a", "s"), ("g1", "a"), ("g2", "a"),
         ("g0", "a"), ("l", "g1"), ("l", "a"), ("l", "s"), ("l", "g2", "a")]


def layouts(n, rnd):
    """yield (kinds per operand, dup flags, alias pairs, bystanders)"""
    if n == 0:
        for by in itertools.product("fb", repeat=3):
            for avx_by in (False, True):
                yield ([], [], None, by, avx_by)
        return
    full = n <= 2
    if full:
        for ks in itertools.product(range(len(KINDS)), repeat=n):
            for dups in itertools.product((False, True), repeat=n):
                yield (list(ks), list(dups), None, tuple(rnd.choice("fb") for _ in range(3)), rnd.random() < 0.5)
    # one operand through every kind, the rest in slots (the common case after a spill)
    for i in range(n):
        for k in range(len(KINDS)):
            for dup in (False, True):
                ks = [3] * n
                ks[i] = k
                dups = [False] * n
                dups[i] = dup
                yield (ks, dups, None, ("b", "b", "b"), True)
    # random layouts, aliasing included
    for _ in range((300 if QUICK else 4000) if not full else (100 if QUICK else 1000)):
        ks = [rnd.randrange(len(KINDS)) for _ in range(n)]
        dups = [rnd.random() < 0.4 for _ in range(n)]
        alias = None
        if n >= 2 and rnd.random() < 0.25:
            i, j = rnd.sample(range(n), 2)
            alias = (i, j)
        yield (ks, dups, alias, tuple(rnd.choice("fb") for _ in range(3)), rnd.random() < 0.5)


def run(op, sig, argtable, lay, cpp, chk, neg, result_alias_ix=None, remaining_base_gas=1234):
    ks, dups, alias, by, avx_by = lay
    Elem.n = 0
    mach._fresh[0] = 0
    em = Emitter(cpp, n_avx=16, neg=neg)
    rbx0 = em.m.get("rbx")
    n = len(ks)
    elems = []
    used_g, used_a = set(), set()
    avx_next = [3, 9, 0, 14, 5, 7, 11]
    for i in range(n):
        if alias and i == alias[1]:
            elems.append(elems[alias[0]] if alias[0] < i else None)
            continue
        e = Elem(BitVec("arg%d" % i, 256))
        e.name = "arg%d" % i
        kind = KINDS[ks[i]]
        for k in kind:
            if k[0] == "g":
                g = int(k[1])
                if g in used_g:
                    continue            # register already taken by an earlier operand: fall back below
                e.greg = g
                used_g.add(g)
            elif k == "s":
                e.soff, e.mf = "S_arg%d" % i, "Unknown"
            elif k == "a":
                e.avx = avx_next[len(used_a) % len(avx_next)]
                while e.avx in used_a:
                    e.avx = (e.avx + 1) % 16
                used_a.add(e.avx)
            elif k == "l":
                e.lit = Lit("arg%d" % i, "XXXX" if i % 2 else "BZXF")
        if e.greg is None and not e.soff and e.avx is None and e.lit is None:
            e.soff, e.mf = "S_arg%d" % i, "Unknown"
        e.dup = dups[i]
        e.on_stack = True               # still on the stack until popped
        em.place(e)
        elems.append(e)
    if alias:
        i, j = alias
        if elems[j] is None:
            elems[j] = elems[i]
        elems[i].dup = elems[j].dup = True if dups[i] or dups[j] else False
        elems[i].shared = True
    others = []
    for r in range(3):
        if by[r] == "b" and r not in used_g:
            e = Elem(BitVec("G%d" % r, 256))
            e.name = "G%d" % r
            e.greg, e.on_stack = r, True
            em.place(e)
            others.append(e)
    if avx_by:
        for i in (1, 6, 15):
            if i not in used_a:
                e = Elem(BitVec("V%d" % i, 256))
                e.name = "V%d" % i
                e.avx, e.on_stack = i, True
                em.place(e)
                others.append(e)
    # an operand used twice stays referenced after its first pop
    order = list(elems)
    pops_left = {}
    for e in order:
        pops_left[id(e)] = pops_left.get(id(e), 0) + 1
    rt = RuntimeCall(em, sig, remaining_base_gas, True, order, argtable)
    orig_pop = rt.pop

    def pop():
        e = rt.stack_args.pop(0)
        pops_left[id(e)] -= 1
        e.on_stack = e.dup or pops_left[id(e)] > 0
        return e
    rt.pop = pop
    rt.spill_avx = METHODS[OPSPEC[op][0]]["spill_avx"]
    if result_alias_ix is not None:
        # the result slot reuses the slot an operand freed (find_available_stack_offset may return it)
        target = elems[result_alias_ix]
        hook = {"e": target}
        orig_insert = em.st.insert_stack_offset

        def ins(e, mf):
            t = hook["e"]
            if t is not None and t.dead and t.soff in em.st.freed_offsets and e.soff is None and mf == "Gpr":
                e.soff, e.mf = t.soff, mf
                hook["e"] = None
                hook["used"] = True
                return
            orig_insert(e, mf)
        em.st.insert_stack_offset = ins
    try:
        em.call_runtime_impl(rt)
    except AssertionError as ex:
        return dict(status="port-assert", detail=str(ex))
    structural = list(em.m.violations) + list(em.errors) + chk.check(em.root)
    snap = em.m.calls[-1]
    obl = []

    def at(i):
        kind, where = argtable[i]
        if kind == "reg":
            return snap["reg"].get(where)
        return snap["mem"].get(("RSP", where))

    def pointee(i):
        v = at(i)
        if v is None:
            return None
        return em.m.ptr.get(v.get_id())

    for k, (i, role) in enumerate(sig["explicit"]):
        want = OPSPEC[op][1][k]
        if role != want:
            structural.append("parameter %d of runtime::%s is %r, the EVM pops %r in that place" % (i, sig["name"], role, want))
        p = pointee(i)
        if p is None or p[1] != 0:
            structural.append("position %d (%s) does not hold a pointer to a 32-byte region" % (i, role))
            continue
        cells = cat([snap["mem"].get((p[0], 8 * j), BitVec("uninit_%s_%d" % (p[0], j), 64)) for j in range(4)])
        obl.append(("P:%s" % role, cells == elems[k].value))
    if sig["context_arg"] is not None:
        v = at(sig["context_arg"])
        if v is None or not v.eq(rbx0):
            structural.append("context position does not hold rbx")
    if sig["remaining_gas_arg"] is not None:
        v = at(sig["remaining_gas_arg"])
        if v is None:
            structural.append("remaining-gas position not written")
        else:
            obl.append(("C:gas", v == BitVecVal(remaining_base_gas, 64)))
    pushes = OPSPEC[op][2]
    if (sig["result_arg"] is not None) != pushes:
        structural.append("result position %r but the opcode %s a value" % (sig["result_arg"], "pushes" if pushes else "does not push"))
    alive = [e for e in {id(x): x for x in elems + others}.values() if e.on_stack and not e.dead]
    aliased = False
    if sig["result_arg"] is not None:
        p = pointee(sig["result_arg"])
        r = rt.result
        if p is None or p[1] != 0 or p[0] != r.soff:
            structural.append("result position does not point at the pushed element's slot")
        if any(e.soff == r.soff for e in alive):
            structural.append("result slot is owned by a live element")
        if r.greg is not None or r.avx is not None or r.lit is not None:
            structural.append("result element claims more than its slot")
        aliased = any((pointee(i) or (None,))[0] == r.soff for i, _ in sig["explicit"])
    for e in alive:
        if e.greg in (1, 2):
            structural.append("live element %s still claims caller-saved general register %d" % (e.name, e.greg))
        if e.avx is not None and rt.spill_avx:
            structural.append("live element %s still claims ymm%d" % (e.name, e.avx))
        ls = em.holds(e)
        if not ls:
            structural.append("live element %s has no location" % e.name)
        for where, term in ls:
            obl.append(("K:%s:%s" % (e.name, where), term == e.value))
    if rt.spill_avx and [t for t in em.m.trace if t[0] in ("vzeroupper", "call")][-2:][0][0] != "vzeroupper":
        structural.append("no vzeroupper before the call")
    if structural:
        return dict(status="structural", detail=structural[:4], trace=em.m.trace[-14:])
    s = SolverFor("QF_BV")
    s.add(em.cons)
    claim = And([o for _, o in obl]) if obl else BoolVal(True)
    s.add(Not(claim))
    st = str(s.check())
    out = dict(status=st, aliased=aliased)
    if st == "sat":
        md = s.model()
        out["failed"] = [nm for nm, o in obl if is_false(md.eval(o, model_completion=True))]
        out["trace"] = em.m.trace[-16:]
    return out


def main():
    global METHODS
    cpp = Cpp(arg("--cpp", default_cpp()))
    chk = Checker(cpp)
    METHODS = rtsig.methods(os.path.join(ROOT, "category/vm/compiler/ir/x86/emitter.hpp"))
    argtable, consts = rtsig.argtable(os.path.join(ROOT, "category/vm/compiler/ir/x86/emitter.cpp"))
    t0 = time.time()
    summary = {}
    only = arg("--ops")
    for op, (method, roles, pushes) in OPSPEC.items():
        if only and op not in only.split(","):
            continue
        sig = rtsig.signature(os.path.join(ROOT, "category/vm/runtime"), METHODS[method]["runtime"])
        rnd = random.Random(SEED * 7919 + sum(map(ord, op)))
        tot = dict(layouts=0, unsat=0, sat=0, unknown=0, structural=0, port_assert=0, result_slot_reuses_operand_slot=0, bad=[],
                   runtime=sig["name"], declared_at="%s:%d" % (sig["file"], sig["line"]),
                   positions=dict(context=sig["context_arg"], result=sig["result_arg"], remaining_gas=sig["remaining_gas_arg"],
                                  explicit=[(i, r, "%s %s" % argtable[i]) for i, r in sig["explicit"]]))
        for lay in layouts(len(roles), rnd):
            variants = [None]
            if pushes and roles:
                # also let the result slot reuse the slot of each operand that dies in the call
                variants += [i for i in range(len(roles)) if not lay[1][i]][:2]
            for ra in variants:
                r = run(op, sig, argtable, lay, cpp, chk, NEG, ra)
                tot["layouts"] += 1
                st = r["status"]
                key = {"unsat": "unsat", "sat": "sat", "structural": "structural", "port-assert": "port_assert"}.get(st, "unknown")
                tot[key] += 1
                if r.get("aliased"):
                    tot["result_slot_reuses_operand_slot"] += 1
                if key != "unsat" and len(tot["bad"]) < 3:
                    tot["bad"].append(dict(layout=repr(lay), result_alias=ra, **{k: v for k, v in r.items()}))
        tot["seconds"] = round(time.time() - t0, 1)
        summary[op] = tot
        print(op, {k: v for k, v in tot.items() if k not in ("bad", "positions")}, flush=True)
        for b in tot["bad"][:1]:
            print("    ", json.dumps(b, default=str)[:700])
    out = dict(negctl=NEG, quick=QUICK, seed=SEED, argument_registers={str(k): v for k, v in argtable.items()}, sp_offsets=consts,
               ops=summary, transcription=chk.summary(), transcription_mismatches=chk.mismatches[:5],
               instruction_sites_hit=sorted(chk.hit), ported_methods_reached=sorted(chk.fn_hit.items()))
    name = arg("--out", "z3_rtcall%s%s.json" % ("_negctl_" + NEG if NEG else "", "_quick" if QUICK else ""))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", name), "w"), indent=1, default=str)
    print("total", sum(v["layouts"] for v in summary.values()), "layouts,", sum(v["sat"] for v in summary.values()), "SAT,",
          sum(v["structural"] + v["port_assert"] + v["unknown"] for v in summary.values()), "structural/unknown,",
          chk.summary(), "%.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
