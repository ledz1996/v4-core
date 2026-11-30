"""Do the two Celo client builds behind forno.celo.org serve the same receipts for the blocks of the fee currency
transactions? One JSON-RPC batch carries web3_clientVersion together with the data calls, so the build that answered is
known. Compared: block hash, consensus encoding of every receipt (so logs, status, cumulative gas, baseFee field), and the
receipts root recomputed from each answer. Usage: twoclients.py <out.json> <block> ..."""
import sys, json, time; sys.path.insert(0, "scripts")
from lib import *
import segment as S
U = "https://forno.celo.org"
out = {"endpoint": U, "blocks": []}
for N in [int(x) for x in sys.argv[2:]]:
    seen = {}
    for attempt in range(60):
        body = [{"jsonrpc": "2.0", "id": 0, "method": "web3_clientVersion", "params": []}, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBlockByNumber", "params": [hex(N), False]},
                {"jsonrpc": "2.0", "id": 2, "method": "eth_getBlockReceipts", "params": [hex(N)]}, {"jsonrpc": "2.0", "id": 3, "method": "web3_clientVersion", "params": []}]
        try: d = post(U, body)
        except Exception as e: time.sleep(1); continue
        d = {x["id"]: x.get("result") for x in d}
        if not d.get(1) or not d.get(2) or d.get(0) != d.get(3): continue
        fam = "geth" if d[0].startswith("Geth") else "reth"
        if fam not in seen:
            enc = [S.enc_receipt(r) for r in d[2]]
            seen[fam] = {"client": d[0], "hash": d[1]["hash"], "headerHashRecomputed": h(header_hash(d[1])) == d[1]["hash"], "receipts": len(enc), "receiptsRootRecomputed": h(index_trie_root(enc)), "headerReceiptsRoot": d[1]["receiptsRoot"],
                         "encSha": h(keccak(b"".join(enc))), "cip64": sum(1 for r in d[2] if r["type"] == "0x7b")}
        if len(seen) == 2: break
    row = {"block": N, "attempts": attempt + 1, "answers": seen}
    if len(seen) == 2:
        a, b = seen["geth"], seen["reth"]
        row["agree"] = a["hash"] == b["hash"] and a["encSha"] == b["encSha"] and a["receiptsRootRecomputed"] == b["receiptsRootRecomputed"] == a["headerReceiptsRoot"]
    out["blocks"].append(row); print(N, row.get("agree"), {k: (v["client"][:40], v["cip64"]) for k, v in seen.items()}, "attempts", attempt + 1)
    json.dump(out, open(sys.argv[1], "w"), indent=1)
