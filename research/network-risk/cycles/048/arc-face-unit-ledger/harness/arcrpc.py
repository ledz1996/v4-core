"""Read-only JSON-RPC helper for Arc (cycle 48, arc-face-unit-ledger). Logs every request/response to raw/."""
import hashlib, json, os, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)
RAW = os.path.join(WORK, "raw")
RPC = "https://rpc.mainnet.arc.io"
_id = 0


def rpc(method, params, log="rpc_5042.jsonl", pause=0.35, timeout=60, keep=True):
    global _id
    _id += 1
    body = {"jsonrpc": "2.0", "id": _id, "method": method, "params": params}
    req = urllib.request.Request(RPC, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "user-agent": "research-readonly/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ans = json.loads(r.read().decode())
    except Exception as e:  # recorded, never worked around
        ans = {"transport_error": repr(e)}
    if keep:
        logged = json.loads(json.dumps(body))
        for p in logged["params"]:
            if isinstance(p, dict) and isinstance(p.get("data"), str) and len(p["data"]) > 600:
                d = p["data"]
                p["data"] = "<%d bytes, sha256 %s>" % ((len(d) - 2) // 2, hashlib.sha256(bytes.fromhex(d[2:])).hexdigest())
            if isinstance(p, dict):
                for a, o in list(p.items()):
                    if isinstance(o, dict) and isinstance(o.get("code"), str) and len(o["code"]) > 600:
                        o["code"] = "<%d bytes, sha256 %s>" % ((len(o["code"]) - 2) // 2, hashlib.sha256(bytes.fromhex(o["code"][2:])).hexdigest())
        with open(os.path.join(RAW, log), "a") as f:
            f.write(json.dumps({"t": int(time.time()), "request": logged, "response": ans}) + "\n")
    time.sleep(pause)
    return ans


def word(v):
    return "%064x" % v


def call(to, data, block="latest", frm=None, value=None, override=None, **kw):
    c = {"to": to, "data": data}
    if frm:
        c["from"] = frm
    if value is not None:
        c["value"] = hex(value)
    p = [c, block]
    if override:
        p.append(override)
    return rpc("eth_call", p, **kw)
