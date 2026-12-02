"""Side-by-side listing for the manual operand review: for every assembler call site the port reached, the C++
statement (emitter.cpp) and up to four distinct operand tuples the port emitted there (general register 0 is
r12..r15, 1 is r8..r11, 2 is rcx,rsi,rdx,rdi; S_x / S<n> are stack slots, RO<n> rodata, CTX_* context fields,
EVM* the touched memory word).  Written to results/operand_listing.txt.

usage: python3 -I operand_listing.py <artifact PoolManager.json>
"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = [sys.argv[0], sys.argv[1]]
import emport
from cpptext import Cpp
import block_replay, z3_arith, z3_mem

art = sys.argv[1]
block_replay.ARGS[:] = [art]
block_replay.main()
z3_arith.CPP = Cpp(emport.default_cpp())
from transcribe import Checker
z3_arith.CHK = Checker(z3_arith.CPP)
rnd = random.Random(49)
for op in ("ADD", "SUB", "AND", "OR", "XOR", "NOT"):
    cs = list(z3_arith.cases(op, ["A", "B", "C", "D", "U"]))
    rnd.shuffle(cs)
    for c in cs[:400]:
        z3_arith.run(c)
cpp = z3_arith.CPP
out = []
for (line, k), recs in sorted(emport.OPLOG.items()):
    stmt = cpp.raw[line - 1].strip()
    j = line
    while not stmt.rstrip().endswith((";", "},")) and j < line + 4:
        stmt += " " + cpp.raw[j].strip()
        j += 1
    seen = []
    for ix, ops in recs:
        t = ("[%s] " % ix if ix is not None else "") + ops
        if t not in seen:
            seen.append(t)
        if len(seen) >= 4:
            break
    out.append("%5d  %s\n" % (line, stmt) + "".join("         port: %s %s\n" % (cpp.mn(line, k), s) for s in seen))
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "operand_listing.txt"), "w").write("\n".join(out))
print(len(emport.OPLOG), "assembler call sites listed")
