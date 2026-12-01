"""Positions that remain in the AMPL pools of the Ethereum PoolManager and what they record in AMPL.
For each pool that has liquidity now: every ModifyLiquidity log of the pool, net liquidity per (sender, tickLower,
tickUpper, salt), the pool's current tick, and the amount of each currency a full removal of each remaining position
would compute (the standard formulas of a concentrated position, in Python integers). Compared with the AMPL the
PoolManager holds. Read-only. Usage: python3 -I ampl_positions.py <scriptsdir> <history.json> <out.json>"""
import sys, json, math
sys.path.insert(0, sys.argv[1])
from rpc import call
URL = "https://gateway.tenderly.co/public/mainnet"
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"; TOKEN = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"
STATEVIEW = "0x7ffe42c4a5deea5b0fec41c94c136cf115597227"
ML = "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec"
TINIT = "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438"
def s256(h):
    v = int(h, 16); return v - (1 << 256) if v >> 255 else v
def rpc(m, p):
    last = None
    for _ in range(4):
        r = call(URL, m, p, 120)
        if "result" in r: return r["result"]
        last = r
    raise RuntimeError(json.dumps(last)[:300])
def sqrt_at(tick): return math.sqrt(1.0001 ** tick)
hist = json.load(open(sys.argv[2]))
pad = "0x" + "0" * 24 + PM[2:]; tid = "0x" + "0" * 24 + TOKEN[2:]
bal = int(rpc("eth_call", [{"to": TOKEN, "data": "0x70a08231" + pad[2:]}, "latest"]), 16)
head = int(rpc("eth_blockNumber", []), 16)
res = {"block": head, "poolManagerAmplBalance": bal, "pools": []}
tot = 0.0
for p in hist["pools"]:
    if p["liquidityNow"] == 0: continue
    pid = p["id"]
    init = rpc("eth_getLogs", [{"address": PM, "topics": [TINIT, pid], "fromBlock": hex(21000000), "toBlock": hex(head)}])[0]
    c0 = "0x" + init["topics"][2][26:]; c1 = "0x" + init["topics"][3][26:]
    ampl_is_0 = c0 == TOKEN
    slot0 = rpc("eth_call", [{"to": STATEVIEW, "data": "0xc815641c" + pid[2:]}, "latest"])
    sqrtP = int(slot0[2:66], 16); tick = s256(slot0[66:130])
    logs = rpc("eth_getLogs", [{"address": PM, "topics": [ML, pid], "fromBlock": hex(int(init["blockNumber"], 16)), "toBlock": hex(head)}])
    pos = {}
    for l in logs:
        d = l["data"][2:]
        key = ("0x" + l["topics"][2][26:], s256(d[0:64]), s256(d[64:128]), d[192:256])
        pos[key] = pos.get(key, 0) + s256(d[128:192])
    sp = sqrtP / 2 ** 96
    rows = []
    for (sender, lo, hi, salt), liq in pos.items():
        if liq == 0: continue
        sa, sb = sqrt_at(lo), sqrt_at(hi)
        if sp <= sa: a0, a1 = liq * (sb - sa) / (sa * sb), 0.0
        elif sp >= sb: a0, a1 = 0.0, liq * (sb - sa)
        else: a0, a1 = liq * (sb - sp) / (sp * sb), liq * (sp - sa)
        ampl = a0 if ampl_is_0 else a1
        rows.append({"sender": sender, "tickLower": lo, "tickUpper": hi, "salt": "0x" + salt, "liquidity": liq, "amount0": a0, "amount1": a1, "ampl": ampl})
        tot += ampl
    rows.sort(key=lambda r: -r["ampl"])
    res["pools"].append({"id": pid, "currency0": c0, "currency1": c1, "tick": tick, "sqrtPriceX96": sqrtP, "liquidityNow": p["liquidityNow"], "modifyLiquidityLogs": len(logs), "positions": rows})
    print(pid[:14], "c0", c0, "c1", c1, "tick", tick, "positions left", len(rows), "AMPL recorded by them", sum(r["ampl"] for r in rows) / 1e9)
    for r in rows[:4]: print("    ", r["sender"][:12], r["tickLower"], r["tickUpper"], "salt", int(r["salt"], 16), "liq", r["liquidity"], "amount0", r["amount0"], "amount1", r["amount1"])
res["amplRecordedByRemainingPositions"] = tot
json.dump(res, open(sys.argv[3], "w"), indent=1)
print("AMPL the remaining positions record:", tot / 1e9, "| AMPL the PoolManager holds:", bal / 1e9, "at block", head)
