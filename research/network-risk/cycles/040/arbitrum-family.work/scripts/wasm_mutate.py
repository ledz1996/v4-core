"""Planted faults for the function body comparison: in a copy of the local reference build, change one arithmetic
opcode inside a chosen uint256 function (same length, still valid wasm) and check that wasmdis reports the function
as different from replay.wasm. Nothing is executed."""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wasmdis
from wasm_read import uleb
SWAP = {0x7c: 0x7d, 0x7d: 0x7c, 0x7e: 0x7c, 0x83: 0x84, 0x84: 0x83, 0x86: 0x88, 0x88: 0x86, 0x87: 0x88, 0x51: 0x52, 0x52: 0x51,
        0x54: 0x56, 0x56: 0x54, 0x58: 0x5a, 0x5a: 0x58, 0x80: 0x82, 0x82: 0x80, 0x50: 0x45}   # i64 add/sub/mul/and/or/shl/shr, comparisons, div/rem, eqz
replay, ref, outp, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
rng = random.Random(seed); A = wasmdis.Module(replay); B = wasmdis.Module(ref)
names = sorted(n for n in B.byname if n.startswith("github.com/holiman/uint256.") and n in A.byname)
want = [n for n in names if n.split(".")[-1] in ("MulMod", "AddMod", "Div", "SDiv", "Mod", "SMod", "Exp", "ExtendSign", "Lsh", "Rsh", "SRsh", "Byte",
        "Mul", "Add", "Sub", "Lt", "Gt", "Slt", "Sgt", "Eq", "udivrem", "udivremKnuth", "udivremBy1", "udivrem2by1", "reduce4", "Reciprocal", "umul", "subMulTo", "addTo", "squared", "MulDivOverflow", "MulOverflow")]
res = {"seed": seed, "tried": 0, "caught": 0, "rows": []}
for n in want:
    idx = B.byname[n][0]; s, e = B.bodies[idx]; b = B.b
    nl, i = uleb(b, s)
    for _ in range(nl): c, i = uleb(b, i); i += 1
    # walk instructions to find opcode byte offsets
    offs = []; j = i
    starts = []; ins = wasmdis.decode(b, i, e, starts); offs = [(o, op) for o, (op, imm) in zip(starts, ins)]
    cands = [(o, op) for o, op in offs if op in SWAP]
    for o, op in rng.sample(cands, min(3, len(cands))):
        nb = bytearray(b); nb[o] = SWAP[op]; B2 = wasmdis.Module.__new__(wasmdis.Module); B2.__dict__.update(B.__dict__); B2.b = bytes(nb)
        ok, soft, diff = wasmdis.same(A.norm(A.byname[n][0]), B2.norm(idx))
        res["tried"] += 1; res["caught"] += (not ok); res["rows"].append({"function": n, "offset": o, "from": hex(op), "to": hex(SWAP[op]), "caught": not ok})
json.dump(res, open(outp, "w"), indent=1); print({k: res[k] for k in ("seed", "tried", "caught")}, "functions", len(want))
