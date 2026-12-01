"""RLP, trie walk, header hash and receipts root. Taken from this unit's cycle 43 script a2_steth.py."""
import os, sha3
def k(b): return sha3.keccak_256(b).digest()
# ---- rlp and trie ----
def enc(x):
    if isinstance(x, list):
        b = b"".join(enc(i) for i in x)
        if len(b) < 56: return bytes([0xc0 + len(b)]) + b
        L = len(b).to_bytes((len(b).bit_length() + 7) // 8, "big"); return bytes([0xf7 + len(L)]) + L + b
    if len(x) == 1 and x[0] < 0x80: return x
    if len(x) < 56: return bytes([0x80 + len(x)]) + x
    L = len(x).to_bytes((len(x).bit_length() + 7) // 8, "big"); return bytes([0xb7 + len(L)]) + L + x
def dec(b, i=0):
    x = b[i]
    if x < 0x80: return b[i:i+1], i+1
    if x < 0xb8: l = x-0x80; return b[i+1:i+1+l], i+1+l
    if x < 0xc0: ll = x-0xb7; l = int.from_bytes(b[i+1:i+1+ll], "big"); return b[i+1+ll:i+1+ll+l], i+1+ll+l
    if x < 0xf8: l = x-0xc0; s = i+1
    else: ll = x-0xf7; l = int.from_bytes(b[i+1:i+1+ll], "big"); s = i+1+ll
    out = []; j = s
    while j < s+l:
        v, j = dec(b, j); out.append(v)
    return out, s+l
def nib(b): return [n for x in b for n in (x >> 4, x & 15)]
def walk(root, key, proof):
    """value at keccak(key) in the trie with this root, None if the proof shows absence"""
    path = nib(k(key)); want = root; pi = 0
    for raw in proof:
        nb = bytes.fromhex(raw[2:])
        if len(nb) >= 32: assert k(nb) == want, "node hash mismatch"
        node, _ = dec(nb)
        if len(node) == 17:
            want = node[path[pi]]; pi += 1
            if want == b"": return None
        else:
            h = nib(node[0]); seg = h[1:] if h[0] & 1 else h[2:]
            if path[pi:pi+len(seg)] != seg: return None
            pi += len(seg)
            if h[0] & 2: return node[1]
            want = node[1]
    raise Exception("proof ended early")
I = lambda h: (lambda v: v.to_bytes((v.bit_length() + 7) // 8, "big"))(int(h, 16))
H = lambda h: bytes.fromhex(h[2:])
def header_hash(h):
    f = [H(h["parentHash"]), H(h["sha3Uncles"]), H(h["miner"]), H(h["stateRoot"]), H(h["transactionsRoot"]), H(h["receiptsRoot"]), H(h["logsBloom"]),
         I(h["difficulty"]), I(h["number"]), I(h["gasLimit"]), I(h["gasUsed"]), I(h["timestamp"]), H(h["extraData"]), H(h["mixHash"]), H(h["nonce"])]
    for name, kind in (("baseFeePerGas", I), ("withdrawalsRoot", H), ("blobGasUsed", I), ("excessBlobGas", I), ("parentBeaconBlockRoot", H), ("requestsHash", H)):
        if name in h and h[name] is not None: f.append(kind(h[name]))
    return "0x" + k(enc(f)).hex()
def rec(r):
    st = I(r["status"]) if "status" in r else H(r["root"])
    body = enc([st, I(r["cumulativeGasUsed"]), H(r["logsBloom"]), [[H(l["address"]), [H(t) for t in l["topics"]], H(l["data"])] for l in r["logs"]]])
    t = int(r.get("type", "0x0"), 16)
    return body if t == 0 else bytes([t]) + body
def hp(ns, leaf):
    f = 2 if leaf else 0
    ns = ([f + 1] + ns) if len(ns) % 2 else ([f, 0] + ns)
    return bytes(ns[i] * 16 + ns[i + 1] for i in range(0, len(ns), 2))
def ref(node):
    e = enc(node); return node if len(e) < 32 else k(e)
def build(items):
    if len(items) == 1:
        kk, v = items[0]; return [hp(kk, True), v]
    pre = os.path.commonprefix([kk for kk, _ in items])
    if pre: return [hp(pre, False), ref(build([(kk[len(pre):], v) for kk, v in items]))]
    br = [b""] * 17
    for i in range(16):
        sub = [(kk[1:], v) for kk, v in items if kk and kk[0] == i]
        if sub: br[i] = ref(build(sub))
    for kk, v in items:
        if not kk: br[16] = v
    return br
def receipts_root(rs):
    items = [(nib(enc(I(hex(i)) if i else b"")), rec(r)) for i, r in enumerate(rs)]
    return "0x" + k(enc(build(items))).hex()
