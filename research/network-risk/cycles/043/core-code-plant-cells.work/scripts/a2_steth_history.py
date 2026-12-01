"""A2, network half, Ethereum: every TokenRebased log of stETH from <fromBlock> to the head, with the share rate before
and after each report (postTotalEther/postTotalShares against preTotalEther/preTotalShares). Counts the reports that
lowered the rate, which is a fall of every stETH balance with no transfer. eth_getLogs answers from one endpoint,
grade D on their own; the report of block 26528062 is the one rebuilt against its receipts root in a2_steth.py.
Usage: python3 -I scripts/a2_steth_history.py <fromBlock> <outfile>"""
import json, sys, urllib.request, sha3, time
from fractions import Fraction
RPCS = ["https://gateway.tenderly.co/public/mainnet", "https://rpc.mevblocker.io"]
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
T = "0x" + sha3.keccak_256(b"TokenRebased(uint256,uint256,uint256,uint256,uint256,uint256,uint256)").hexdigest()
def rpc(url, m, p):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
    d = json.loads(urllib.request.urlopen(req, timeout=60).read())
    if "error" in d: raise RuntimeError(json.dumps(d["error"])[:200])
    return d["result"]
lo = int(sys.argv[1]); head = int(rpc(RPCS[0], "eth_blockNumber", []), 16)
logs = []; step = 50000; cur = lo; errors = 0; ui = 0
while cur <= head:
    hi = min(cur + step - 1, head)
    try:
        ls = rpc(RPCS[ui % len(RPCS)], "eth_getLogs", [{"address": STETH, "topics": [T], "fromBlock": hex(cur), "toBlock": hex(hi)}])
        logs += ls; cur = hi + 1
    except Exception as e:
        errors += 1; ui += 1
        if errors % 6 == 0 and step > 10000: step = 10000
        if errors > 1500: break
        time.sleep(0.5)
rows = []; down = []
for l in logs:
    d = bytes.fromhex(l["data"][2:]); w = [int.from_bytes(d[i:i+32], "big") for i in range(0, len(d), 32)]
    pre = Fraction(w[2], w[1]); post = Fraction(w[4], w[3])
    row = {"block": int(l["blockNumber"], 16), "tx": l["transactionHash"], "preRate": float(pre), "postRate": float(post), "changePpm": float((post / pre - 1) * 10**6)}
    rows.append(row)
    if post < pre: down.append(row)
out = {"from": lo, "to": head, "scannedTo": cur - 1, "reports": len(rows), "reportsThatLoweredTheShareRate": len(down), "lowered": down,
       "smallestChangePpm": min((r["changePpm"] for r in rows), default=None), "largestChangePpm": max((r["changePpm"] for r in rows), default=None), "errors": errors, "rows": rows}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
