"""Read-only eth_call helper with the SrcProbe runtime in a state override.  No keys, modest rate."""
import json, os, time, urllib.request, ssl

HERE = os.path.dirname(os.path.abspath(__file__))
SM = os.path.join(HERE, "..", "..", "surface-map", "results")
CODE = open(os.path.join(SM, "SrcProbe.runtime.hex")).read().strip()
if not CODE.startswith("0x"):
    CODE = "0x" + CODE
SEL = json.load(open(os.path.join(SM, "SrcProbe.methodIdentifiers.json")))
ADDR = "0x00000000000000000000000000000000b0b0cafe"
NETS = {n["name"]: n for n in json.load(open(os.path.join(HERE, "..", "..", "..", "..", "state", "networks.json")))["networks"]}
# networks whose engine is not a Go interpreter (engine-map engines.json)
IN_SCOPE = ["Ethereum", "Optimism", "Base", "Unichain", "Zora", "Worldchain", "Ink", "Soneium", "Celo", "X Layer",
            "Monad", "MegaETH", "Tempo", "Arc", "HyperEVM"]
_ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or "/root/.ccr/ca-bundle.crt") \
    if os.path.exists("/root/.ccr/ca-bundle.crt") else ssl.create_default_context()


def enc_arg(t, v):
    if t == "bool":
        return "%064x" % (1 if v else 0)
    if t.startswith("int"):
        return "%064x" % (v & ((1 << 256) - 1))
    if t.startswith("uint") or t == "address" or t == "bytes32":
        return "%064x" % v
    raise ValueError(t)


def calldata(sig, args):
    types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
    return "0x" + SEL[sig] + "".join(enc_arg(t, v) for t, v in zip(types, args))


def post(url, payload, timeout=40):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"content-type": "application/json", "user-agent": "curl/8.5.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx if url.startswith("https") else None) as r:
        return json.loads(r.read().decode())


def call_obj(i, data, gas=None):
    tx = {"to": ADDR, "data": data}
    if gas:
        tx["gas"] = hex(gas)
    return {"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [tx, "latest", {ADDR: {"code": CODE}}]}


def norm(resp):
    """-> ('ok', hex) | ('revert', sel|None) | ('error', msg)"""
    if "result" in resp:
        return ("ok", resp["result"])
    e = resp.get("error", {})
    d = e.get("data")
    if isinstance(d, dict):
        d = d.get("data") or d.get("result")
    msg = str(e.get("message", ""))
    if isinstance(d, str) and d.startswith("0x"):
        return ("revert", int(d[2:10], 16) if len(d) >= 10 else None)
    if "revert" in msg.lower():
        return ("revert", None)
    return ("error", json.dumps(e)[:300])


def run_cases(url, cases, batch=8, pause=0.35, gas=None, retries=2):
    """cases: list of (sig, args). Returns list of normalised results (same order)."""
    out = [None] * len(cases)
    i = 0
    use_batch = batch > 1
    notes = []
    while i < len(cases):
        chunk = cases[i:i + (batch if use_batch else 1)]
        objs = [call_obj(i + k, calldata(sig, args), gas) for k, (sig, args) in enumerate(chunk)]
        for attempt in range(retries + 1):
            try:
                resp = post(url, objs if use_batch else objs[0])
                if use_batch and not isinstance(resp, list):
                    # endpoint refuses batches: fall back to single calls
                    use_batch = False
                    resp = None
                break
            except Exception as ex:  # noqa
                resp = ex
                if "413" in repr(ex) and use_batch and batch > 1:
                    # the endpoint limits the request body (each call carries the 27 KB override): smaller batches
                    batch = max(1, batch // 2)
                    use_batch = batch > 1
                    notes.append("HTTP 413 at batch size %d: reduced to %d" % (len(objs), batch))
                    resp = None
                    break
                time.sleep(1.5 * (attempt + 1))
        if resp is None:
            continue
        if isinstance(resp, Exception):
            for k in range(len(chunk)):
                out[i + k] = ("error", repr(resp)[:200])
        elif use_batch:
            byid = {r.get("id"): r for r in resp}
            for k in range(len(chunk)):
                out[i + k] = norm(byid.get(i + k, {"error": {"message": "missing in batch"}}))
        else:
            out[i] = norm(resp)
        i += len(chunk)
        time.sleep(pause)
    if notes:
        print("   note:", "; ".join(sorted(set(notes))), flush=True)
    return out


if __name__ == "__main__":
    import sys
    sig = "mulDiv(uint256,uint256,uint256)"
    args = [2 ** 96, 3 * 2 ** 96, 2 ** 100]
    for name in (sys.argv[1:] or IN_SCOPE):
        url = NETS[name]["rpc"]
        try:
            r = post(url, call_obj(1, calldata(sig, args)))
            print(name, norm(r))
        except Exception as ex:
            print(name, "EXC", repr(ex)[:200])
        time.sleep(0.3)
