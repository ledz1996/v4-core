"""Independent derivation of two numerators of the finding from events and the source, with no trace.
slot0: the live slot0 word of a pool has reached a log iff, after the last event that writes slot0 (Initialize or Swap), a ModifyLiquidity with a
nonzero delta and tickLower <= tick < tickUpper ran: only then is sqrtPriceX96 used in an amount (src/libraries/Pool.sol:218-226) that leaves as a transfer.
position liquidity: the live word has reached a log iff the last ModifyLiquidity of the position is a poke (delta 0): Position.update then uses the stored
liquidity in the fee product without rewriting it (src/libraries/Position.sol:82-96).
Compared with the classes in the researcher's out/taint-versions.json."""
import json
from slots import build, w, mapslot, T, words, sgn, h2i
from vk import keccak
PIN = 52640000
logs = json.load(open("out/pm_logs_52640000.json"))["logs"]
slots, model = build(logs); pools = model["pools"]
state = {}; lastpos = {}
for l in logs:
    t0 = l["topics"][0]; d = words(l["data"])
    if t0 == T["init"]: state[h2i(l["topics"][1])] = {"tick": sgn(d[4]), "inRangeMod": False, "anyMod": False}
    elif t0 == T["swap"]: state[h2i(l["topics"][1])] = {"tick": sgn(d[4]), "inRangeMod": False, "anyMod": False}
    elif t0 == T["mod"]:
        pid = h2i(l["topics"][1]); tl, tu, dl, salt = sgn(d[0]), sgn(d[1]), sgn(d[2]), d[3]; s = state[pid]
        if dl != 0:
            s["anyMod"] = True
            if tl <= s["tick"] < tu: s["inRangeMod"] = True
        lastpos[(pid, h2i(l["topics"][2]), tl, tu, salt)] = dl
V = json.load(open("../hyperevm.work/out/taint-versions.json"))["versions"]
live = [v for v in V if v["live"] and int(v["value"], 16)]
th_slot0 = {int(v["kind"][1], 16): v["class"] for v in live if v["kind"][0] == "slot0"}
mine_conf = {pid for pid, s in state.items() if s["inRangeMod"]}
their_conf = {p for p, c in th_slot0.items() if c == "log"}
res = {"slot0": {"pools": len(state), "mineConfirmed": len(mine_conf), "theirsConfirmed": len(their_conf), "onlyMine": len(mine_conf - their_conf), "onlyTheirs": len(their_conf - mine_conf)}}
res["slot0"]["onlyMineExamples"] = [hex(p) for p in sorted(mine_conf - their_conf)[:5]]; res["slot0"]["onlyTheirsExamples"] = [hex(p) for p in sorted(their_conf - mine_conf)[:5]]
th_pos = {}
for v in live:
    if v["kind"][0] == "position.liquidity": th_pos[(int(v["kind"][1], 16), int(v["kind"][2], 16))] = v["class"]
mine_pos = set(); allpos = 0
for (pid, o, tl, tu, salt), L in model["positions"].items():
    if L == 0: continue
    allpos += 1
    key = int.from_bytes(keccak(o.to_bytes(20, "big") + (tl % (1 << 24)).to_bytes(3, "big") + (tu % (1 << 24)).to_bytes(3, "big") + w(salt)), "big")
    if lastpos[(pid, o, tl, tu, salt)] == 0: mine_pos.add((pid, key))
their_pos = {k for k, c in th_pos.items() if c == "log"}
res["positionLiquidity"] = {"live": allpos, "theirLive": len(th_pos), "mineLastEventIsPoke": len(mine_pos), "theirsConfirmed": len(their_pos), "onlyMine": len(mine_pos - their_pos), "onlyTheirs": len(their_pos - mine_pos)}
json.dump(res, open("out/numer_check.json", "w"), indent=1); print(json.dumps(res, indent=1))
