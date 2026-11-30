"""Which PoolManager words follow from the contract's own logs (bound to headers in R1) by the bookkeeping of src/, without any trace:
slot0 (price and tick of the last Swap or Initialize, lpFee of Initialize, src/libraries/Pool.sol:100-107 and src/PoolManager.sol:241-250),
pool liquidity (last Swap event, else sum of in-range positions), tick liquidityGross/Net (Pool.sol:520-558), bitmap (TickBitmap.sol:47-75),
position liquidity (Position.sol:82-91), ERC-6909 balances, isOperator, owner. Compared with the words read at the pin.
usage: r2_fromlogs.py <logs.json> <words.json> <out.json>"""
import sys, json
from slots import build, w, mapslot, T, words, sgn, h2i
from vk import keccak
import vmath as m
d = json.load(open(sys.argv[1])); W = {int(k, 16): int(v, 16) for k, v in json.load(open(sys.argv[2]))["words"].items()}
slots, model = build(d["logs"]); pools = model["pools"]
exp = {}
last = {}; ops = {}; owner = None
for l in d["logs"]:
    t0 = l["topics"][0]; dd = words(l["data"])
    if t0 == T["init"]:
        pid = h2i(l["topics"][1]); fee = dd[0]; last[pid] = {"sp": dd[3], "tick": sgn(dd[4]), "lp": 0 if fee == 0x800000 else fee, "swapLiq": None, "dynamic": fee == 0x800000}
    elif t0 == T["swap"]:
        pid = h2i(l["topics"][1]); last[pid].update(sp=dd[2], tick=sgn(dd[4]), swapLiq=dd[3])
    elif t0 == T["mod"]:
        pid = h2i(l["topics"][1]); last[pid]["swapLiq"] = None   # liquidity may change after the last swap
    elif t0 == T["op"]:
        o = h2i(l["topics"][1]); op = h2i(l["topics"][2]); exp[mapslot(w(op), mapslot(w(o), 3))] = dd[0]
    elif t0 == T["own"]: owner = h2i(l["topics"][2])
exp[0] = owner
pos = {}
for (pid, o, tl, tu, salt), L in model["positions"].items():
    key = keccak(o.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt))
    exp[mapslot(key, pools[pid]["base"] + 6)] = L; pos.setdefault(pid, []).append((tl, tu, L))
dyn = 0
for pid, p in pools.items():
    base = p["base"]; s = last[pid]
    word0 = s["sp"] | ((s["tick"] % (1 << 24)) << 160) | (s["lp"] << 208)
    if s["dynamic"]:
        dyn += 1; exp[base] = ("masked", word0 & ((1 << 184) - 1))   # lpFee of a dynamic pool is set by its hook without a log
    else: exp[base] = word0
    gross = {}; net = {}; inr = 0
    for (tl, tu, L) in pos.get(pid, []):
        gross[tl] = gross.get(tl, 0) + L; gross[tu] = gross.get(tu, 0) + L; net[tl] = net.get(tl, 0) + L; net[tu] = net.get(tu, 0) - L
        if tl <= s["tick"] < tu: inr += L
    exp[base + 3] = inr
    bm = {}
    for t in p["ticks"]:
        exp[mapslot(w(t), base + 4)] = gross.get(t, 0) | ((net.get(t, 0) % (1 << 128)) << 128)
        c = t // p["tickSpacing"]; bm.setdefault(c >> 8, 0)
        if gross.get(t, 0): bm[c >> 8] |= 1 << (c & 255)
    for wp, v in bm.items(): exp[mapslot(w(wp), base + 5)] = v
for (holder, cid), v in model["claims"].items():
    if holder: exp[mapslot(w(cid), mapslot(w(holder), 4))] = v
from collections import Counter
eq = Counter(); ne = Counter(); bad = []
for s, e in exp.items():
    kind = slots[s][0]; got = W[s]
    ok = (got & ((1 << 184) - 1)) == e[1] if isinstance(e, tuple) else got == e
    (eq if ok else ne)[kind] += 1
    if not ok and len(bad) < 10: bad.append((kind, hex(s), hex(got), str(e)))
nz = sum(1 for s in exp if W[s]); allnz = sum(1 for v in W.values() if v)
res = {"pin": d["pin"], "wordsDeterminedByLogs": len(exp), "equal": dict(eq), "notEqual": dict(ne), "examples": bad, "dynamicFeePoolsMasked": dyn,
       "nonzeroWordsDeterminedByLogs": nz, "nonzeroWordsAtPin": allnz, "nonzeroNotDetermined": dict(Counter(slots[s][0] for s, v in W.items() if v and s not in exp))}
json.dump(res, open(sys.argv[3], "w"), indent=1); print(json.dumps(res, indent=1))
