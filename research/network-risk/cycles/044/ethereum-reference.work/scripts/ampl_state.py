"""AMPL at the PoolManager, proven: token balance at chosen blocks, ERC-6909 claims of AMPL, and what the pools record as owed.
The layout used for the PoolManager (claims at slot 4, protocol fees at slot 1, pools at slot 6) is checked by the values the proofs return.
usage: ampl_state.py <scripts dir> <raw dir>"""
import sys, json
from decimal import Decimal, getcontext
sys.path.insert(0, sys.argv[1])
from lib import *
getcontext().prec = 90
out = sys.argv[2]
A = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"; PM = "0x000000000004444c5dc75cb358380d2e3de08a90"; POSM = "bd216513d74c8cf14cf4747e6aaa6420ff64ee9e"
pad = lambda a: bytes(12) + h2b(a)
u = lambda n: n.to_bytes(32, "big")
bal_slot = "0x" + keccak(pad(PM) + u(158)).hex()
def hdr(n):
    hs = {}
    for ep in ("publicnode", "tenderly", "drpc"):
        try:
            h = rpc(ep, "eth_getBlockByNumber", [hex(n), False]); hh, _ = header_hash(h); assert "0x" + hh.hex() == h["hash"]; hs[ep] = h
        except Exception as e: print("header", ep, n, "FAILED", str(e)[:150])
    assert len(hs) >= 2 and len({h["hash"] for h in hs.values()}) == 1
    return list(hs.values())[0], list(hs)
def proof(addr, keys, n):
    last = None
    for ep in ("mevblocker", "blast"):
        try: return ep, rpc(ep, "eth_getProof", [addr, keys, hex(n)], timeout=90)
        except Exception as e: last = e
    raise last
def proven(addr, keys, n, h):
    vals = {}; eps = []
    for i in range(0, len(keys), 40):
        ep, p = proof(addr, keys[i:i+40], n); eps.append(ep)
        v = verify_proof(h2b(h["stateRoot"]), h2b(addr), p["accountProof"]); acc = rlp_decode(v)
        assert acc[2] == h2b(p["storageHash"])
        for s in p["storageProof"]:
            sv = verify_proof(acc[2], int(s["key"], 16).to_bytes(32, "big"), s["proof"])
            val = int.from_bytes(rlp_decode(sv), "big") if sv is not None else 0
            assert val == int(s["value"], 16); vals[int(s["key"], 16)] = val
    return vals, sorted(set(eps))
res = {"token": [], "claims": {}, "pools": []}
fin = rpc("publicnode", "eth_getBlockByNumber", ["finalized", False]); F = int(fin["number"], 16)
# 1. token balance of the PoolManager at block boundaries
for n in (21814546, 21814547, 21834443, 21834444, 21877359, 21877360, 21883651, 21883652, 22027660, 22027661, F):
    h, ops = hdr(n)
    v, eps = proven(A, [hex(156), hex(157), bal_slot], n, h)
    row = {"number": n, "hash": h["hash"], "headerOperators": ops, "proofFrom": eps, "totalSupply": v[156], "gonsPerFragment": str(v[157]), "balanceOfPoolManager": v[int(bal_slot, 16)] // v[157]}
    res["token"].append(row); print("AMPL", n, "supply", row["totalSupply"], "PM balance", row["balanceOfPoolManager"])
# 2. claims of AMPL (id = address as uint256) and protocol fees accrued
AID = int(A, 16)
holders = {"hub 0x000000dceb71f3107909b1b748424349bfde5493": "0x000000dceb71f3107909b1b748424349bfde5493", "hook 0x0010d0d5db05933fa0d9f7038d365e1541a41888": "0x0010d0d5db05933fa0d9f7038d365e1541a41888", "0xd2407b7fb7ad35454019766e636c2ce0e1b9c2ea": "0xd2407b7fb7ad35454019766e636c2ce0e1b9c2ea"}
ckey = {k: int.from_bytes(keccak(u(AID) + keccak(pad(a) + u(4))), "big") for k, a in holders.items()}
fee_key = int.from_bytes(keccak(pad(A) + u(1)), "big")
for n in (21834443, 21877359, 21883652, F):
    h, ops = hdr(n)
    v, eps = proven(PM, [hex(k) for k in ckey.values()] + [hex(fee_key)], n, h)
    res["claims"][str(n)] = {"hash": h["hash"], "balances": {k: v[ckey[k]] for k in holders}, "protocolFeesAccruedAMPL": v[fee_key], "proofFrom": eps}
    print("claims", n, res["claims"][str(n)]["balances"], "protocol fees", v[fee_key])
# 3. pools and positions at the finalized block
pools = json.load(open(out + "/ampl_pools.json"))
h, ops = hdr(F)
def sqrt_at(t): return (Decimal("1.0001") ** (Decimal(t) / 2)) * (1 << 96)
keys = []; plan = []
for p in pools:
    base = int.from_bytes(keccak(h2b(p["id"]) + u(6)), "big")
    keys += [base, base + 3]; pk = []
    for q in p["positions"]:
        s24 = lambda t: (t & 0xffffff).to_bytes(3, "big")
        poskey = keccak(h2b(q["sender"]) + s24(q["tickLower"]) + s24(q["tickUpper"]) + h2b(q["salt"]))
        slot = int.from_bytes(keccak(poskey + u(base + 6)), "big"); keys.append(slot); pk.append(slot)
    plan.append((p, base, pk))
v, eps = proven(PM, [hex(k) for k in keys], F, h)
total_owed = Decimal(0)
for p, base, pk in plan:
    s0 = v[base]; sqrtP = s0 & ((1 << 160) - 1); tick = (s0 >> 160) & 0xffffff; tick = tick - (1 << 24) if tick >> 23 else tick
    row = {"id": p["id"], "currency0": p["currency0"], "currency1": p["currency1"], "fee": p["fee"], "hooks": p["hooks"], "sqrtPriceX96": str(sqrtP), "tick": tick, "liquidityInRange": v[base + 3], "positions": []}
    for q, slot in zip(p["positions"], pk):
        L = v[slot]
        assert L == q["liquidity"], ("position liquidity from logs differs from proven storage", p["id"], q, L)
        if L == 0: continue
        a, b = sqrt_at(q["tickLower"]), sqrt_at(q["tickUpper"]); sp = min(max(Decimal(sqrtP), a), b)
        amt0 = Decimal(L) * (1 << 96) * (b - sp) / (b * sp); amt1 = Decimal(L) * (sp - a) / (1 << 96)
        ampl = amt0 if p["tokenSide"] == 0 else amt1
        total_owed += ampl
        row["positions"].append({"tickLower": q["tickLower"], "tickUpper": q["tickUpper"], "tokenId": int(q["salt"], 16), "liquidity": L, "amplRecordedBaseUnits": int(ampl), "otherCurrencyBaseUnits": int(amt1 if p["tokenSide"] == 0 else amt0)})
    if row["positions"] or v[base + 3]:
        res["pools"].append(row); print("pool", p["id"][:12], "tick", tick, "L", v[base + 3], [(x["tokenId"], x["amplRecordedBaseUnits"]) for x in row["positions"]])
res["finalized"] = {"number": F, "hash": h["hash"], "headerOperators": ops, "proofFrom": eps}
res["amplRecordedInPositionsBaseUnits"] = int(total_owed)
print("AMPL recorded in live positions (principal only, base units)", int(total_owed))
json.dump(res, open(out + "/ampl_state.json", "w"), indent=1)
