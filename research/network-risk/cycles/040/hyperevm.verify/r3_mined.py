"""Outside check for vmath.py: mined liquidity changes. For a transaction whose only PoolManager log is one ModifyLiquidity,
the net ERC-20 Transfer flow into the PoolManager in the header-bound receipt must equal the caller delta that vmath computes
from the pool words at the parent block (read by extsload on an archive replica).
usage: r3_mined.py <out.json>"""
import sys, json, time
from vrpc import *
from slots import build, w, mapslot, T, words, sgn, h2i
from r2_read import enc, dec
from vk import keccak
import vmath as m
XFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
logs = json.load(open("out/pm_logs.json"))["logs"]
slots, model = build(logs); pools = model["pools"]
bytx = {}; byblockpool = {}
for l in logs:
    bytx.setdefault(l["transactionHash"], []).append(l)
receipts = {}
for fn in ("out/r1_hypurr.jsonl", "out/r1_official_fill.jsonl"):
    for line in open(fn):
        d = json.loads(line)
        for i, rc in enumerate(d["receipts"]): receipts[(int(d["tag"].split(":")[1]), i)] = rc
# map tx hash -> receipt via the header tx list
txpos = {}
for fn in ("out/r1_hypurr.jsonl", "out/r1_official_fill.jsonl"):
    for line in open(fn):
        d = json.loads(line); b = int(d["tag"].split(":")[1])
        for i, h in enumerate(d["header"]["transactions"]): txpos[h] = (b, i)
cands = []
for tx, ls in bytx.items():
    if len(ls) != 1 or ls[0]["topics"][0] != T["mod"]: continue
    l = ls[0]; b = h2i(l["blockNumber"]); pid = h2i(l["topics"][1])
    # no other PoolManager log on the same pool in the same block
    if any(h2i(o["blockNumber"]) == b and o is not l and len(o["topics"]) > 1 and h2i(o["topics"][1]) == pid for o in logs if o["blockNumber"] == l["blockNumber"]): continue
    cands.append(l)
print("candidates", len(cands), file=sys.stderr)
out = []; PMi = int(PM, 16)
for n, l in enumerate(cands):
    b = h2i(l["blockNumber"]); pid = h2i(l["topics"][1]); owner = h2i(l["topics"][2]); d = words(l["data"])
    tl, tu, dl, salt = sgn(d[0]), sgn(d[1]), sgn(d[2]), d[3]; p = pools[pid]; base = p["base"]
    key = keccak(owner.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt))
    ps = mapslot(key, base + 6); lo = mapslot(w(tl), base + 4); up = mapslot(w(tu), base + 4)
    sl = [base, base + 1, base + 2, lo, lo + 1, lo + 2, up, up + 1, up + 2, ps, ps + 1, ps + 2]
    v = dec(call("hyperlend", "eth_call", [{"to": PM, "data": enc(sl)}, hex(b - 1)]), len(sl))
    sp, tick, pf, lf = m.slot0(v[0]); g0, g1 = v[1], v[2]
    def fgo(t, i):
        gross = v[i] & ((1 << 128) - 1)
        if gross == 0: return (g0, g1) if t <= tick else (0, 0)   # Pool.sol:533-539
        return (v[i + 1], v[i + 2])
    f0, f1 = m.feeGrowthInside(tick, tl, tu, g0, g1, fgo(tl, 3), fgo(tu, 6))
    Lb = v[9] & ((1 << 128) - 1)
    fee0, fee1 = m.feesOwed(f0, v[10], Lb), m.feesOwed(f1, v[11], Lb)
    if dl > 0:
        a0, a1 = m.principal(tick, sp, tl, tu, dl, True); c0, c1 = -a0 + fee0, -a1 + fee1
    elif dl < 0:
        a0, a1 = m.principal(tick, sp, tl, tu, -dl, False); c0, c1 = a0 + fee0, a1 + fee1
    else: c0, c1 = fee0, fee1
    rc = receipts[txpos[l["transactionHash"]]]
    flow = {}
    for g in rc["logs"]:
        if g["topics"] and g["topics"][0] == XFER and len(g["topics"]) == 3:
            tok = h2i(g["address"]); amt = h2i(g["data"]) if len(g["data"]) > 2 else 0
            if h2i(g["topics"][2]) == PMi: flow[tok] = flow.get(tok, 0) + amt
            if h2i(g["topics"][1]) == PMi: flow[tok] = flow.get(tok, 0) - amt
    r = {"tx": l["transactionHash"], "block": b, "pool": hex(pid), "hooks": hex(p["hooks"]), "liquidityDelta": str(dl), "tick": tick, "range": [tl, tu],
         "region": "below" if tick < tl else ("inside" if tick < tu else "above"), "feesNonzero": bool(fee0 or fee1),
         "parentWords": [hex(x) for x in v], "flow0": str(flow.get(p["c0"], 0)), "flow1": str(flow.get(p["c1"], 0)), "c0": hex(p["c0"]), "c1": hex(p["c1"]), "salt": hex(salt)}
    for side, cur, c in (("0", p["c0"], c0), ("1", p["c1"], c1)):
        if cur == 0: r["side" + side] = "native, not checked"
        else:
            got = flow.get(cur, 0); r["side" + side] = "equal" if got == -c else f"differs: expected inflow {-c}, logs show {got}"
    out.append(r)
    if n % 50 == 0: print(n, file=sys.stderr)
    time.sleep(0.05)
from collections import Counter
summ = Counter(); 
for r in out:
    for s in ("side0", "side1"): summ[r[s].split(":")[0]] += 1
reg = Counter((r["region"], "add" if int(r["liquidityDelta"]) > 0 else ("remove" if int(r["liquidityDelta"]) < 0 else "poke"), r["feesNonzero"]) for r in out if r["side0"].startswith(("equal", "native")) and r["side1"].startswith(("equal", "native")))
json.dump({"candidates": len(cands), "sides": dict(summ), "fullyEqualByCase": {str(k): v for k, v in reg.items()}, "rows": out}, open(sys.argv[1], "w"))
print(json.dumps({"candidates": len(cands), "sides": dict(summ), "fullyEqualByCase": {str(k): v for k, v in reg.items()}}, indent=1))
