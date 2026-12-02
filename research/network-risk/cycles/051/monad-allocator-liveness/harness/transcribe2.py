"""Operand-level transcription check (cycle 051; extends cycle 050's transcribe.py, which compares mnemonics only).

Runs the 050 port (harness/p050/port.py) over the 050 transcription layouts (transcribe.layouts()), recording the
operands of every executed instruction, and compares each against the operand constraints cppx2.py extracts from
the C++ call the instruction cites:
  fixed register ids and widths (x86::rax, x86::eax, .r32() views), integer immediates (literal or evaluated over the
  loop / shift variable domains), and memory displacements (addOffset sums; an rbp-based stack slot is compared
  modulo 32 because the slot base is a multiple of 32, other bases absolutely).
Symbolic register operands (dst_gpq[i] etc.) are not compared here (their values are what the 050 z3 proofs cover).
The mnemonic comparison of transcribe.py is rerun unchanged first.

usage: python3 -I transcribe2.py <emitter.cpp> [--out FILE]
Exit status 1 on any operand mismatch.
"""
import sys, os, json, io, contextlib
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, "p050"))
import cppx, cppx2
import x86m
from x86m import Machine, R, Imm, M, Y, X

STATE = {"get", "membyte", "load", "store", "yget", "yset", "val", "width", "setr"}
_stack = []


def _wrap(name, f):
    if getattr(f, "_wrapped", False):
        return f

    def w(self, *a, **k):
        _stack.append(a)
        try:
            return f(self, *a, **k)
        finally:
            _stack.pop()
    w._wrapped = True
    return w


def wrap_all():
    for _n in list(vars(Machine)):
        _f = getattr(Machine, _n)
        if callable(_f) and not _n.startswith("_") and _n not in STATE:
            setattr(Machine, _n, _wrap(_n, _f))


wrap_all()
_ins0 = Machine._ins


def _ins(self, name):
    _ins0(self, name)
    if not hasattr(self, "optrace"):
        self.optrace = []
    self.optrace.append((name, self.cite, _stack[-1] if _stack else None))


Machine._ins = _ins
import transcribe  # noqa: E402  (imports port with the wrapped Machine)
wrap_all()           # port.py / z3_ledger.py patch some Machine methods at import: wrap those too


def reg_of(a):
    if isinstance(a, str):
        return a, 64
    if isinstance(a, R):
        return a.r, a.bits
    if isinstance(a, Y):
        return "ymm%d" % a.n, 256
    if isinstance(a, X):
        return "xmm%d" % a.n, 128
    return None, None


def check(con, a):
    kind = con[0]
    if kind == "sym":
        return None
    if kind == "reg":
        r, b = reg_of(a)
        if r is None:
            return "C++ fixed register %s:%d, port operand %r" % (con[1], con[2], a)
        if con[1].startswith(("ymm", "xmm")):
            return None if r == con[1] else "C++ %s, port %s" % (con[1], r)
        return None if (r, b) == (con[1], con[2]) else "C++ %s:%d, port %s:%d" % (con[1], con[2], r, b)
    if kind == "width":
        r, b = reg_of(a)
        if r is None:
            return "C++ register view r%d, port operand %r" % (con[1], a)
        return None if b == con[1] else "C++ width %d, port %d" % (con[1], b)
    if kind == "imm":
        v = a.v if isinstance(a, Imm) else a if isinstance(a, int) else None
        if v is None or not isinstance(v, int):
            return None if isinstance(a, Imm) else "C++ immediate, port operand %r" % (a,)
        vals = {x & 0xFFFFFFFFFFFFFFFF for x in con[1]}
        return None if (v & 0xFFFFFFFFFFFFFFFF) in vals else "C++ immediate in %s, port %#x" % (sorted(con[1])[:8], v)
    if kind == "disp":
        if not isinstance(a, M):
            return "C++ memory operand, port %r" % (a,)
        if a.base == "rbp":
            ok = any((a.off - d) % 32 == 0 for d in con[1])
        else:
            ok = a.off in con[1]
        return None if ok else "C++ displacement in %s, port [%s%+d]" % (sorted(con[1])[:8], a.base, a.off)
    return None


def main():
    path = sys.argv[1]
    text = open(path).read()
    clean = cppx.blank_comments(text)
    ops = {}
    for q, nth in transcribe.port.PORTED:
        try:
            ops[(q, nth)] = cppx2.extract_ops(text, q, nth, clean)
        except Exception as ex:
            ops[(q, nth)] = ex
    counts = dict(instructions=0, operands=0, compared=0, by_kind={}, arity_skip=0, uncited=0)
    mismatches = []
    for label, op, emu in transcribe.layouts():
        for mn, cite, args in getattr(emu.m, "optrace", []):
            counts["instructions"] += 1
            if cite is None or args is None:
                counts["uncited"] += 1
                continue
            calls = ops.get((cite[0], cite[1]))
            if not isinstance(calls, list) or cite[2] >= len(calls):
                counts["uncited"] += 1
                continue
            c = calls[cite[2]]
            if len(c["cons"]) != len(args):
                counts["arity_skip"] += 1
                continue
            for pos, (con, a) in enumerate(zip(c["cons"], args)):
                counts["operands"] += 1
                if con[0] == "sym":
                    continue
                counts["compared"] += 1
                counts["by_kind"][con[0]] = counts["by_kind"].get(con[0], 0) + 1
                if mn == "vmovd" and pos == 0 and isinstance(a, str):
                    a = R(a, 32)      # x86m._vmovd_to_gpr writes R(d, 32) for a string destination (eax view)
                err = check(con, a)
                if err:
                    mismatches.append(dict(layout=label, fn=cite[0], ordinal=cite[2], line=c["line"], mnemonic=mn,
                                           operand=pos, cpp=c["args"][pos], problem=err))
    errors = {"%s#%d" % k: str(v) for k, v in ops.items() if not isinstance(v, list)}
    uniq = {}
    for m in mismatches:
        uniq.setdefault((m["fn"], m["line"], m["operand"], m["problem"]), m)
    out = dict(emitter=path, counts=counts, n_mismatches=len(mismatches), distinct_mismatches=list(uniq.values())[:60],
               extract_errors=errors)
    print(json.dumps(dict(counts=counts, n_mismatches=len(mismatches), distinct=len(uniq), extract_errors=errors), indent=0))
    for m in list(uniq.values())[:12]:
        print("OPERAND MISMATCH", m)
    if "--out" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
    sys.exit(1 if (mismatches or errors) else 0)


if __name__ == "__main__":
    main()
