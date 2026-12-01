#!/usr/bin/env python3
"""Opcode-level confirmation (local anvil, debug_traceCall with the same override) that the probe takes:
  (a) FullMath's 512-bit path: MULMOD(a,b,2^256-1) with a*b >= 2^256 inside the PoolManager, followed by MULMOD(a,b,d)
  (b) MULMOD with modulus >= 2^192 (bor memo path, z[3] != 0): runs of the same modulus and changes of modulus
  (c) the Knuth add-back of holiman/uint256 at TickMath.sol:104, DIV(2^256-1, price), per knuth.py
usage: python3 -I trace.py <codes.json> <anvil rpc> <out.json>"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe as P, scenario as S
from knuth import div_branches, mulmod_branches

c = json.load(open(sys.argv[1]))
url = sys.argv[2]
call = {"from": P.h(S.CALLER), "to": P.h(S.DRV), "data": P.calldata(c), "gas": hex(P.GAS)}
opts = {"stateOverrides": P.override(c), "disableStorage": True, "enableMemory": False, "disableStack": False}
r = P.rpc(url, "debug_traceCall", [call, "latest", opts], timeout=1800)
if "result" not in r:
    sys.exit(str(r)[:500])
logs = r["result"]["structLogs"]
U = 1 << 256
mm, dv = [], []
# depth of the PoolManager frames: track CALL targets is costly; instead we keep every MULMOD/DIV and later
# restrict to the forms that only the PoolManager's libraries produce (modulus 2^256-1, dividend 2^256-1)
for i, l in enumerate(logs):
    op = l["op"]
    if op in ("MULMOD", "DIV"):
        st = [int(x, 16) for x in l["stack"]]
        if op == "MULMOD":
            a, b, m = st[-1], st[-2], st[-3]
            mm.append((i, l["depth"], a, b, m))
        else:
            x, y = st[-1], st[-2]
            dv.append((i, l["depth"], x, y))
out = {"gas_used": r["result"].get("gas"), "failed": r["result"].get("failed"), "n_steps": len(logs),
       "n_mulmod": len(mm), "n_div": len(dv)}
# (a) 512-bit path
fm512 = []
for k, (i, d, a, b, m) in enumerate(mm):
    if m == U - 1 and a * b >= U and k + 1 < len(mm):
        i2, d2, a2, b2, m2 = mm[k + 1]
        if (a2, b2) == (a, b) and m2 != U - 1:
            fm512.append({"step": i, "a": hex(a), "b": hex(b), "d": hex(m2), "q_exact": hex(a * b // m2)})
out["fullmath_512_taken"] = len(fm512)
out["fullmath_512_examples"] = fm512[:5]
# (b) MULMOD moduli >= 2^192 and the memo sequence (same modulus repeated, then a different one)
big = [(i, m) for (i, d, a, b, m) in mm if m >> 192]
seq = []
for i, m in big:
    if not seq or seq[-1][0] != m:
        seq.append([m, 1])
    else:
        seq[-1][1] += 1
out["mulmod_ge_2_192"] = len(big)
out["mulmod_ge_2_192_not_max"] = sum(1 for _, m in big if m != U - 1)
out["memo_runs"] = len(seq)
out["memo_hits"] = sum(n - 1 for _, n in seq)
out["memo_misses_after_other_modulus"] = len(seq) - 1
out["distinct_big_moduli"] = len(set(m for _, m in big))
out["memo_run_examples"] = [[hex(m), n] for m, n in seq[:12]]
out["mulmod_branch_counts"] = {}
for (i, d, a, b, m) in mm:
    for t in mulmod_branches(a, b, m):
        out["mulmod_branch_counts"][t] = out["mulmod_branch_counts"].get(t, 0) + 1
# (c) DIV(2^256-1, price) at TickMath.sol:104 and add-back
tm = [(i, y) for (i, d, x, y) in dv if x == U - 1]
ab = [(i, y) for (i, y) in tm if "knuth.add_back" in div_branches(U - 1, y)]
out["tickmath_div_calls"] = len(tm)
out["tickmath_div_add_back"] = len(ab)
out["tickmath_add_back_prices"] = [hex(y) for _, y in ab]
allb = {}
for (i, d, x, y) in dv:
    for t in div_branches(x, y):
        allb[t] = allb.get(t, 0) + 1
out["div_branch_counts"] = allb
json.dump(out, open(sys.argv[3], "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if not k.endswith("examples")}, indent=1)[:3000])
