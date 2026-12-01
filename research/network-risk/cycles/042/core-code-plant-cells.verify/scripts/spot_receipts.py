#!/usr/bin/env python3
"""Spot checks of three mined transactions the network units cite. Read-only RPC. Usage: spot_receipts.py OUTDIR"""
import json, sys, urllib.request, os
out = sys.argv[1]
def rpc(url, method, params):
    req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"content-type": "application/json", "user-agent": "curl/8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
        return d.get("result") if "result" in d else {"rpcError": d.get("error")}
    except Exception as e:
        return {"fetchError": str(e)[:200]}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
cases = [
 ("celo", ["https://celo.drpc.org", "https://forno.celo.org"], "0xf25fad637d6b0be67b4f67f62faa2b93f231efef2a8dd0178e1c36777d4350b0",
  "0x288dc841a52fca2707c6947b3a777c5e56cd87bc", "0x471ece3750da237f93b8e339c536989b8978a438"),
 ("arc", ["https://rpc.mainnet.arc.io"], "0xdf63f17e05ed4c907a802e74915a66a10252ee9ea0a5b732c6976f5d09508534",
  "0x8366a39cc670b4001a1121b8f6a443a643e40951", "0x3600000000000000000000000000000000000000"),
 ("polygon", ["https://polygon.drpc.org", "https://polygon-bor-rpc.publicnode.com"], "0x0cb86fb84a96c654a27afee984b8a7316ede28fe816525933587065a21615140",
  "0x67366782805870060151383f4bbff9dab53e5cd6", "0x0000000000000000000000000000000000001010"),
]
res = []
for name, urls, tx, pm, face in cases:
    for url in urls:
        r = rpc(url, "eth_getTransactionReceipt", [tx])
        row = {"chain": name, "rpc": url, "tx": tx}
        if not isinstance(r, dict) or "logs" not in r:
            row["refusedOrMissing"] = r
            res.append(row); print(row); continue
        json.dump(r, open(os.path.join(out, "receipt_%s_%s.json" % (name, url.split("//")[1].split("/")[0])), "w"))
        bn = int(r["blockNumber"], 16)
        row.update(block=bn, status=r["status"])
        t = rpc(url, "eth_getTransactionByHash", [tx])
        row["txValue"] = int(t["value"], 16) if isinstance(t, dict) and "value" in t else None
        facelogs = [l for l in r["logs"] if l["address"].lower() == face]
        row["faceLogs"] = len(facelogs)
        toPm = [int(l["data"][2:66], 16) for l in facelogs if l["topics"][0] == TRANSFER and len(l["topics"]) > 2 and l["topics"][2][-40:] == pm[2:]]
        row["faceTransfersToManager"] = toPm
        b0 = rpc(url, "eth_getBalance", [pm, hex(bn - 1)]); b1 = rpc(url, "eth_getBalance", [pm, hex(bn)])
        if isinstance(b0, str) and isinstance(b1, str):
            row["managerNativeBefore"] = int(b0, 16); row["managerNativeAfter"] = int(b1, 16); row["nativeChange"] = int(b1, 16) - int(b0, 16)
        else:
            row["balanceQuery"] = [b0, b1]
        res.append(row); print(row)
json.dump(res, open(os.path.join(out, "spot_receipts.json"), "w"), indent=1)
