"""R3: what the PoolManager words owe per currency against what the PoolManager holds, at the R2 pin.
Obligation = position principal (rounded down, as a removal pays) + uncollected position fees + protocol fees accrued + ERC-6909 claims.
usage: r3_solvency.py <out.json>"""
import sys, json, time
from vrpc import *
from slots import build, w, mapslot
from vk import keccak
import vmath as m
d = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "out/pm_logs_r2.json")); P = d["pin"]
R = json.load(open(sys.argv[3] if len(sys.argv) > 3 else "out/r2_words.json")); assert R["pin"] == P
W = {int(k, 16): int(v, 16) for k, v in R["words"].items()}
slots, model = build(d["logs"]); pools = model["pools"]
def sgn128(x): return x - (1 << 128) if x >> 127 else x
owe = {}; detail = {}; inv = {"liquidityWord": 0, "tickGross": 0, "tickNet": 0, "posLiqVsEvents": 0, "poolsChecked": 0, "ticksChecked": 0}
def add(c, x, kind):
    owe[c] = owe.get(c, 0) + x; detail.setdefault(c, {}); detail[c][kind] = detail[c].get(kind, 0) + x
bypool = {}
for (pid, owner, tl, tu, salt), ev in model["positions"].items():
    key = keccak(owner.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt))
    s = mapslot(key, pools[pid]["base"] + 6)
    L = W[s] & ((1 << 128) - 1)
    if L != ev: inv["posLiqVsEvents"] += 1
    bypool.setdefault(pid, []).append((tl, tu, L, W[s + 1], W[s + 2]))
for pid, p in pools.items():
    base = p["base"]; sp, tick, pf, lf = m.slot0(W[base]); g0, g1, liq = W[base + 1], W[base + 2], W[base + 3]
    inr = 0; gross = {}; net = {}
    for (tl, tu, L, last0, last1) in bypool.get(pid, []):
        if tl <= tick < tu: inr += L
        gross[tl] = gross.get(tl, 0) + L; gross[tu] = gross.get(tu, 0) + L
        net[tl] = net.get(tl, 0) + L; net[tu] = net.get(tu, 0) - L
        if L == 0: continue
        a0, a1 = m.principal(tick, sp, tl, tu, L, False)
        lo = mapslot(w(tl), base + 4); up = mapslot(w(tu), base + 4)
        f0, f1 = m.feeGrowthInside(tick, tl, tu, g0, g1, (W[lo + 1], W[lo + 2]), (W[up + 1], W[up + 2]))
        add(p["c0"], a0, "principal"); add(p["c1"], a1, "principal")
        add(p["c0"], m.feesOwed(f0, last0, L), "fees"); add(p["c1"], m.feesOwed(f1, last1, L), "fees")
    inv["poolsChecked"] += 1
    if inr != liq: inv["liquidityWord"] += 1
    for t in p["ticks"]:
        tw = W[mapslot(w(t), base + 4)]; inv["ticksChecked"] += 1
        if tw & ((1 << 128) - 1) != gross.get(t, 0): inv["tickGross"] += 1
        if sgn128(tw >> 128) != net.get(t, 0): inv["tickNet"] += 1
for c in model["currencies"]:
    x = W[mapslot(w(c), 1)]
    if x: add(c, x, "protocolFees")
claimMismatch = 0
for (holder, cid), ev in model["claims"].items():
    if holder == 0: continue
    x = W[mapslot(w(cid), mapslot(w(holder), 4))]
    if x != ev: claimMismatch += 1
    if x: add(cid, x, "claims")   # the claim id is uint160(currency), src/PoolManager.sol:322-336
inv["claimWordVsEvents"] = claimMismatch
curs = sorted(set(owe) | model["currencies"])
def bal(host, tag):
    out = {}
    for i in range(0, len(curs), 40):
        part = curs[i:i + 40]
        reqs = [("eth_getBalance", [PM, tag]) if c == 0 else ("eth_call", [{"to": "0x%040x" % c, "data": "0x70a08231" + w(int(PM, 16)).hex()}, tag]) for c in part]
        try: res = batch(host, reqs)
        except Exception:
            res = []
            for (mth, prm) in reqs:
                try: res.append(call(host, mth, prm, tries=3))
                except Exception as e: res.append(None)
        for c, r in zip(part, res):
            out[c] = None if (r is None or r == "0x") else int(r[:66], 16)
        time.sleep(0.2)
    return out
B1 = bal("hyperlend", hex(P)); B2 = bal("drpc", hex(P)); B3 = bal("purroof", hex(P))
rows = []; short = []
for c in curs:
    o = owe.get(c, 0); b = B1.get(c)
    row = {"currency": "0x%040x" % c, "owed": str(o), "balance": None if b is None else str(b), "detail": {k: str(v) for k, v in detail.get(c, {}).items()},
           "balanceEqualOnThreeHosts": B1.get(c) == B2.get(c) == B3.get(c)}
    if b is not None: row["surplus"] = str(b - o)
    rows.append(row)
    if o > 0 and (b is None or b < o): short.append(row)
res = {"pin": P, "pinHash": d["pinHash"], "currencies": len(curs), "withObligation": sum(1 for c in curs if owe.get(c, 0) > 0), "short": short,
       "balanceUnreadable": sum(1 for c in curs if B1.get(c) is None), "balancesDifferAcrossHosts": sum(1 for r in rows if not r["balanceEqualOnThreeHosts"]),
       "invariants": inv, "rows": rows}
json.dump(res, open(sys.argv[1], "w"), indent=0)
print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))
