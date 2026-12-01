import json, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from lib import rpc
d = json.load(open("raw/avalanche_atomic_blocks.json")); out = []
for f in d["found"]:
    b = bytes.fromhex(f["blockExtraData"][2:]); p = 0
    def take(n):
        global p
        x = b[p:p+n]; p += n; return x
    rec = {"block": f["number"], "codec": take(2).hex(), "txCount": int.from_bytes(take(4), "big"), "typeID": int.from_bytes(take(4), "big")}
    rec["networkID"] = int.from_bytes(take(4), "big"); rec["blockchainID"] = take(32).hex(); rec["otherChain"] = take(32).hex()
    if rec["typeID"] == 0:
        rec["kind"] = "import"; n = int.from_bytes(take(4), "big"); rec["inputs"] = []
        for _ in range(n):
            txid = take(32).hex(); idx = int.from_bytes(take(4), "big"); asset = take(32).hex(); typ = int.from_bytes(take(4), "big"); amt = int.from_bytes(take(8), "big"); ns = int.from_bytes(take(4), "big"); take(4*ns)
            rec["inputs"].append({"utxoTx": txid, "index": idx, "assetID": asset, "inputType": typ, "amount_nAVAX": amt})
        n = int.from_bytes(take(4), "big"); rec["outs"] = []
        for _ in range(n):
            rec["outs"].append({"address": "0x" + take(20).hex(), "amount_nAVAX": int.from_bytes(take(8), "big"), "assetID": take(32).hex()})
    else:
        rec["kind"] = "export"
    out.append(rec)
url = sys.argv[1]
for rec in out:
    if rec["kind"] != "import": continue
    N = rec["block"]
    blk = rpc(url, "eth_getBlockByNumber", [hex(N), True])["result"]
    rec["evmTxs"] = [{"from": t["from"], "to": t["to"], "value": t["value"]} for t in blk["transactions"]]
    for o in rec["outs"]:
        a = o["address"]
        o["codeLen"] = (len(rpc(url, "eth_getCode", [a, hex(N)]).get("result", "0x")) - 2) // 2
        o["balanceBefore"] = rpc(url, "eth_getBalance", [a, hex(N-1)]); o["balanceAfter"] = rpc(url, "eth_getBalance", [a, hex(N)])
        o["nonceBefore"] = rpc(url, "eth_getTransactionCount", [a, hex(N-1)]); o["nonceAfter"] = rpc(url, "eth_getTransactionCount", [a, hex(N)])
json.dump(out, open("raw/avalanche_atomic_decoded.json", "w"), indent=1); print(json.dumps(out, indent=1)[:5000])
