"""Shared helpers for cycle 40 arbitrum-family. Standard library only; keccak from tools/opdiff/evm.py."""
import json, os, ssl, sys, time, urllib.request, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "../../../../../tools/opdiff")))
from evm import keccak
RAW = os.path.normpath(os.path.join(HERE, "../../raw"))
OUT = os.path.normpath(os.path.join(HERE, "../../out"))
CTX = ssl.create_default_context()

def rpc(url, method, params, timeout=60, tries=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for t in range(tries):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                d = json.load(r)
            if "error" in d:
                last = RuntimeError(f"{method}: {d['error']}")
                msg = json.dumps(d["error"]).lower()
                if "rate" in msg or "limit" in msg or "busy" in msg: time.sleep(1.5 * (t + 1)); continue
                raise last
            return d["result"]
        except RuntimeError: raise
        except Exception as e:
            last = e; time.sleep(1.0 * (t + 1))
    raise last

def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def sel(sig): return "0x" + keccak(sig.encode()).hex()[:8]
def call(url, to, data, block="latest"): return rpc(url, "eth_call", [{"to": to, "data": data}, block])
def save(name, obj):
    p = os.path.join(RAW, name)
    with open(p, "w") as f: json.dump(obj, f, indent=1, sort_keys=True)
    return p
def sha256file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

# RLP
def _lenb(n): return n.to_bytes(8, "big").lstrip(b"\0")
def rlp(x):
    if isinstance(x, int): x = _lenb(x)
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return (bytes([0x80 + len(x)]) if len(x) < 56 else bytes([0xb7 + len(_lenb(len(x)))]) + _lenb(len(x))) + x
    body = b"".join(rlp(i) for i in x)
    return (bytes([0xc0 + len(body)]) if len(body) < 56 else bytes([0xf7 + len(_lenb(len(body)))]) + _lenb(len(body))) + body

def q(h): return int(h, 16)

def header_rlp(h):
    """RLP of a block header from the JSON an RPC node serves, with the optional fields in fork order."""
    f = [hx(h["parentHash"]), hx(h["sha3Uncles"]), hx(h["miner"]), hx(h["stateRoot"]), hx(h["transactionsRoot"]),
         hx(h["receiptsRoot"]), hx(h["logsBloom"]), q(h["difficulty"]), q(h["number"]), q(h["gasLimit"]), q(h["gasUsed"]),
         q(h["timestamp"]), hx(h["extraData"]), hx(h["mixHash"]), hx(h["nonce"])]
    if "baseFeePerGas" in h and h["baseFeePerGas"] is not None:
        f.append(q(h["baseFeePerGas"]))
        if h.get("withdrawalsRoot") is not None:
            f.append(hx(h["withdrawalsRoot"]))
            if h.get("blobGasUsed") is not None:
                f += [q(h["blobGasUsed"]), q(h["excessBlobGas"])]
                if h.get("parentBeaconBlockRoot") is not None:
                    f.append(hx(h["parentBeaconBlockRoot"]))
                    if h.get("requestsHash") is not None: f.append(hx(h["requestsHash"]))
    return rlp(f)

def header_hash(h): return "0x" + keccak(header_rlp(h)).hex()

def rpc_any(urls, method, params, **kw):
    """Try providers in order; returns (result, url that answered)."""
    last = None
    for u in urls:
        try:
            r = rpc(u, method, params, tries=2, **kw)
            if r is None: last = RuntimeError(u + " returned null"); continue
            return r, u
        except Exception as e: last = e
    raise last

def rpc_batch(url, calls, timeout=90, tries=5, chunk=50):
    """calls: list of (method, params). Returns results in order; raises on any error after retries."""
    out = []
    for a in range(0, len(calls), chunk):
        part = calls[a:a + chunk]; last = None
        for t in range(tries):
            try:
                body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(part)]).encode()
                req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
                with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r: d = json.load(r)
                if not isinstance(d, list): raise RuntimeError(str(d)[:200])
                d.sort(key=lambda x: x["id"])
                if any("error" in x for x in d): raise RuntimeError(str([x["error"] for x in d if "error" in x][:1])[:200])
                out += [x["result"] for x in d]; last = None; break
            except Exception as e:
                last = e; time.sleep(1.5 * (t + 1))
        if last: raise last
    return out
