"""Endpoint capability probe run before any replication: build string, whether eth_getProof for the PoolManager
verifies against the header's own stateRoot at 0, 5, 200 and 100000 blocks back, whether call traces are served.
The endpoint lists are in the saved output out/probe_endpoints.json (keys). usage: probe_endpoints.py <chain> <url> [...]"""
import sys, json
from vlib import rpc, hx, account_from_proof
PM = {137: "0x67366782805870060151383f4bbff9dab53e5cd6", 56: "0x28e2ea090877bf75740558f6bfb36a5ffee9e9df", 43114: "0x06380c0e0912312b5150364b9dc4542ba0dbbc85"}
cid = int(sys.argv[1])
for u in sys.argv[2:]:
    r = {}
    try: r["cv"] = rpc(u, "web3_clientVersion", [], timeout=8, retries=0)
    except Exception as e: r["cv"] = "ERR " + str(e)[:80]
    try: bn = int(rpc(u, "eth_blockNumber", [], timeout=8, retries=0), 16); r["bn"] = bn
    except Exception as e: r["bn"] = "ERR " + str(e)[:80]; print(cid, u, json.dumps(r)); continue
    for back in (0, 5, 200, 100000):
        try:
            h = rpc(u, "eth_getBlockByNumber", [hex(bn - back), False], timeout=10, retries=0)
            res = rpc(u, "eth_getProof", [PM[cid], ["0x0"], hex(bn - back)], timeout=10, retries=0)
            try: r["proof-%d" % back] = "ok" if account_from_proof(hx(h["stateRoot"]), hx(PM[cid]), res["accountProof"]) else "absent"
            except Exception as e: r["proof-%d" % back] = "BAD " + str(e)[:50]
        except Exception as e: r["proof-%d" % back] = "ERR " + str(e)[:70]
    try: rpc(u, "debug_traceBlockByNumber", [hex(bn - 3), {"tracer": "callTracer"}], timeout=10, retries=0); r["trace"] = "ok"
    except Exception as e: r["trace"] = "ERR " + str(e)[:60]
    print(cid, u, json.dumps(r))
