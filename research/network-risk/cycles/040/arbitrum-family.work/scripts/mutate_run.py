"""Planted faults for the local run: change one arithmetic or comparison opcode inside a named function of the local
harness module, run the mutant under Node WASI on the vector file, and record whether the output differs from the
expected file (or the module traps). Only local builds are mutated and run; replay.wasm is never executed."""
import sys, os, json, random, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wasmdis
from wasm_read import uleb
SWAP = {0x7c: 0x7d, 0x7d: 0x7c, 0x7e: 0x7c, 0x83: 0x84, 0x84: 0x83, 0x85: 0x84, 0x86: 0x88, 0x88: 0x86, 0x87: 0x88, 0x51: 0x52, 0x52: 0x51,
        0x54: 0x58, 0x56: 0x5a, 0x58: 0x54, 0x5a: 0x56, 0x80: 0x82, 0x82: 0x80, 0x53: 0x57, 0x55: 0x59, 0x57: 0x53, 0x59: 0x55}
mod, vec, exp, outp, seed, per = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
B = wasmdis.Module(mod); rng = random.Random(seed); expected = open(exp, "rb").read()
want = ["MulMod", "reduce4", "Reciprocal", "udivremKnuth", "udivrem2by1", "udivremBy1", "udivrem", "umul", "umulHop", "umulStep", "subMulTo", "AddMod", "Div", "Mod", "SDiv", "SMod",
        "ExtendSign", "SRsh", "Lsh", "Rsh", "Byte", "Lt", "Gt", "Slt", "Sgt", "Exp", "squared", "Mul", "codeBitmapInternal",
        "opAdd", "opSub", "opMul", "opDiv", "opSdiv", "opMod", "opSmod", "opExp", "opSignExtend", "opNot", "opLt", "opGt", "opSlt", "opSgt", "opEq", "opIszero",
        "opAnd", "opOr", "opXor", "opByte", "opAddmod", "opMulmod", "opSHL", "opSHR", "opSAR"]
res = {"module": mod, "seed": seed, "tried": 0, "caught": 0, "missed": [], "rows": []}
tmp = tempfile.mkdtemp()
for w in want:
    names = [n for n in B.byname if n.endswith("." + w) and ("uint256" in n or "vmjd" in n or "vmops" in n)]
    if not names: res["rows"].append({"function": w, "note": "no separate body in the harness module"}); continue
    idx = B.byname[names[0]][0]; s, e = B.bodies[idx]; b = B.b
    nl, i = uleb(b, s)
    for _ in range(nl): c, i = uleb(b, i); i += 1
    starts = []; ins = wasmdis.decode(b, i, e, starts); offs = [(o, op) for o, (op, imm) in zip(starts, ins)]
    cands = [(o, op) for o, op in offs if op in SWAP]
    for o, op in rng.sample(cands, min(per, len(cands))):
        nb = bytearray(b); nb[o] = SWAP[op]; mp = os.path.join(tmp, "m.wasm"); gp = os.path.join(tmp, "got.bin")
        open(mp, "wb").write(nb)
        try:
            r = subprocess.run(["node", "--no-warnings", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_wasi.js"), mp, vec, gp], capture_output=True, timeout=20)
            got = open(gp, "rb").read() if os.path.exists(gp) else b""; caught = got != expected
        except subprocess.TimeoutExpired: caught = True
        res["tried"] += 1; res["caught"] += caught
        row = {"function": names[0], "offset": o, "from": hex(op), "to": hex(SWAP[op]), "caught": caught}
        res["rows"].append(row)
        if not caught: res["missed"].append(row)
json.dump(res, open(outp, "w"), indent=1); print({k: res[k] for k in ("tried", "caught")}, "missed", [(m["function"].split(".")[-1], m["from"], m["to"]) for m in res["missed"]])
