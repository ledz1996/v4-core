"""Independent re-derivation of the layouts of Emitter::mul_mod2 -> mul_with_bit_size(96 | 128, left, reg | mem)
(emitter.cpp:8171 -> :6900; the two MULMOD-by-2^96 / 2^128 sites of this checkout's PoolManager) and of the
liveness test is_live(rdx_general_reg, live) (emitter.cpp:7060 -> :1258).

Layout space (three general 256-bit registers; emitter.cpp:8210-8223 and :6919-6979):
  * right operand b: a general register (branch `b_elem->general_reg()`), else its stack offset (memory);
  * left operand a: forced into a general register (required_reg_count = 3 > dst_word_count = 2, :6948);
    left == right register only when a and b are the same element;
  * dst: a register that is neither left nor right (both are reserved while it is allocated, :6947 and :8212);
  * the remaining register, if any, is either free (then it is allocated as the rdx spill register, :6973) or held by
    an element on the stack (nothing else can hold it: a, b are the only popped operands and m was reset);
  * is_live(rdx_general_reg, {b_elem}) (:1258) is true iff the volatile register {rcx, rsi, rdx, rdi} is held by an
    element on the stack or by b_elem.

For each layout the instruction sequence of the port (arith_native_emitter_port.py, reread against the source) is run on
a symbolic x86 state and z3 proves: result == (a * b) mod 2^exp, every register of a live holder is unchanged
(left, right, the stack-held register), rbx is restored, pushes are balanced.

A layout is run twice: with the truth value of is_live that the source gives ("actual"), and with is_live forced
false where the source gives true ("counterfactual": these are the layouts the earlier unit excluded).  The
counterfactual runs are the negative control: they must be SAT (rdx, limb 2 of the live holder, is clobbered by mulx).

usage: python3 -I z3_mulmod2.py
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # -I drops the script directory
import arith_native_emitter_port as P
from z3 import *

GPQ = P.GPQ


def run(exp, left, right, dst, spill, vlive, held):
    """returns 'unsat' | 'sat' | 'unknown' | 'assert:...'"""
    P.ROW_ABSTRACT = True
    m = P.X86()
    for g in GPQ:
        for r in g:
            m.get(r)
    m.get("rbx")
    init = dict(m.reg)
    lvals = [init[r] for r in GPQ[left[1]]]
    if right[0] == "gpq":
        rvals = [init[r] for r in GPQ[right[1]]]
    else:
        rvals = [m.val(P.Mem("R", 8 * i)) for i in range(4)]
    sc = {"dst": dst, "tmp": None, "spill": spill, "volatile_live": vlive}
    try:
        d = P.mul_with_bit_size(m, exp, left, right, sc)
    except AssertionError as e:
        return "assert:%s" % e
    got = Concat(m.get(d[3]), m.get(d[2]), m.get(d[1]), m.get(d[0]))
    want = P.spec_rows(lvals, rvals, exp, None)
    bad = [got != want, m.get("rbx") != init["rbx"]]
    keep = {left[1]}
    if right[0] == "gpq":
        keep.add(right[1])
    if held is not None:
        keep.add(held)
    for g in keep:
        bad += [m.get(r) != init[r] for r in GPQ[g]]
    if m.stack:
        return "sat"
    s = Solver()
    s.set("timeout", 300000)
    s.add(Or(bad))
    return str(s.check())


def main():
    t0 = time.time()
    res = {"row_lemma": {}, "actual": {}, "counterfactual": {}, "layouts": []}
    # row lemma: the code of mul_with_bit_size_by_rax == schoolbook (left * rax) mod 2^exp for the destination limbs
    # the layouts below can hand it (first two limbs of any register, rdx never among them)
    fails = []
    for exp in (96, 128):
        r = {}
        for lk in ("gpq", "mem"):
            for d in (["r12", "r13", "r14", "r15"], ["r8", "r9", "r10", "r11"], ["rcx", "rsi", "rbx", "rdi"], ["rcx", "rsi", "r14", "rdi"], ["rcx", "rsi", "r10", "rdi"]):
                x = P.check_row(exp, lk, d, None, fails, "row %d %s %s" % (exp, lk, d))
                r[x] = r.get(x, 0) + 1
        res["row_lemma"][str(exp)] = r
        print("row lemma exp=%d %s (%.0fs)" % (exp, r, time.time() - t0), flush=True)
    excluded = []
    for exp in (96, 128):
        act, cf = {}, {}
        for right in [("gpq", 0), ("gpq", 1), ("gpq", 2), ("mem",)]:
            for l in range(3):
                left = ("gpq", l)
                used = {l} | ({right[1]} if right[0] == "gpq" else set())
                for dst in range(3):
                    if dst in used:
                        continue
                    others = [g for g in range(3) if g not in used and g != dst]
                    # the remaining register(s): free -> the first free one becomes the spill register; held -> on the stack
                    states = [()]
                    for _ in others:
                        states = [s + (x,) for s in states for x in ("free", "held")]
                    for st in states:
                        free = [g for g, x in zip(others, st) if x == "free"]
                        heldl = [g for g, x in zip(others, st) if x == "held"]
                        for spill in (free if free else [None]):
                            # emitter.cpp:1258
                            live2 = (2 in heldl) or (right == ("gpq", 2))
                            held_reg = 2 if 2 in heldl else (heldl[0] if heldl else None)
                            lay = dict(exp=exp, left=l, right=list(right), dst=dst, spill=spill, others=dict(zip(map(str, others), st)), is_live_rdx=live2)
                            r = run(exp, left, right, dst, spill, live2, held_reg)
                            act[r] = act.get(r, 0) + 1
                            lay["actual"] = r
                            # counterfactual only where the liveness test is consulted and true
                            if live2:
                                r2 = run(exp, left, right, dst, spill, False, held_reg)
                                cf[r2] = cf.get(r2, 0) + 1
                                lay["counterfactual_is_live_false"] = r2
                                if right == ("gpq", 2) and 2 not in heldl and l != 2:
                                    excluded.append(lay)
                            res["layouts"].append(lay)
        res["actual"][str(exp)] = act
        res["counterfactual"][str(exp)] = cf
        print("exp=%d actual %s  counterfactual(is_live forced false) %s (%.0fs)" % (exp, act, cf, time.time() - t0), flush=True)
    res["excluded_layouts_right_in_volatile_reg"] = excluded
    res["row_failures"] = [list(map(str, f)) for f in fails]
    res["seconds"] = round(time.time() - t0, 1)
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(res, open(os.path.join(here, "..", "results", "z3_mulmod2.json"), "w"), indent=1)
    print("layouts where b sits in the volatile register and only the live tuple keeps rdx alive:", len(excluded))
    for e in excluded:
        print("  ", {k: e[k] for k in ("exp", "left", "right", "dst", "spill", "actual", "counterfactual_is_live_false")})


main()
