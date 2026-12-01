"""Helpers for the cycle 44 ethereum-reference unit: JSON-RPC over curl, RLP, keccak, trie root, proof check."""
import json, subprocess, sys, time, os
import sha3
def keccak(b): return sha3.keccak_256(b).digest()
EP = {
 "tenderly": "https://gateway.tenderly.co/public/mainnet",
 "tenderly2": "https://mainnet.gateway.tenderly.co",
 "publicnode": "https://ethereum-rpc.publicnode.com",
 "drpc": "https://eth.drpc.org",
 "mevblocker": "https://rpc.mevblocker.io",
 "blast": "https://eth-mainnet.public.blastapi.io",
 "flashbots": "https://rpc.flashbots.net",
 "blockrazor": "https://eth.blockrazor.xyz",
}
def rpc(ep, method, params, timeout=60, retries=3):
    url = EP.get(ep, ep)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    last = None
    for i in range(retries):
        p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json", "--data", body, url], capture_output=True)
        try:
            d = json.loads(p.stdout)
        except Exception:
            last = {"notJson": p.stdout[:300].decode("latin1")}; time.sleep(1.5); continue
        if isinstance(d, dict) and "result" in d and d["result"] is not None: return d["result"]
        last = d
        msg = json.dumps(d).lower()
        if "rate" in msg or "limit" in msg or "timeout" in msg: time.sleep(2.5); continue
        break
    raise RuntimeError(f"{ep} {method}: {json.dumps(last)[:400]}")
def h2b(h):
    h = h[2:] if h.startswith("0x") else h
    if len(h) % 2: h = "0" + h
    return bytes.fromhex(h)
def q2b(h):
    """quantity hex to minimal big-endian bytes"""
    n = int(h, 16)
    return n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
def rlp(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    out = b"".join(rlp(i) for i in x)
    return _len(len(out), 0xc0) + out
def _len(n, off):
    if n < 56: return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(b)]) + b
def rlp_decode(b):
    item, rest = _dec(b); assert rest == b""; return item
def _dec(b):
    p = b[0]
    if p < 0x80: return b[:1], b[1:]
    if p < 0xb8: n = p - 0x80; return b[1:1+n], b[1+n:]
    if p < 0xc0:
        ll = p - 0xb7; n = int.from_bytes(b[1:1+ll], "big"); return b[1+ll:1+ll+n], b[1+ll+n:]
    if p < 0xf8: n = p - 0xc0; body, rest = b[1:1+n], b[1+n:]
    else:
        ll = p - 0xf7; n = int.from_bytes(b[1:1+ll], "big"); body, rest = b[1+ll:1+ll+n], b[1+ll+n:]
    items = []
    while body:
        it, body = _dec(body); items.append(it)
    return items, rest
# ---- trie root (for receipts and transactions) ----
def _nib(b):
    o = []
    for x in b: o += [x >> 4, x & 15]
    return o
def _hp(nibs, leaf):
    f = 2 if leaf else 0
    if len(nibs) % 2: nibs = [f + 1] + nibs
    else: nibs = [f, 0] + nibs
    return bytes(nibs[i] * 16 + nibs[i+1] for i in range(0, len(nibs), 2))
def _node(items, depth):
    """items: list of (nibbles, value) sharing first depth nibbles. returns the node as python structure"""
    if not items: return b""
    if len(items) == 1:
        k, v = items[0]; return [_hp(k[depth:], True), v]
    # common prefix
    first = items[0][0]; cp = len(first)
    for k, _ in items[1:]:
        i = depth
        while i < min(cp, len(k)) and k[i] == first[i]: i += 1
        cp = min(cp, i)
    if cp > depth:
        return [_hp(first[depth:cp], False), _ref(_node(items, cp))]
    br = [b""] * 17
    for n in range(16):
        sub = [(k, v) for k, v in items if len(k) > depth and k[depth] == n]
        if sub: br[n] = _ref(_node(sub, depth + 1))
    for k, v in items:
        if len(k) == depth: br[16] = v
    return br
def _ref(node):
    if node == b"": return b""
    enc = rlp(node)
    return node if len(enc) < 32 else keccak(enc)
def trie_root(pairs):
    items = sorted((_nib(k), v) for k, v in pairs)
    node = _node(items, 0)
    return keccak(rlp(node))
def receipt_bytes(r):
    status = r.get("status")
    post = b"\x01" if status == "0x1" else b"" if status is not None else h2b(r["root"])
    logs = [[h2b(l["address"]), [h2b(t) for t in l["topics"]], h2b(l["data"])] for l in r["logs"]]
    body = rlp([post, q2b(r["cumulativeGasUsed"]), h2b(r["logsBloom"]), logs])
    t = int(r.get("type", "0x0"), 16)
    return body if t == 0 else bytes([t]) + body
def receipts_root(receipts):
    return trie_root([(rlp(q2b(hex(i))), receipt_bytes(r)) for i, r in enumerate(receipts)])
HDR = ["parentHash","sha3Uncles","miner","stateRoot","transactionsRoot","receiptsRoot","logsBloom","difficulty","number","gasLimit","gasUsed","timestamp","extraData","mixHash","nonce"]
def header_hash(h):
    f = []
    for k in HDR:
        v = h[k]
        f.append(q2b(v) if k in ("difficulty","number","gasLimit","gasUsed","timestamp") else h2b(v))
    for k, kind in (("baseFeePerGas","q"),("withdrawalsRoot","b"),("blobGasUsed","q"),("excessBlobGas","q"),("parentBeaconBlockRoot","b"),("requestsHash","b")):
        if k in h and h[k] is not None: f.append(q2b(h[k]) if kind == "q" else h2b(h[k]))
        else: break
    known = set(HDR) | {"baseFeePerGas","withdrawalsRoot","blobGasUsed","excessBlobGas","parentBeaconBlockRoot","requestsHash","hash","size","totalDifficulty","transactions","uncles","withdrawals"}
    extra = [k for k in h if k not in known]
    return keccak(rlp(f)), extra
# ---- proof check ----
def verify_proof(root, key, proof):
    """walk an MPT proof (list of hex nodes) for keccak(key). returns value bytes or None (absent)"""
    nibs = _nib(keccak(key)); want = root; i = 0
    for n, ph in enumerate(proof):
        raw = h2b(ph)
        if len(raw) >= 32 or n == 0: assert keccak(raw) == want, f"node {n} hash mismatch"
        node = rlp_decode(raw)
        while True:
            if len(node) == 17:
                if i == len(nibs): return node[16]
                nxt = node[nibs[i]]; i += 1
            else:
                path = _nib(node[0]); leaf = path[0] & 2; path = path[1:] if path[0] & 1 else path[2:]
                if nibs[i:i+len(path)] != path: return None
                i += len(path)
                if leaf: assert i == len(nibs); return node[1]
                nxt = node[1]
            if nxt == b"": return None
            if isinstance(nxt, list): node = nxt; continue
            want = nxt; break
    raise AssertionError("proof ended early")
