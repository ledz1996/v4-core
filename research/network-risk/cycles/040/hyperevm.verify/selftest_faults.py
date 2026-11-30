"""Planted faults in the verifier's own harness.
 A. gotrie: 8 kinds of receipt or header fault on 40 seeded PoolManager blocks each; caught when the recomputed root, bloom or hash no longer equals the header.
 B. vmath: 6 arithmetic faults; caught when the solvency result at pin 52,640,000 leaves the band observed without a fault
    (every currency covered, surplus at most 629 units).
 C. slots: 3 derivation faults; caught when the nonzero count or the event invariants change.
usage: selftest_faults.py <out.json>"""
import sys, json, random, subprocess, copy
import vmath as m
from slots import build, w, mapslot
from vk import keccak
res = {"seed": 4003}
random.seed(4003)
# ---- A ----
lines = [json.loads(l) for l in open("out/r1_hypurr.jsonl")]
lines = [d for d in lines if any(rc["logs"] for rc in d["receipts"]) and len(d["receipts"]) >= 2]
def flipbit(hx, i): 
    b = bytearray.fromhex(hx[2:]); b[i % len(b)] ^= 1 << (i % 8); return "0x" + b.hex()
def fA(kind, d):
    d = copy.deepcopy(d); rcs = d["receipts"]; withlogs = [r for r in rcs if r["logs"]]; r = random.choice(withlogs); l = random.choice(r["logs"])
    if kind == "data bit":
        cands = [x for rr in withlogs for x in rr["logs"] if len(x["data"]) > 2]
        if not cands: return None
        l = random.choice(cands); l["data"] = flipbit(l["data"], random.randrange(1 << 16))
    elif kind == "topic bit":
        cands = [x for rr in withlogs for x in rr["logs"] if x["topics"]]
        if not cands: return None
        l = random.choice(cands); k = random.randrange(len(l["topics"])); l["topics"][k] = flipbit(l["topics"][k], random.randrange(256))
    elif kind == "log address bit": l["address"] = flipbit(l["address"], random.randrange(160))
    elif kind == "status": r2 = random.choice(rcs); r2["status"] = "0x0" if r2["status"] == "0x1" else "0x1"
    elif kind == "cumulative gas": r2 = random.choice(rcs); r2["cumulativeGasUsed"] = hex(int(r2["cumulativeGasUsed"], 16) + 1)
    elif kind == "receipt order": i = random.randrange(len(rcs) - 1); rcs[i], rcs[i + 1] = rcs[i + 1], rcs[i]
    elif kind == "receipt type": r2 = random.choice(rcs); r2["type"] = "0x0" if r2["type"] != "0x0" else "0x2"
    elif kind == "header field": d["header"]["gasUsed"] = hex(int(d["header"]["gasUsed"], 16) ^ 1)
    return d
A = {}
for kind in ("data bit", "topic bit", "log address bit", "status", "cumulative gas", "receipt order", "receipt type", "header field"):
    sample = random.sample(lines, 40); inp = [x for x in (fA(kind, d) for d in sample) if x is not None]
    out = subprocess.run(["./gotrie/gotrie"], input="\n".join(json.dumps(x) for x in inp) + "\n", capture_output=True, text=True).stdout.splitlines()
    caught = sum(1 for o in map(json.loads, out) if not (o["rootEqual"] and o["hashEqual"] and o["bloomEqual"]))
    A[kind] = {"planted": len(inp), "caught": caught}
res["A_gotrie"] = A
# ---- B ----
d = json.load(open("out/pm_logs_52640000.json")); W = {int(k, 16): int(v, 16) for k, v in json.load(open("out/r2_words_52640000.json"))["words"].items()}
base = {r["currency"]: r for r in json.load(open("out/r3_solvency_52640000.json"))["rows"]}
slots, model = build(d["logs"]); pools = model["pools"]
def owed():
    owe = {}
    for (pid, owner, tl, tu, salt) in model["positions"]:
        p = pools[pid]; b = p["base"]
        key = keccak(owner.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt)); s = mapslot(key, b + 6)
        L = W[s] & ((1 << 128) - 1)
        if not L: continue
        sp, tick, _, _ = m.slot0(W[b]); a0, a1 = m.principal(tick, sp, tl, tu, L, False)
        lo = mapslot(w(tl), b + 4); up = mapslot(w(tu), b + 4)
        f0, f1 = m.feeGrowthInside(tick, tl, tu, W[b + 1], W[b + 2], (W[lo + 1], W[lo + 2]), (W[up + 1], W[up + 2]))
        owe[p["c0"]] = owe.get(p["c0"], 0) + a0 + m.feesOwed(f0, W[s + 1], L); owe[p["c1"]] = owe.get(p["c1"], 0) + a1 + m.feesOwed(f1, W[s + 2], L)
    for (holder, cid) in model["claims"]:
        if holder: owe[cid] = owe.get(cid, 0) + W[mapslot(w(cid), mapslot(w(holder), 4))]
    return owe
