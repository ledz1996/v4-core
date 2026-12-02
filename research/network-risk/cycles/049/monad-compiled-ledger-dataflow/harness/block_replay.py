"""Replay of this checkout's PoolManager basic blocks through the emitter port, with the allocator state the port
itself builds up from instruction to instruction (the single-opcode proofs enumerate layouts; this run takes the
layouts that actually arise inside a block).

For every basic block (cut as BasicBlocksIR does) the instructions are fed to emport.Emitter in order, starting
from the state of Stack::begin_new_block (every block input in its stack slot).  Supported: PUSHn, DUPn, SWAPn, POP,
ADD, SUB, AND, OR, XOR, NOT, MLOAD, MSTORE, CALLER, ADDRESS, CALLVALUE, RETURNDATASIZE, GAS and the runtime calls of
rtsig/OPSPEC (KECCAK256, CALL, STATICCALL, TLOAD, TSTORE, SLOAD, SSTORE, RETURNDATACOPY, MCOPY, LOGn, ...).  The
replay of a block stops at the first other opcode (comparisons, shifts, MUL/DIV, CALLDATALOAD, ... are other units'
subjects); what was replayed up to there is still checked.

Checked with z3 (block inputs, memory words, call results symbolic):
  * at every runtime call: each explicit parameter position points at four cells equal to the EVM operand
    (as z3_rtcall), nothing alive claims a caller-saved register;  after the call all caller-saved registers and
    ymm registers are overwritten with fresh values;
  * at every MSTORE: the 32 bytes written are the big-endian value;  MLOAD yields the big-endian word of the bytes
    (memory is tracked per offset element / literal offset; aliasing between different dynamic offsets is not
    modelled here, the address arithmetic is proved in z3_mem.py);
  * at the end of the replayed prefix: every element on the virtual stack holds its EVM value in every location it
    claims.
The recorded call trees are checked against the C++ (transcribe.Checker).

usage: python3 -I block_replay.py <artifact PoolManager.json> [--negctl adc2add|dropborrow|limbrev|nobswap|callswap|skipzero]
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import mach
from mach import limbs, cat, bswap, fresh, Mem
import emport
from emport import Emitter, Elem, Lit, RuntimeCall, GPQ, default_cpp
from cpptext import Cpp
from transcribe import Checker
from sites48 import OPS, blocks_of
import rtsig
from z3_rtcall_spec import OPSPEC

ARGS = sys.argv[1:]
NEG = ARGS[ARGS.index("--negctl") + 1] if "--negctl" in ARGS else None
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "monad@2690448babbf")
W = (1 << 256) - 1
SPEC = {"ADD": lambda a, b: a + b, "SUB": lambda a, b: a - b, "AND": lambda a, b: a & b, "OR": lambda a, b: a | b, "XOR": lambda a, b: a ^ b}
METHOD = {"ADD": "add", "SUB": "sub", "AND": "and_", "OR": "or_", "XOR": "xor_"}
CALLER_SAVED = ["rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"]


class Replay:
    def __init__(self, cpp, chk, methods, argtable, sigs):
        self.cpp, self.chk, self.methods, self.argtable, self.sigs = cpp, chk, methods, argtable, sigs

    def run(self, block, code_len):
        Elem.n = 0
        mach._fresh[0] = 0
        em = Emitter(self.cpp, n_avx=16, neg=NEG)
        m = em.m
        rbx0 = m.get("rbx")
        vs = []                     # virtual stack, bottom .. top
        nin = [0]
        obl, structural = [], []
        done = []
        memreg = {}

        def new_input():
            nin[0] += 1
            e = Elem(BitVec("IN%d" % nin[0], 256))
            e.name = "IN%d" % nin[0]
            e.soff, e.mf = "S_IN%d" % nin[0], "Unknown"
            e.on_stack = True
            em.place(e)
            return e

        def need(k):
            while len(vs) < k:
                vs.insert(0, new_input())

        def pop():
            need(1)
            e = vs.pop()
            e.on_stack = any(x is e for x in vs)
            return e

        def push(e):
            vs.append(e)
            e.on_stack = True

        def release(*es, keep=()):
            for e in es:
                e.on_stack = any(x is e for x in vs)
                if not e.on_stack and not any(e is k for k in keep):
                    em.st.drop(e)

        steps = dict(n=0, sat=[], unknown=[])

        def abstract(r, spec, label):
            """prove that every location of the result holds `spec` (the EVM value in terms of the operands' abstract
            values), then name the value with a fresh variable and store that variable in the same locations, so the
            next instruction's proof does not carry this instruction's arithmetic"""
            locs = em.holds(r)
            if not locs:
                structural.append("%s: result has no location" % label)
                return
            if r.lit is not None:
                return
            claim = And([t == spec for _, t in locs])
            steps["n"] += 1
            if not is_true(simplify(claim)):
                s_ = SolverFor("QF_BV")
                s_.set("timeout", 120000)
                s_.add(em.cons)
                s_.add(Not(claim))
                st_ = str(s_.check())
                if st_ == "sat":
                    steps["sat"].append(label)
                elif st_ != "unsat":
                    steps["unknown"].append(label)
            v = BitVec(label, 256)
            r.value = v
            r.name = label
            if r.greg is not None:
                for reg_, l in zip(GPQ[r.greg], limbs(v)):
                    m.reg[reg_] = l
            if r.soff:
                for i, l in enumerate(limbs(v)):
                    m.mem[(r.soff, 8 * i)] = l
            if r.avx is not None:
                m.ymm[r.avx] = v

        def lit_elem(v):
            e = Elem(BitVecVal(v, 256))
            e.name = "L%x" % (v & 0xffff)
            e.lit = Lit("L", value=v)
            return e

        def region_of(off):
            key = ("lit", simplify(off.value).as_long()) if off.lit is not None else ("dyn", off.id)
            if key not in memreg:
                memreg[key] = "EVM_%s_%s" % key
            return memreg[key]

        gas_after = sum(OPS[op][3] for _, op, _ in block["instrs"]) + {"JumpI": 10, "Jump": 8, "SelfDestruct": 5000}.get(block["term"], 0)
        stopped = None
        for pc, op, imm in block["instrs"]:
            name = OPS[op][0]
            gas_after -= OPS[op][3]
            n0 = len(obl)
            try:
                if name.startswith("PUSH"):
                    push(lit_elem(imm))
                elif name.startswith("DUP"):
                    i = op - 0x7f
                    need(i)
                    push(vs[-i])
                elif name.startswith("SWAP"):
                    i = op - 0x8f
                    need(i + 1)
                    vs[-1], vs[-1 - i] = vs[-1 - i], vs[-1]
                elif name == "POP":
                    e = pop()
                    release(e)
                elif name in SPEC:
                    a, b = pop(), pop()
                    em.stack_out = []
                    r = getattr(em, METHOD[name])(a, b)
                    if r is not a and r is not b:
                        abstract(r, SPEC[name](a.value, b.value), "%s@%d" % (name, pc))
                    vs.append(r)
                    r.on_stack = True
                    release(a, b, keep=(r,))
                elif name == "NOT":
                    a = pop()
                    r = em.not_(a)
                    abstract(r, ~a.value, "NOT@%d" % pc)
                    vs.append(r)
                    release(a, keep=(r,))
                elif name in ("CALLER", "ADDRESS", "CALLVALUE", "RETURNDATASIZE", "GAS"):
                    if name == "GAS":
                        r = em.gas(gas_after)
                    else:
                        r = getattr(em, name.lower())()
                    # the value read from the context: whatever the emitted code produced (proved in z3_mem.py)
                    r.value = simplify(em.holds(r)[0][1])
                    r.name = "%s@%d" % (name, pc)
                    vs.append(r)
                elif name == "MLOAD":
                    off = pop()
                    reg = region_of(off)
                    r = self._mload(em, off, reg)
                    if r is None:
                        stopped = (pc, name + " literal offset >= 2^28")
                        break
                    disp = em.touch.get("lit") or 0
                    img = cat([m.cell(reg, disp + 8 * i) for i in range(4)])
                    abstract(r, bswap(img), "MLOAD@%d" % pc)
                    vs.append(r)
                    r.on_stack = True
                elif name == "MSTORE":
                    off, val = pop(), pop()
                    reg = region_of(off)
                    val.on_stack = True
                    ok = self._mstore(em, off, val, reg, vs)
                    if not ok:
                        stopped = (pc, name + " literal offset >= 2^28")
                        break
                    disp = em.touch.get("lit") or 0
                    img = cat([m.cell(reg, disp + 8 * i) for i in range(4)])
                    obl.append(("MSTORE@%d bytes" % pc, img == bswap(val.value)))
                    release(val, off)
                elif name in OPSPEC and OPSPEC[name][0] in self.sigs:
                    method, roles, pushes = OPSPEC[name]
                    sig = self.sigs[method]
                    need(len(roles))
                    args = [vs[-1 - i] for i in range(len(roles))]
                    rt = RuntimeCall(em, sig, gas_after, self.methods[method]["spill_avx"], [], self.argtable)

                    def rpop():
                        return pop()
                    rt.pop = rpop
                    em.stack_out = []
                    em.call_runtime_impl(rt)
                    snap = m.calls[-1]

                    def at(i):
                        kind, where = self.argtable[i]
                        return snap["reg"].get(where) if kind == "reg" else snap["mem"].get(("RSP", where))
                    for k, (i, role) in enumerate(sig["explicit"]):
                        v = at(i)
                        p = m.ptr.get(v.get_id()) if v is not None else None
                        if p is None or p[1] != 0:
                            structural.append("%s@%d: position %d is not a pointer to a word" % (name, pc, i))
                            continue
                        cells = cat([snap["mem"].get((p[0], 8 * j), BitVec("uninit_%s_%d" % (p[0], j), 64)) for j in range(4)])
                        obl.append(("%s@%d %s" % (name, pc, role), cells == args[k].value))
                    if sig["context_arg"] is not None and not at(sig["context_arg"]).eq(rbx0):
                        structural.append("%s@%d: context position" % (name, pc))
                    if sig["remaining_gas_arg"] is not None:
                        obl.append(("%s@%d remaining gas" % (name, pc), at(sig["remaining_gas_arg"]) == BitVecVal(gas_after, 64)))
                    for e in vs:
                        if e.greg in (1, 2) or e.avx is not None:
                            structural.append("%s@%d: live element in a caller-saved register across the call" % (name, pc))
                    # callee: scrambles caller-saved registers, writes the result
                    for r_ in CALLER_SAVED:
                        m.reg[r_] = fresh("clobber_" + r_, 64)
                    for i in range(16):
                        m.ymm[i] = fresh("clobber_ymm%d" % i, 256)
                    m.cf = m.zf = m.sf = m.of = None
                    if rt.result is not None:
                        r = rt.result
                        r.value = BitVec("%s@%d" % (name, pc), 256)
                        r.name = "%s@%d" % (name, pc)
                        for i, l in enumerate(limbs(r.value)):
                            m.mem[(r.soff, 8 * i)] = l
                        vs.append(r)
                        r.on_stack = True
                    if name in ("CALL", "STATICCALL", "DELEGATECALL", "MCOPY", "RETURNDATACOPY", "CALLDATACOPY", "CODECOPY"):
                        memreg.clear()          # memory may have changed: later loads get fresh regions
                    for e in args:
                        release(e)
                else:
                    stopped = (pc, name)
                    break
            except AssertionError as ex:
                structural.append("%s@%d: port assertion %s" % (name, pc, ex))
                stopped = (pc, name)
                break
            done.append((pc, name))
        structural += list(m.violations) + list(em.errors) + self.chk.check(em.root)
        seen = set()
        for e in vs:
            if id(e) in seen:
                continue
            seen.add(id(e))
            ls = em.holds(e)
            if not ls:
                structural.append("stack element %s has no location" % e.name)
            for where, term in ls:
                obl.append(("stack %s in %s" % (e.name, where), term == e.value))
        st = "unsat"
        failed = []
        if obl:
            s = SolverFor("QF_BV")
            s.set("timeout", 120000)
            s.add(em.cons)
            s.add(Not(And([o for _, o in obl])))
            st = str(s.check())
            if st == "sat":
                md = s.model()
                failed = [n for n, o in obl if is_false(md.eval(o, model_completion=True))]
        if steps["sat"]:
            st, failed = "sat", failed + steps["sat"]
        elif steps["unknown"] and st == "unsat":
            st = "unknown"
        return dict(offset=block["offset"], replayed=done, stopped_at=stopped, obligations=len(obl) + steps["n"], status=st, failed=failed[:5],
                    structural=structural[:5], trace_len=len(m.trace))

    def _mload(self, em, off, reg):
        with em.F("mload", 3345):
            mem = self._touch(em, off, reg)
            em.st.drop(off) if not off.on_stack else None
            if mem is None:
                return None
            d = em.read_mem_be(mem)
            em.push(d)
            return d

    def _mstore(self, em, off, val, reg, vs):
        with em.F("mstore", 3362):
            mem = self._touch(em, off, reg)
            if off is not val and not off.on_stack:
                em.st.drop(off)
            val.on_stack = any(x is val for x in vs)
            if mem is None:
                return False
            em.mov_stack_elem_to_mem_be(val, mem)
            return True

    def _touch(self, em, off, reg):
        mem = em.touch_memory(off, 32)
        if mem is None:
            return None
        return Mem(reg, mem.off, 8, "rax", mem.baseterm)


def main():
    art = json.load(open(ARGS[0]))
    code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
    blocks = blocks_of(code)
    cpp = Cpp(default_cpp())
    chk = Checker(cpp)
    methods = rtsig.methods(os.path.join(ROOT, "category/vm/compiler/ir/x86/emitter.hpp"))
    argtable, _ = rtsig.argtable(os.path.join(ROOT, "category/vm/compiler/ir/x86/emitter.cpp"))
    sigs = {}
    for op, (method, roles, pushes) in OPSPEC.items():
        sigs[method] = rtsig.signature(os.path.join(ROOT, "category/vm/runtime"), methods[method]["runtime"])
        assert [r for _, r in sigs[method]["explicit"]] == roles, (op, sigs[method]["explicit"], roles)
    rp = Replay(cpp, chk, methods, argtable, sigs)
    t0 = time.time()
    res = []
    mine = {"ADD", "SUB", "AND", "OR", "XOR", "NOT", "MLOAD", "MSTORE", "CALLER", "ADDRESS", "CALLVALUE", "RETURNDATASIZE", "GAS"} | set(OPSPEC)
    total_sites = {}
    replayed_sites = {}
    for b in blocks:
        for pc, op, imm in b["instrs"]:
            n = OPS[op][0]
            if n in mine:
                total_sites[n] = total_sites.get(n, 0) + 1
        r = rp.run(b, len(code))
        for pc, n in r["replayed"]:
            if n in mine:
                replayed_sites[n] = replayed_sites.get(n, 0) + 1
        res.append(r)
    bad = [r for r in res if r["status"] != "unsat" or r["structural"]]
    summary = dict(negctl=NEG, blocks=len(blocks), blocks_fully_replayed=sum(1 for r in res if r["stopped_at"] is None),
                   blocks_with_obligations=sum(1 for r in res if r["obligations"]), obligations=sum(r["obligations"] for r in res),
                   unsat=sum(1 for r in res if r["status"] == "unsat" and not r["structural"]),
                   sat=sum(1 for r in res if r["status"] == "sat"), unknown=sum(1 for r in res if r["status"] not in ("sat", "unsat")),
                   structural=sum(1 for r in res if r["structural"]),
                   sites_replayed={k: "%d of %d" % (replayed_sites.get(k, 0), v) for k, v in sorted(total_sites.items())},
                   transcription=chk.summary(), seconds=round(time.time() - t0, 1))
    stops = {}
    for r in res:
        if r["stopped_at"]:
            stops[r["stopped_at"][1]] = stops.get(r["stopped_at"][1], 0) + 1
    summary["replay_stopped_by_opcode"] = dict(sorted(stops.items(), key=lambda kv: -kv[1]))
    out = dict(summary=summary, bad=bad[:10], instruction_sites_hit=sorted(chk.hit), ported_methods_reached=sorted(chk.fn_hit.items()),
               blocks=[dict(offset=r["offset"], replayed=len(r["replayed"]), stopped_at=r["stopped_at"], obligations=r["obligations"], status=r["status"])
                       for r in res])
    name = "block_replay%s.json" % ("_negctl_" + NEG if NEG else "")
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", name), "w"), indent=1, default=str)
    print(json.dumps(summary, indent=1))
    for b in bad[:4]:
        print("BAD", json.dumps(b, default=str)[:900])


if __name__ == "__main__":
    main()
