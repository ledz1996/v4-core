"""For each block with an XAMP or AMPL transfer at the PoolManager: all receipts, receipts root rebuilt, header hash recomputed,
hash compared across operators, and the transaction with its sender and logs written out.
usage: receipts.py <scripts dir> <raw dir> <name> <block,block,...>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]; name = sys.argv[3]; blocks = [int(x) for x in sys.argv[4].split(",")]
res = []
for n in blocks:
    hs = {}
    for ep in ("publicnode", "tenderly", "drpc"):
        try:
            h = rpc(ep, "eth_getBlockByNumber", [hex(n), False]); hh, extra = header_hash(h)
            assert "0x" + hh.hex() == h["hash"], "header hash does not recompute"
            hs[ep] = h
        except Exception as e: print("header", ep, n, "FAILED", str(e)[:200])
    assert len(hs) >= 2 and len({h["hash"] for h in hs.values()}) == 1
    h = list(hs.values())[0]
    rc = None
    for ep in ("publicnode", "tenderly", "drpc", "blast"):
        try:
            rc = rpc(ep, "eth_getBlockReceipts", [hex(n)], timeout=120); src = ep; break
        except Exception as e: print("receipts", ep, n, "REFUSED", str(e)[:200])
    root = receipts_root(rc)
    ok = "0x" + root.hex() == h["receiptsRoot"]
    assert ok, (n, "receipts root mismatch")
    assert len(rc) == len(h["transactions"]) and all(r["blockHash"] == h["hash"] for r in rc)
    json.dump({"header": h, "receipts": rc}, open(f"{out}/block_{n}.json", "w"))
    res.append({"number": n, "hash": h["hash"], "receiptsRoot": h["receiptsRoot"], "rebuiltFrom": len(rc), "receiptsFrom": src, "headerOperators": list(hs), "rootMatches": ok})
    print(n, h["hash"], "receipts", len(rc), "root rebuilt equals header", ok, "headers from", list(hs))
json.dump(res, open(f"{out}/receipt_roots_{name}.json", "w"), indent=1)