def judge(owe):
    short = big = changed = 0
    for c, o in owe.items():
        r = base["0x%040x" % c]; bal = int(r["balance"]); 
        if o != int(r["owed"]): changed += 1
        if o > bal: short += 1
        elif o and bal - o > 629: big += 1
    return {"currenciesChanged": changed, "short": short, "surplusAboveBand": big, "caught": short > 0 or big > 0}
ctrl = judge(owed()); assert ctrl["currenciesChanged"] == 0 and not ctrl["caught"], ctrl
B = {"control": ctrl}
orig = dict(K=list(m._K), mulDiv=m.mulDiv, a1=m.getAmount1Delta, a0=m.getAmount0Delta, fgi=m.feeGrowthInside, fo=m.feesOwed)
def restore(): m._K[:] = orig["K"]; m.mulDiv = orig["mulDiv"]; m.getAmount1Delta = orig["a1"]; m.getAmount0Delta = orig["a0"]; m.feeGrowthInside = orig["fgi"]; m.feesOwed = orig["fo"]
m._K[5] ^= 1 << 40; B["one bit of a TickMath constant"] = judge(owed()); restore()
m.mulDiv = lambda a, b, den: orig["mulDiv"](a, b, den) + 1; B["mulDiv one too high"] = judge(owed()); restore()
m.getAmount1Delta = lambda a, b, l, r: orig["a1"](a, b, l, True); m.getAmount0Delta = lambda a, b, l, r: orig["a0"](a, b, l, True); B["amounts rounded up on removal"] = judge(owed()); restore()
m.feeGrowthInside = lambda t, tl, tu, g0, g1, lo, up: orig["fgi"](t, tl, tu, g0, g1, up, lo); B["fee growth of lower and upper tick swapped"] = judge(owed()); restore()
m.feesOwed = lambda fgi, last, liq: (((fgi - last) % (1 << 256)) * liq) >> 127; B["fee shift by 127 instead of 128"] = judge(owed()); restore()
m.getAmount0Delta = lambda a, b, l, r: orig["a0"](a, b, l, r) - (1 if orig["a0"](a, b, l, r) > 0 else 0); B["amount0 one unit too low"] = judge(owed()); restore()
# the same six faults against the mined liquidity changes (out/r3_mined.json holds the parent words and the logged flows)
MR = [r for r in json.load(open("out/r3_mined.json"))["rows"]]
def mined():
    bad = 0
    for r in MR:
        v = [int(x, 16) for x in r["parentWords"]]; tl, tu = r["range"]; dl = int(r["liquidityDelta"])
        sp, tick, _, _ = m.slot0(v[0]); g0, g1 = v[1], v[2]
        def fgo(t, i): return ((g0, g1) if t <= tick else (0, 0)) if (v[i] & ((1 << 128) - 1)) == 0 else (v[i + 1], v[i + 2])
        f0, f1 = m.feeGrowthInside(tick, tl, tu, g0, g1, fgo(tl, 3), fgo(tu, 6)); Lb = v[9] & ((1 << 128) - 1)
        fee0, fee1 = m.feesOwed(f0, v[10], Lb), m.feesOwed(f1, v[11], Lb)
        if dl > 0: a0, a1 = m.principal(tick, sp, tl, tu, dl, True); c = (-a0 + fee0, -a1 + fee1)
        elif dl < 0: a0, a1 = m.principal(tick, sp, tl, tu, -dl, False); c = (a0 + fee0, a1 + fee1)
        else: c = (fee0, fee1)
        for side in (0, 1):
            if r["side%d" % side] == "equal" and int(r["flow%d" % side]) != -c[side]: bad += 1
    return bad
