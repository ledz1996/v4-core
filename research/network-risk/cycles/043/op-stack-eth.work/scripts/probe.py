"""Probe each endpoint: finalized header, header hash recomputed, batch support, eth_getProof at finalized, state override support."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
out = {}
for cid, c in CHAINS.items():
    for url in c["rpc"]:
        r = {}
        try:
            r["chainId"] = int(rpc(url, "eth_chainId", []), 16)
            try: r["client"] = rpc(url, "web3_clientVersion", [])
            except Exception as e: r["client"] = "ERR " + str(e)[:80]
            fb = rpc(url, "eth_getBlockByNumber", ["finalized", False])
            r["finalized"] = int(fb["number"], 16); r["finalizedHash"] = fb["hash"]
            r["hashRecomputed"] = b2h(header_hash(fb)) == fb["hash"]
            r["headerKeys"] = sorted(k for k in fb.keys() if k not in ("transactions", "uncles", "withdrawals"))
            try:
                p = rpc(url, "eth_getProof", [c["pm"], [], fb["number"]])
                a = verify_account(h2b(fb["stateRoot"]), c["pm"], p)
                r["proofAtFinalized"] = "ok balance %d" % a["balance"]
            except Exception as e: r["proofAtFinalized"] = "ERR " + str(e)[:120]
            try:
                b = rpc_batch(url, [("eth_getCode", ["0x4200000000000000000000000000000000000006", fb["number"]]), ("eth_chainId", [])])
                r["batch"] = "ok" if "result" in b[0] else str(b[0])[:100]
            except Exception as e: r["batch"] = "ERR " + str(e)[:120]
            try:
                x = rpc(url, "eth_getBalance", [c["pm"], fb["number"]])
                y = rpc(url, "eth_call", [{"to": "0xca11bde05977b3631167028862be2a173976ca11", "data": "0x4d2301cc" + c["pm"][2:].rjust(64, "0")}, fb["number"], {c["pm"]: {"balance": "0x1"}}])
                r["override"] = "ok" if int(y, 16) == 1 else f"ignored ({y})"
                r["pmBalance"] = int(x, 16)
            except Exception as e: r["override"] = "ERR " + str(e)[:120]
        except Exception as e:
            r["error"] = str(e)[:200]
        out.setdefault(str(cid), {})[url] = r
        print(cid, url, json.dumps({k: v for k, v in r.items() if k != "headerKeys"}))
    hk = [v.get("headerKeys") for v in out[str(cid)].values() if v.get("headerKeys")]
    print("  header keys:", hk[0] if hk else None)
out["refusals"] = REFUSALS
save("probe.json", out)
