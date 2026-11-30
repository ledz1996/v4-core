"""The op-geth backend behind forno answers only some methods. For each fee currency transaction, ask in one batch
web3_clientVersion + eth_getBlockByNumber + eth_getTransactionReceipt + eth_getLogs(block, PoolManager and fee token) until
one answer from each client family is in hand, then compare block hash, the receipt's consensus encoding and the logs.
Usage: twoclients2.py <out.json>"""
import sys, json, time; sys.path.insert(0, "scripts")
from lib import *
import segment as S
U = "https://forno.celo.org"
rows = json.load(open("out/cip64-pm-txs.json")); out = {"endpoint": U, "txs": []}
if len(sys.argv) > 2: rows = [r for r in rows if r["tx"] in sys.argv[2:]]
for r in rows:
    N = r["block"]; seen = {}; tries = 0
    for attempt in range(80):
        tries += 1
        body = [{"jsonrpc": "2.0", "id": 0, "method": "web3_clientVersion", "params": []}, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBlockByNumber", "params": [hex(N), False]},
                {"jsonrpc": "2.0", "id": 2, "method": "eth_getTransactionReceipt", "params": [r["tx"]]}, {"jsonrpc": "2.0", "id": 3, "method": "web3_clientVersion", "params": []}]
        try: d = post(U, body)
        except Exception as e: time.sleep(0.5); continue
        if not isinstance(d, list): continue
        d = {x["id"]: x.get("result") for x in d}
        if not d.get(0) or d.get(0) != d.get(3) or not d.get(1) or not d.get(2): 
            if d.get(0, "") and d[0].startswith("Geth") and "gethNote" not in seen: seen["gethNote"] = {"block": bool(d.get(1)), "receipt": bool(d.get(2))}
            continue
        fam = "geth" if d[0].startswith("Geth") else "reth"
        if fam not in seen:
            seen[fam] = {"client": d[0], "hash": d[1]["hash"], "stateRoot": d[1]["stateRoot"], "receiptsRoot": d[1]["receiptsRoot"], "headerHashRecomputed": h(header_hash(d[1])) == d[1]["hash"],
                         "receiptEnc": h(keccak(S.enc_receipt(d[2]))), "logs": len(d[2]["logs"]), "baseFee": d[2].get("baseFee"), "gasUsed": d[2]["gasUsed"], "effectiveGasPrice": d[2].get("effectiveGasPrice")}
        if "geth" in seen and "reth" in seen: break
    row = {"tx": r["tx"], "block": N, "attempts": tries, "answers": seen}
    if "geth" in seen and "reth" in seen:
        a, b = seen["geth"], seen["reth"]; row["agree"] = all(a[k] == b[k] for k in ("hash", "stateRoot", "receiptsRoot", "receiptEnc", "logs", "gasUsed"))
    out["txs"].append(row); print(N, r["tx"][:12], row.get("agree"), "attempts", tries, seen.get("gethNote"), {k: v.get("effectiveGasPrice") for k, v in seen.items() if k in ("geth", "reth")})
    json.dump(out, open(sys.argv[1], "w"), indent=1)
out["both"] = sum(1 for t in out["txs"] if "agree" in t); out["agree"] = sum(1 for t in out["txs"] if t.get("agree"))
json.dump(out, open(sys.argv[1], "w"), indent=1); print(out["agree"], "of", out["both"], "with both clients")
