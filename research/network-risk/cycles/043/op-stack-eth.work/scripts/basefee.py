"""Base fee from 64 headers that chain by parentHash to the L2 block whose output root is claimed on Ethereum, the cost of
58,000 and 94,000 gas at that fee, the last 1,024 base fees by eth_feeHistory, and the L1 data fee and operator fee fields
of the receipts in the anchored block.
usage: python3 -I scripts/basefee.py <chainId> <endpoint-index>"""
import sys, os, json, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
cid = int(sys.argv[1]); url = CHAINS[cid]["rpc"][int(sys.argv[2])]
an = load(f"anchor_{cid}_0.json"); top = an["l2Block"]
hs = []
want = an["l2Hash"]
for n in range(top, top - 64, -1):
    time.sleep(0.12)
    h = rpc(url, "eth_getBlockByNumber", [hex(n), False])
    assert b2h(header_hash(h)) == h["hash"] == want, f"chain break at {n}"
    want = h["parentHash"]
    hs.append({"number": n, "hash": h["hash"], "baseFeePerGas": int(h["baseFeePerGas"], 16), "gasUsed": int(h["gasUsed"], 16), "gasLimit": int(h["gasLimit"], 16), "timestamp": int(h["timestamp"], 16)})
bf = [x["baseFeePerGas"] for x in hs]
def cost(f): return {"58000": 58000 * f, "94000": 94000 * f}
out = {"chainId": cid, "url": url, "headers": f"{top-63} to {top}", "chainedTo": an["l2Hash"], "l1Claim": an["game"]["rootClaim"],
       "minWei": min(bf), "medianWei": int(statistics.median(bf)), "maxWei": max(bf), "atAnchorWei": bf[0],
       "cost58000GasWei": 58000 * bf[0], "cost94000GasWei": 94000 * bf[0],
       "cost58000GasRangeWei": [58000 * min(bf), 58000 * max(bf)], "cost94000GasRangeWei": [94000 * min(bf), 94000 * max(bf)],
       "blockTimeSeconds": (hs[0]["timestamp"] - hs[-1]["timestamp"]) / 63, "gasLimit": hs[0]["gasLimit"], "rows": hs}
try:
    fh = rpc(url, "eth_feeHistory", [hex(1024), "latest", []])
    f = [int(x, 16) for x in fh["baseFeePerGas"]]
    out["feeHistory1025GradeD"] = {"oldestBlock": int(fh["oldestBlock"], 16), "minWei": min(f), "medianWei": int(statistics.median(f)), "maxWei": max(f),
                                   "cost58000GasRangeWei": [58000 * min(f), 58000 * max(f)], "cost94000GasRangeWei": [94000 * min(f), 94000 * max(f)]}
except Exception as e:
    out["feeHistory1025GradeD"] = {"error": str(e)[:160]}
try:
    rc = rpc(url, "eth_getBlockReceipts", [hex(top)])
    rows = [r for r in rc if r.get("type") != "0x7e"]
    l1 = sorted(int(r.get("l1Fee", "0x0"), 16) for r in rows)
    tot = sorted(int(r.get("l1Fee", "0x0"), 16) + int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16) for r in rows)
    eff = sorted(int(r["effectiveGasPrice"], 16) for r in rows)
    r0 = rows[0] if rows else {}
    out["receiptsAtAnchorGradeD"] = {"userTransactions": len(rows), "l1FeeMinWei": l1[0] if l1 else None, "l1FeeMedianWei": l1[len(l1) // 2] if l1 else None,
                                     "l1FeeMaxWei": l1[-1] if l1 else None, "effectiveGasPriceMinWei": eff[0] if eff else None,
                                     "effectiveGasPriceMedianWei": eff[len(eff) // 2] if eff else None,
                                     "operatorFeeScalar": r0.get("operatorFeeScalar"), "operatorFeeConstant": r0.get("operatorFeeConstant"),
                                     "extraReceiptKeys": sorted(k for k in r0 if k.startswith(("l1", "operator", "da")))}
except Exception as e:
    out["receiptsAtAnchorGradeD"] = {"error": str(e)[:160]}
save(f"basefee_{cid}.json", out)
print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
