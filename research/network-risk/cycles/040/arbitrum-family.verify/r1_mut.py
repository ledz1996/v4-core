"""Plant faults in the function bodies of the copied module: one changed opcode byte per mutant.
Writes a JSON list of mutants (absolute file offset in the export-patched copy, old byte, new byte)."""
import sys, json, random
from wasmp import Mod
from wdis import decode
mod, mapf, seed, outf, per = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
R = random.Random(seed)
m = Mod(open(mod, "rb").read()); mp = json.load(open(mapf))
SW = {0x7c: [0x7d], 0x7d: [0x7c], 0x7e: [0x7c], 0x83: [0x84], 0x84: [0x83, 0x85], 0x85: [0x84], 0x86: [0x88], 0x88: [0x86, 0x87], 0x87: [0x88],
      0x54: [0x58, 0x56], 0x56: [0x5a, 0x54], 0x58: [0x54], 0x5a: [0x56], 0x51: [0x52], 0x52: [0x51], 0x53: [0x55, 0x57], 0x55: [0x53, 0x59],
      0x57: [0x53], 0x59: [0x55], 0x79: [0x7a], 0x7a: [0x79], 0x80: [0x82], 0x82: [0x80], 0x89: [0x8a], 0x8a: [0x89]}
U = "github.com/holiman/uint256."
targets = [U + "(*Int)." + n for n in ("MulMod", "AddMod", "Div", "Mod", "SDiv", "SMod", "Exp", "ExtendSign", "SRsh", "Lsh", "Rsh", "Byte", "Mul", "Add", "Sub",
           "Lt", "Gt", "Slt", "Sgt", "Eq", "reduce4", "squared", "Not", "IsZero")] + [U + n for n in ("umul", "udivrem", "udivremKnuth", "udivremBy1", "Reciprocal", "subMulTo", "udivrem2by1")]
V = "github.com/ethereum/go-ethereum/core/vm."
targets += [V + n for n in ("opSAR", "opSHL", "opSHR", "opSignExtend", "opMulmod", "opAddmod", "opSdiv", "opSmod", "opLt", "opSlt", "opByte")]
muts = []
for t in targets:
    if t not in mp["names"]: print("absent", t); continue
    fidx = int(mp["names"][t][1:]); s, e = m.code[fidx]; body = m.raw[s:e]
    ins = [(o, op) for o, op, _ in decode(body) if op in SW]
    R.shuffle(ins)
    for o, op in ins[:per]:
        muts.append({"fn": t.split("/")[-1], "offset": s + o, "old": op, "new": R.choice(SW[op]), "bodyOffset": o, "bodyLen": e - s, "candidates": len(ins)})
json.dump(muts, open(outf, "w"))
print(len(muts), "mutants over", len(targets), "functions")