assert mined() == 0
BM = {}
m._K[5] ^= 1 << 40; BM["one bit of a TickMath constant"] = mined(); restore()
m.mulDiv = lambda a, b, den: orig["mulDiv"](a, b, den) + 1; BM["mulDiv one too high"] = mined(); restore()
m.getAmount1Delta = lambda a, b, l, r: orig["a1"](a, b, l, True); m.getAmount0Delta = lambda a, b, l, r: orig["a0"](a, b, l, True); BM["amounts rounded up on removal"] = mined(); restore()
m.feeGrowthInside = lambda t, tl, tu, g0, g1, lo, up: orig["fgi"](t, tl, tu, g0, g1, up, lo); BM["fee growth of lower and upper tick swapped"] = mined(); restore()
m.feesOwed = lambda fgi, last, liq: (((fgi - last) % (1 << 256)) * liq) >> 127; BM["fee shift by 127 instead of 128"] = mined(); restore()
m.getAmount0Delta = lambda a, b, l, r: orig["a0"](a, b, l, r) - (1 if orig["a0"](a, b, l, r) > 0 else 0); BM["amount0 one unit too low"] = mined(); restore()
for k in BM: B[k]["minedSidesBroken"] = BM[k]; B[k]["caughtBySolvencyBand"] = B[k]["caught"]; B[k]["caught"] = B[k]["caught"] or BM[k] > 0
res["B_vmath"] = B
# ---- C ----
C = {}
import slots as S
def count(sl): return sum(1 for s in sl if W.get(s, None)), sum(1 for s in sl if s not in W)
ok_nonzero = sum(1 for v in W.values() if v)
o_map = S.mapslot
S.mapslot = lambda key32, base: o_map(key32, base + 1 if base == 6 else base); s2, _ = S.build(d["logs"]); S.mapslot = o_map
C["pools mapping at slot 7 instead of 6"] = {"slotsNotInReadSet": sum(1 for s in s2 if s not in W), "caught": sum(1 for s in s2 if s not in W) > 0}
mods = [x for x in d["logs"] if x["topics"][0] == S.T["mod"] and S.sgn(S.words(x["data"])[2]) != 0]; victim = mods[100]   # a liquidity change, not a poke
logs2 = [l for l in d["logs"] if l is not victim]
s3, m3 = S.build(logs2); liqbad = 0
for (pid, o, tl, tu, salt), ev in m3["positions"].items():
    key = keccak(o.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt))
    if W[mapslot(key, m3["pools"][pid]["base"] + 6)] & ((1 << 128) - 1) != ev: liqbad += 1
gross = {}
for (pid, o, tl, tu, salt), ev in m3["positions"].items():
    gross[(pid, tl)] = gross.get((pid, tl), 0) + ev; gross[(pid, tu)] = gross.get((pid, tu), 0) + ev
tickbad = sum(1 for pid, p in m3["pools"].items() for t in p["ticks"] if W[mapslot(w(t), p["base"] + 4)] & ((1 << 128) - 1) != gross.get((pid, t), 0))
# a tick named only by the dropped log is no longer in the derived set; the words read at the pin still hold it
orphan = sum(1 for s_, v in W.items() if v and s_ not in s3)
C["one ModifyLiquidity log dropped"] = {"positionWordsNotEqualEventSum": liqbad, "tickGrossNotEqualEventSum": tickbad, "nonzeroWordsOutsideDerivedSet": orphan, "caught": liqbad > 0 or tickbad > 0}
dropped = [l for l in d["logs"] if l["topics"][0] == S.T["xfer"]][7]
logs3 = [l for l in d["logs"] if l is not dropped]; s4, m4 = S.build(logs3)
cb = sum(1 for (h, cid), ev in m4["claims"].items() if h and W.get(mapslot(w(cid), mapslot(w(h), 4)), 0) != ev)
C["one ERC-6909 Transfer log dropped"] = {"claimWordsNotEqualEventSum": cb, "caught": cb > 0}
res["C_slots"] = C
tot = sum(v["planted"] for v in A.values()) + 6 + 3; caught = sum(v["caught"] for v in A.values()) + sum(1 for k, v in B.items() if k != "control" and v["caught"]) + sum(1 for v in C.values() if v["caught"])
res["planted"] = tot; res["caught"] = caught
json.dump(res, open(sys.argv[1], "w"), indent=1); print(json.dumps(res, indent=1))
