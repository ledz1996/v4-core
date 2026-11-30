"""Measure the harness of this cycle on Ethereum mainnet, where every root is fixed by consensus and served by providers
that run different clients: header hash from RLP, receipts root from receipts, and planted faults."""
import sys, copy; from lib import *; from mpt import *
A = "https://ethereum-rpc.publicnode.com"; B = "https://eth.drpc.org"
res = {"blocks": [], "planted": {"tried": 0, "caught": 0, "kinds": {}}}
fin = int(rpc(A, "eth_getBlockByNumber", ["finalized", False])["number"], 16)
for n in range(fin - 5, fin + 1):
    h = rpc(A, "eth_getBlockByNumber", [hex(n), False]); h2 = rpc(B, "eth_getBlockByNumber", [hex(n), False])
    rc = rpc(A, "eth_getBlockReceipts", [hex(n)])
    row = {"n": n, "hash": h["hash"], "hashOK": header_hash(h) == h["hash"], "second": h2["hash"] == h["hash"],
           "receipts": len(rc), "types": sorted(set(r.get("type") for r in rc)), "rootOK": receipts_root(rc) == h["receiptsRoot"]}
    res["blocks"].append(row); print(row)
    # planted faults on this block
    def plant(kind, mut):
        r2 = copy.deepcopy(rc); mut(r2); bad = receipts_root(r2) != h["receiptsRoot"]
        res["planted"]["tried"] += 1; res["planted"]["caught"] += bad; res["planted"]["kinds"].setdefault(kind, [0, 0])
        res["planted"]["kinds"][kind][0] += 1; res["planted"]["kinds"][kind][1] += bad
    if rc:
        k = len(rc) // 2
        plant("status flipped", lambda r: r[k].__setitem__("status", "0x0" if r[k]["status"] == "0x1" else "0x1"))
        plant("cumulative gas plus one", lambda r: r[k].__setitem__("cumulativeGasUsed", hex(q(r[k]["cumulativeGasUsed"]) + 1)))
        plant("two receipts swapped", lambda r: r.__setitem__(slice(0, 2), [r[1], r[0]]))
        plant("last receipt dropped", lambda r: r.pop())
        li = [i for i, x in enumerate(rc) if x["logs"]]
        if li:
            j = li[len(li) // 2]
            def f(r):
                d = r[j]["logs"][0]["data"]; r[j]["logs"][0]["data"] = d[:-1] + ("0" if d[-1] != "0" else "1") if len(d) > 2 else "0x01"
            plant("one log data nibble changed", f)
            plant("one log topic bit changed", lambda r: r[j]["logs"][0]["topics"].__setitem__(0, r[j]["logs"][0]["topics"][0][:-1] + ("0" if r[j]["logs"][0]["topics"][0][-1] != "0" else "1")) if r[j]["logs"][0]["topics"] else r[j]["logs"].pop())
            plant("log emitter last nibble changed", lambda r: r[j]["logs"][0].__setitem__("address", r[j]["logs"][0]["address"][:-1] + ("0" if r[j]["logs"][0]["address"][-1] != "0" else "1")))
    hh = copy.deepcopy(h); hh["stateRoot"] = hh["stateRoot"][:-1] + ("0" if hh["stateRoot"][-1] != "0" else "1")
    res["planted"]["tried"] += 1; res["planted"]["caught"] += header_hash(hh) != h["hash"]
    res["planted"]["kinds"].setdefault("state root nibble changed in header", [0, 0]); res["planted"]["kinds"]["state root nibble changed in header"][0] += 1
    res["planted"]["kinds"]["state root nibble changed in header"][1] += header_hash(hh) != h["hash"]
save("selfcheck-ethereum.json", res); print(res["planted"])
