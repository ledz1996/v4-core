"""Transcription check: the port's emitted instruction trace against the assembler calls in the C++ text.

1. cppx.py extracts, from the emitter.cpp given on the command line, the ordered `as_.<mnemonic>(` calls of every
   function in port.PORTED, the macro call sites in add/sub/and_/or_/xor_ and the macro tables.
2. The port is run on concrete layouts, at least one per branch of every ported function (below).  Every
   executed instruction carries (function, nth definition, ordinal[, table, index]).
3. For each executed instruction: the C++ call at that ordinal must exist and name the same mnemonic; a table
   dispatch (`(as_.*GG[instr_ix++])`) must be the table the port used, and the macro expansion at the op's call
   site must give the port's mnemonic for that index.
4. Coverage: every ordinal of every ported function must be executed by some layout, except EXCLUDED.

usage: python3 -I transcribe.py <emitter.cpp> [--out FILE]
Exit status 1 on any mismatch or uncovered ordinal.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cppx
import port
from port import Emu, E
from layouts import mk, fill, NONLIT_LOCS
import z3_ledger as ZL

MN = {"and_": "and", "or_": "or", "xor_": "xor", "not_": "not"}

EXCLUDED = {
    (E + "general_bin_instr", 0, 5): "memory destination: dst_loc is GeneralReg on every ADD/SUB/AND/OR/XOR path "
                                     "(asserted at 5734; avx_or_general_bin_instr calls it only with left GeneralReg)",
    (E + "general_bin_instr", 0, 6): "memory destination, as above",
    (E + "mov_literal_to_gpq256", 0, 0): "deferred-comparison branch: every ported op discharges before moving "
                                         "a literal (add 2516-2520 etc.)",
    (E + "mov_literal_to_mem", 0, 0): "remember_intermediate=true + assume_aligned: mov_literal_to_stack_offset, "
                                      "not reached from the ported ops (RuntimeImpl::pass keeps literals in rodata)",
    (E + "RuntimeImpl::mov_stack_arg", 0, 0): "register argument on the native stack: only the context (index 0) "
                                              "is passed as a register",
    (E + "is_bounded_by_bits", 0, 3): "bits >= 32 instantiation; touch_memory uses offset_bits = 28 (types.hpp:119)",
    (E + "is_bounded_by_bits", 0, 10): "bits >= 32 instantiation, as above",
    (E + "is_bounded_by_bits", 0, 24): "bits >= 32 instantiation, as above",
    (E + "not_", 0, 2): None,     # reached (no free AVX register); listed so the reason is visible if not covered
}
EXCLUDED = {k: v for k, v in EXCLUDED.items() if v is not None}

OP_FN = {"add": (E + "add", 1), "sub": (E + "sub", 1), "and_": (E + "and_", 1), "or_": (E + "or_", 1),
         "xor_": (E + "xor_", 1)}


def layouts():
    """yield (label, op, emu-after) for the concrete layouts"""
    # binary ops: all location pairs, liveness, register pressure, both orders, and literals of every limb class
    for op in ZL.BINOPS:
        for la in NONLIT_LOCS:
            for lb in NONLIT_LOCS + ["same"]:
                for live in ((False, False), (True, True)):
                    for free in ((True, True), (False, False)):
                        for swap in (False, True):
                            same = lb == "same"
                            emu, r, path, *_ = ZL.run_binop(op, (la, None), ((lb if not same else la), None), live, free, swap, (), same)
                            yield ("%s %s %s" % (op, la, lb), op, emu)
        for pat in ["ZZZZ", "MMMM", "PZZZ", "ZPZZ", "ZZPU", "UWNM", "NNNN", "WZZZ", "MMZZ", "ZZZW", "PNZM", "UZZZ"]:
            for llocs in ("L", "LA", "LG", "LSa"):
                for olocs in ("G", "A", "Sg", "Sa"):
                    for side in (0, 1):
                        for swap in (False, True):
                            ls, os_ = (llocs, pat), (olocs, None)
                            a, b = (ls, os_) if side == 0 else (os_, ls)
                            emu, *_ = ZL.run_binop(op, a, b, (False, False), (True, True), swap, ())
                            yield ("%s lit %s" % (op, pat), op, emu)
    for loc in NONLIT_LOCS:
        for live in (False, True):
            for free in ZL.FREE:
                emu = Emu()
                a = mk(emu, "a", loc)
                if live:
                    emu.stack.append(a)
                fill(emu, *free)
                emu.op_not(a)
                yield ("not " + loc, "not", emu)
    for kind in ("SAR", "SHL", "SHR"):
        for k in (1, 63, 64, 65, 128, 130, 192, 200, 255, 256):
            for loc in ("G", "A", "Sg"):
                for live in (False, True):
                    emu = Emu()
                    v = mk(emu, "v", loc)
                    if live:
                        emu.stack.append(v)
                    emu.shift_by_literal(kind, k, v)
                    yield ("%s %d %s" % (kind, k, loc), kind, emu)
    for k in range(0, 31):
        for loc in ("G", "A", "Sg"):
            for live in (False, True):
                emu = Emu()
                v = mk(emu, "v", loc)
                if live:
                    emu.stack.append(v)
                emu.op_signextend(k, v)
                yield ("signextend %d %s" % (k, loc), "signextend", emu)
    from x86m import M
    for free in (True, False):
        emu = Emu()
        fill(emu, free, True)
        emu.read_mem_be(M("evmmem", 0, 8))
        yield ("mload", "mload", emu)
    for loc in NONLIT_LOCS:
        emu = Emu()
        v = mk(emu, "v", loc)
        emu.mov_stack_elem_to_mem_be(v, M("evmmem", 0, 8))
        yield ("mstore " + loc, "mstore", emu)
    for pat in ["ZZZZ", "MMMM", "MMZZ", "PZZZ", "UZZZ", "WZZZ", "WPZZ", "WWWW"]:
        emu = Emu()
        v = mk(emu, "v", "L", pat)
        emu.mov_stack_elem_to_mem_be(v, M("evmmem", 0, 8))
        yield ("mstore lit " + pat, "mstore", emu)
    for loc in ("G", "A", "Sg", "L"):
        for live in (False, True):
            emu = Emu()
            v = mk(emu, "v", loc, (1 << 40) if loc == "L" else None)
            if live:
                emu.stack.append(v)
            emu.is_bounded_by_bits(v, 28)
            yield ("bounded " + loc, "membound", emu)
    for name in port.SIGS:
        n = sum(1 for k in port.SIGS[name] if k == "in")
        for combo in (["L"] * n, ["G1"] * n, ["A"] * n, ["Sg"] * n, ["G0"] + ["G1A"] * (n - 1)):
            emu = Emu()
            elems = [ZL.mk_arg(emu, "arg%d" % q, combo[q]) for q in range(n)]
            emu.stack = list(reversed(elems))
            emu.call_runtime(name, 7)
            yield ("abi %s %s" % (name, combo), "abi", emu)


def main():
    path = sys.argv[1]
    text = open(path).read()
    ext = {}
    for q, nth in port.PORTED:
        try:
            ext[(q, nth)] = cppx.extract(text, q, nth)
        except Exception as ex:
            ext[(q, nth)] = dict(error=str(ex), seq=[], macros=[])
    mt = cppx.macro_tables(text)
    mismatches, covered = [], set()
    n_ins = n_layouts = 0
    for label, op, emu in layouts():
        n_layouts += 1
        for mn, cite in emu.m.trace:
            n_ins += 1
            if cite is None:
                mismatches.append(dict(layout=label, mnemonic=mn, problem="no citation"))
                continue
            q, nth, k = cite[0], cite[1], cite[2]
            e = ext.get((q, nth))
            if e is None:
                mismatches.append(dict(layout=label, mnemonic=mn, cite=list(cite[:3]), problem="function not in PORTED"))
                continue
            if k >= len(e["seq"]):
                mismatches.append(dict(layout=label, mnemonic=mn, cite=list(cite[:3]), problem="ordinal beyond the %d calls in the C++ text" % len(e["seq"])))
                continue
            _, cmn, line = e["seq"][k]
            covered.add((q, nth, k))
            if cmn.startswith("*"):
                table, ix = cite[3], cite[4]
                if cmn[1:] != table:
                    mismatches.append(dict(layout=label, mnemonic=mn, cite=list(cite[:3]), line=line, problem="table %s in C++, port used %s" % (cmn, table)))
                    continue
                fnq, fnn = OP_FN[op]
                macros = ext.get((fnq, fnn)) or cppx.extract(text, fnq, fnn)
                if not macros["macros"]:
                    mismatches.append(dict(layout=label, mnemonic=mn, cite=list(cite[:3]), problem="no macro call site in %s" % fnq))
                    continue
                mname, args, mline = macros["macros"][0]
                want = cppx.resolve(mt, mname, args, table, ix)
            else:
                want = cmn
            want = MN.get(want, want)
            if want == "movsx" and mn == "movsxd":
                want = "movsxd"
            if mn != want:
                mismatches.append(dict(layout=label, mnemonic=mn, cite=list(cite[:3]), line=line, cpp=want, problem="mnemonic differs"))
    for op, fq in OP_FN.items():
        if (fq not in ext) or not ext[fq]["macros"]:
            pass
    uncovered = []
    for (q, nth), e in ext.items():
        for k, cmn, line in e["seq"]:
            if (q, nth, k) not in covered and (q, nth, k) not in EXCLUDED:
                uncovered.append(dict(fn=q, nth=nth, ordinal=k, mnemonic=cmn, line=line))
    errors = [dict(fn=q, nth=n, error=e["error"]) for (q, n), e in ext.items() if "error" in e]
    out = dict(emitter=path, layouts=n_layouts, instructions=n_ins, functions=len(ext),
               cpp_calls=sum(len(e["seq"]) for e in ext.values()), covered=len(covered),
               excluded={"%s#%d:%d" % k: v for k, v in EXCLUDED.items()},
               mismatches=mismatches[:50], n_mismatches=len(mismatches), uncovered=uncovered, extract_errors=errors)
    print(json.dumps({k: v for k, v in out.items() if k not in ("mismatches", "excluded")}, indent=0)[:3000])
    for m in mismatches[:8]:
        print("MISMATCH", m)
    if "--out" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
    sys.exit(1 if (mismatches or uncovered or errors) else 0)


if __name__ == "__main__":
    main()
