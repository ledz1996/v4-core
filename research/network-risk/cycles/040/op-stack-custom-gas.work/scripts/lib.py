"""Shared helpers for cycle 40, unit op-stack-custom-gas. Standard library only.
keccak comes from tools/opdiff/evm.py; every header hash that matches the hash a node reports is an outside test of it."""
import json, ssl, sys, time, urllib.request, os
sys.path.insert(0, "/home/user/v4-core/research/network-risk/tools/opdiff")
from evm import keccak

CTX = ssl.create_default_context()
def post(url, body, timeout=60):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return json.load(r)

def rpc(url, method, params, tries=6, accept_null=True):
    last = None
    for t in range(tries):
        try:
            d = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if "error" in d:
                last = d["error"]
                msg = json.dumps(last)
                if "no state found" in msg or "limit" in msg.lower() or "internal" in msg.lower() or "timeout" in msg.lower():
                    time.sleep(0.6 * (t + 1)); continue
                raise RuntimeError(f"{method}: {msg[:300]}")
            if d.get("result") is None and not accept_null:
                last = "null"; time.sleep(0.5 * (t + 1)); continue
            return d["result"]
        except RuntimeError: raise
        except Exception as e:
            last = repr(e); time.sleep(0.8 * (t + 1))
    raise RuntimeError(f"{method} failed after {tries} tries: {last}")

def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def h(b): return "0x" + b.hex()

def lenb(n): return n.to_bytes(8, "big").lstrip(b"\0")
def rlp(x):
    if isinstance(x, int): x = lenb(x)
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return (bytes([0x80 + len(x)]) if len(x) < 56 else bytes([0xb7 + len(lenb(len(x)))]) + lenb(len(x))) + x
    body = b"".join(rlp(i) for i in x)
    return (bytes([0xc0 + len(body)]) if len(body) < 56 else bytes([0xf7 + len(lenb(len(body)))]) + lenb(len(body))) + body

def q(s): return int(s, 16)

def header_hash(hd):
    """keccak(rlp(header)) from the JSON fields, in the order of the Ethereum header up to Prague (requestsHash)."""
    f = [hx(hd["parentHash"]), hx(hd["sha3Uncles"]), hx(hd["miner"]), hx(hd["stateRoot"]), hx(hd["transactionsRoot"]),
         hx(hd["receiptsRoot"]), hx(hd["logsBloom"]), q(hd["difficulty"]), q(hd["number"]), q(hd["gasLimit"]), q(hd["gasUsed"]),
         q(hd["timestamp"]), hx(hd["extraData"]), hx(hd["mixHash"]), hx(hd["nonce"])]
    if "baseFeePerGas" in hd and hd["baseFeePerGas"] is not None: f.append(q(hd["baseFeePerGas"]))
    if hd.get("withdrawalsRoot") is not None: f.append(hx(hd["withdrawalsRoot"]))
    if hd.get("blobGasUsed") is not None: f += [q(hd["blobGasUsed"]), q(hd["excessBlobGas"])]
    if hd.get("parentBeaconBlockRoot") is not None: f.append(hx(hd["parentBeaconBlockRoot"]))
    if hd.get("requestsHash") is not None: f.append(hx(hd["requestsHash"]))
    return keccak(rlp(f))

# ---- trie writer (independent of anchor.py's proof walker: builds a root from key/value pairs) ----
def _hp(nib, leaf):
    flag = 2 if leaf else 0
    if len(nib) % 2: nib = [flag + 1] + nib
    else: nib = [flag, 0] + nib
    return bytes(a << 4 | b for a, b in zip(nib[0::2], nib[1::2]))
def _nibs(b): return [n for x in b for n in (x >> 4, x & 15)]
def _node(items):
    """items: list of (nibble list, value bytes), distinct keys. Returns the node as an RLP structure (python list) or b''."""
    if not items: return b""
    if len(items) == 1:
        k, v = items[0]; return [_hp(k, True), v]
    # common prefix
    p = 0
    first = items[0][0]
    while all(len(k) > p and k[p] == first[p] for k, _ in items) and p < len(first): p += 1
    if p:
        child = _node([(k[p:], v) for k, v in items])
        return [_hp(first[:p], False), _ref(child)]
    branch = [b""] * 17
    for n in range(16):
        sub = [(k[1:], v) for k, v in items if k and k[0] == n]
        if sub: branch[n] = _ref(_node(sub))
    for k, v in items:
        if not k: branch[16] = v
    return branch
def _ref(node):
    enc = rlp(node)
    return node if len(enc) < 32 else keccak(enc)
def trie_root(pairs):
    """pairs: list of (key bytes, value bytes); keys used as given (not hashed), as in transaction and receipt tries."""
    node = _node([(_nibs(k), v) for k, v in pairs])
    return keccak(rlp(node))
def index_trie_root(values):
    return trie_root([(rlp(i), v) for i, v in enumerate(values)])
