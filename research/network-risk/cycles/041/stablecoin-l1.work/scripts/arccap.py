"""Live capture of eth_getProof answers for the Arc PoolManager at the head (cycle 41, stablecoin-l1).
The three providers that serve the method serve it for the newest block only, so the watch set must be asked blind.
Each answer is tied to a block afterwards through its root: keccak of the first account proof node is the state root.
Trie nodes repeat from answer to answer, so they are stored once (nodes.jsonl: one node hex per line) and each answer
keeps line numbers; reassemble() rebuilds the exact eth_getProof result. The sha256 of every raw response body is kept.
usage: arccap.py <watchset.json> <minutes> <outdir> [maxkeys]"""
import json, sys, time, os, hashlib, gzip, urllib.request, ssl
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from arcrpc import *
import arcrpc
_ctx = ssl.create_default_context()
def raw_post(url, payload, timeout=30):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json", "user-agent": "curl/8", "accept-encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
        raw = r.read()
        if r.headers.get("content-encoding") == "gzip": raw = gzip.decompress(raw)
    return raw
def select(ws, maxkeys):
    keys = [k for k, v in ws["keys"].items() if v in ("owner", "protocolFeeController", "claim", "protocolFeesAccrued")]
    return keys  # pool keys are added by the caller in priority order
def main(wsp, minutes, outdir, maxkeys):
    ws = json.load(open(wsp)); os.makedirs(outdir, exist_ok=True)
    keys = ws["order"][:maxkeys]
    json.dump({"keys": keys, "watchset": wsp, "t": time.time()}, open(os.path.join(outdir, "keys.json"), "w"))
    seen = {}; nf = open(os.path.join(outdir, "nodes.jsonl"), "a"); af = open(os.path.join(outdir, "answers.jsonl"), "a")
    def nid(nodehex):
        if nodehex not in seen: seen[nodehex] = len(seen); nf.write(nodehex + "\n")
        return seen[nodehex]
    provs = [DRPC, PUBLICNODE]; end = time.time() + minutes * 60; i = 0; n = 0; last_root = None
    while time.time() < end:
        u = provs[i % len(provs)]; i += 1; t0 = time.time()
        try:
            raw = raw_post(u, {"jsonrpc": "2.0", "id": 1, "method": "eth_getProof", "params": [PM, keys, "latest"]})
            t1 = time.time(); d = json.loads(raw)
            if "error" in d: raise RuntimeError(str(d["error"])[:150])
            r = d["result"]
            root = keccak(bytes.fromhex(r["accountProof"][0][2:])).hex()
            rec = {"n": n, "provider": u, "tReq": round(t0, 3), "tResp": round(t1, 3), "bodySha256": hashlib.sha256(raw).hexdigest(), "bodyLen": len(raw), "stateRoot": "0x" + root,
                   "address": r["address"], "balance": r["balance"], "nonce": r["nonce"], "codeHash": r["codeHash"], "storageHash": r["storageHash"],
                   "accountProof": [nid(x) for x in r["accountProof"]],
                   "storage": [[sp["key"], sp["value"], [nid(x) for x in sp["proof"]]] for sp in r["storageProof"]]}
            af.write(json.dumps(rec) + "\n"); af.flush(); nf.flush(); n += 1
            print(json.dumps({"n": rec["n"], "provider": u.split("/")[2], "secs": round(t1 - t0, 2), "root": root[:12], "storageHash": r["storageHash"][:14], "changed": r["storageHash"] != last_root, "mb": round(len(raw) / 1e6, 1)}), flush=True)
            last_root = r["storageHash"]
        except Exception as e:
            print(json.dumps({"error": str(e)[:200], "provider": u}), flush=True); time.sleep(1.0)
        dt = time.time() - t0
        if dt < 0.5: time.sleep(0.5 - dt)
if __name__ == "__main__": main(sys.argv[1], float(sys.argv[2]), sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1800)
