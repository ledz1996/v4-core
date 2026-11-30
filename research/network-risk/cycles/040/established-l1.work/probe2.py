import json, sys, urllib.request, ssl, time
from probe import rpc, t, PM
cid = int(sys.argv[1]); urls = sys.argv[2:]
for u in urls:
    h = t(lambda: rpc(u, "eth_blockNumber", []))
    print(u, h, flush=True)
    if not (isinstance(h, str) and h.startswith("0x")): continue
    n = int(h, 16)
    for back in (0, 1, 2, 8, 32, 64, 120, 127, 128, 129, 200, 256, 512, 1024, 4096, 20000, 90000, 1000000):
        r = t(lambda: rpc(u, "eth_getProof", [PM[cid], ["0x0"], hex(n - back)]))
        print("  back", back, ("ok " + r["storageHash"][:14] + " nodes %d" % len(r["accountProof"] or [])) if isinstance(r, dict) else r, flush=True)
        time.sleep(0.4)
    for m, p in (("debug_traceBlockByNumber", [hex(n - 3), {"tracer": "prestateTracer"}]), ("debug_traceBlockByNumber", [hex(n - 3), {"tracer": "callTracer"}]), ("trace_block", [hex(n-3)]), ("eth_getBlockReceipts", [hex(n-3)])):
        r = t(lambda: rpc(u, m, p, 40)); print("  ", m, p[-1] if isinstance(p[-1], dict) else "", str(r)[:100], flush=True); time.sleep(0.4)
