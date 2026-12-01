"""One call each: which endpoints serve eth_getProof, how far back, and which tracers."""
import json, sys, os
sys.path.insert(0, os.path.dirname(__file__)); from rpc import rpc1
EP = {99901: ["https://rpc.elysium.kinetiq.xyz"],
      4217: ["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz", "https://tempo-mainnet.drpc.org", "https://tempo.drpc.org"]}
PM = {99901: "0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1", 4217: "0x33620f62c5b9b2086dd6b62f4a297a9f30347029"}
out = {}
for cid, urls in EP.items():
    for u in urls:
        r = {}
        def t(name, m, p):
            try: x = rpc1(u, m, p, 40); r[name] = "ok" if x is not None else "null"
            except Exception as e: r[name] = "err " + str(e)[:200]
            return r[name]
        try: r["clientVersion"] = rpc1(u, "web3_clientVersion", [])
        except Exception as e: r["clientVersion"] = "err " + str(e)[:100]
        head = int(rpc1(u, "eth_blockNumber", []), 16); r["head"] = head
        for back in (1, 64, 128, 1000, 10000, 100000, 1000000):
            t(f"getProof_back_{back}", "eth_getProof", [PM[cid], ["0x0"], hex(head - back)])
        t("traceTx_call", "debug_traceBlockByNumber", [hex(head - 5), {"tracer": "callTracer"}])
        t("traceTx_prestate", "debug_traceBlockByNumber", [hex(head - 5), {"tracer": "prestateTracer"}])
        t("traceTx_prestateDiff", "debug_traceBlockByNumber", [hex(head - 5), {"tracer": "prestateTracer", "tracerConfig": {"diffMode": True}}])
        t("trace_block", "trace_block", [hex(head - 5)])
        t("getBlockReceipts", "eth_getBlockReceipts", [hex(head - 5)])
        t("getRawBlock", "debug_getRawBlock", [hex(head - 5)])
        t("getRawReceipts", "debug_getRawReceipts", [hex(head - 5)])
        try: r["clientVersionAfter"] = rpc1(u, "web3_clientVersion", [])
        except Exception as e: r["clientVersionAfter"] = "err"
        out[u] = r; print(u, json.dumps(r), flush=True)
json.dump(out, open(os.path.join(os.path.dirname(__file__), "..", "out", "probe.json"), "w"), indent=1)
