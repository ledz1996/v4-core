"""Base fee of one chain from headers. Takes the 64 headers that end at the block raw/anchor_<chainId>.json ties to the
rollup, recomputes every hash, checks the parentHash chain up to the anchored hash, and prices 58,000 and 94,000 gas.
Also reads the 64 newest headers (endpoint only), the minimum base fee slot of the ArbOS L2 pricing state by storage
proof where the state is served, and the L1 part of gas in the receipts of the anchored block (endpoint only).
Output raw/basefee_<chainId>.json. Run: python3 -I scripts/basefee.py <chainId>"""
import sys, os, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
ARBOS = "0xa4b05fffffffffffffffffffffffffffffffffff"
PROOF_EP = {42161: "https://api.zan.top/arb-one"}
def slot(off, sub):
    k = off.to_bytes(32, "big"); return "0x" + (keccak(sub + k[:31])[:31] + k[31:]).hex()
def stats(fees):
    med = int(statistics.median(fees))
    return {"minWei": min(fees), "medianWei": med, "maxWei": max(fees),
            "cost58000GasWei": {"atMin": 58000 * min(fees), "atMedian": 58000 * med, "atMax": 58000 * max(fees)},
            "cost94000GasWei": {"atMin": 94000 * min(fees), "atMedian": 94000 * med, "atMax": 94000 * max(fees)},
            "below1e12Wei": {"58000atMin": 58000 * min(fees) < 10**12, "94000atMin": 94000 * min(fees) < 10**12}}
def window(u, top, n=64, expect_hash=None):
    hs = rpc_batch(u, [("eth_getBlockByNumber", [hex(top - i), False]) for i in range(n)])
    for h in hs: assert header_hash(h) == h["hash"]
    for i in range(n - 1): assert hs[i]["parentHash"] == hs[i + 1]["hash"], "chain broken"
    if expect_hash: assert hs[0]["hash"] == expect_hash
    fees = [int(h["baseFeePerGas"], 16) for h in hs]
    r = stats(fees); r.update({"from": top - n + 1, "to": top, "topHash": hs[0]["hash"], "headers": n, "hashesRecomputed": True, "chainedByParentHash": True,
                               "secondsSpanned": int(hs[0]["timestamp"], 16) - int(hs[-1]["timestamp"], 16), "atTopWei": fees[0]})
    return r
def main(cid):
    u = EP[cid][0]; an = json.load(open(os.path.join(W, "raw", f"anchor_{cid}.json")))["l2"]; out = {"chainId": cid, "endpoint": u}
    out["anchoredWindow"] = window(u, an["number"], 64, an["hash"])
    head = int(rpc(u, "eth_blockNumber", []), 16) - 2
    out["recentWindowEndpointOnly"] = window(u, head, 64)
    fh = rpc_try(u, "eth_feeHistory", [hex(1024), "latest", []])
    if "ok" in fh:
        f = [int(x, 16) for x in fh["ok"]["baseFeePerGas"]]; out["feeHistory1024EndpointOnly"] = {"oldestBlock": int(fh["ok"]["oldestBlock"], 16), **stats(f)}
    else: out["feeHistory1024EndpointOnly"] = fh["err"][:200]
    # minimum base fee by storage proof
    st = json.load(open(os.path.join(W, "raw", f"state_{cid}.json")))["block"]
    if not st["tiedToRollup"]:  # the endpoint drops state after about 100 blocks: take a fresh block and its header
        hh = rpc(u, "eth_getBlockByNumber", [hex(head - 10), False]); assert header_hash(hh) == hh["hash"]
        st = {"number": head - 10, "stateRoot": hh["stateRoot"], "tiedToRollup": False}
    sub = keccak(b"" + bytes([1])); slots = {"baseFeeWei": slot(2, sub), "minBaseFeeWei": slot(3, sub), "speedLimitPerSecond": slot(0, sub)}
    p = rpc(PROOF_EP.get(cid, u), "eth_getProof", [ARBOS, list(slots.values()), hex(st["number"])]); acc = verify_account(st["stateRoot"], ARBOS, p)
    vals = {k: verify_storage(acc["storageRoot"], s, sp) for (k, s), sp in zip(slots.items(), p["storageProof"])}
    out["l2PricingByProof"] = {"block": st["number"], "tiedToRollup": st["tiedToRollup"], **vals,
                               "cost58000GasAtMinBaseFeeWei": 58000 * vals["minBaseFeeWei"], "cost94000GasAtMinBaseFeeWei": 94000 * vals["minBaseFeeWei"]}
    # L1 part of gas in receipts of the anchored block
    rc = rpc_try(u, "eth_getBlockReceipts", [hex(an["number"])])
    if "ok" in rc and rc["ok"]:
        rows = [{"type": r.get("type"), "gasUsed": int(r["gasUsed"], 16), "gasUsedForL1": int(r.get("gasUsedForL1", "0x0"), 16),
                 "effectiveGasPrice": int(r.get("effectiveGasPrice", "0x0"), 16)} for r in rc["ok"]]
        out["receiptsAnchoredBlockEndpointOnly"] = rows[:12]
    else: out["receiptsAnchoredBlockEndpointOnly"] = str(rc)[:200]
    save(f"basefee_{cid}.json", out); print(json.dumps(out, indent=1))
main(int(sys.argv[1]))
