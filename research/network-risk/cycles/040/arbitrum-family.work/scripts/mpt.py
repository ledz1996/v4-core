"""Merkle Patricia trie root from key/value pairs, and the receipts root of a block from eth_getBlockReceipts.
Written for this cycle; shares only keccak with tools/opdiff. Checked against Ethereum mainnet headers (selfcheck.py)."""
from lib import keccak, rlp, hx, q

def _hp(nib, leaf):
    flag = 2 if leaf else 0
    if len(nib) % 2: pre = [flag + 1] + nib
    else: pre = [flag, 0] + nib
    return bytes(a << 4 | b for a, b in zip(pre[0::2], pre[1::2]))

def _ref(node):
    enc = rlp(node)
    return node if len(enc) < 32 else keccak(enc)

def _build(pairs, d):
    if not pairs: return b""
    if len(pairs) == 1: return [_hp(pairs[0][0][d:], True), pairs[0][1]]
    first = pairs[0][0]; n = min(len(k) for k, _ in pairs); c = d
    while c < n and all(k[c] == first[c] for k, _ in pairs): c += 1
    if c > d: return [_hp(first[d:c], False), _ref(_build(pairs, c))]
    node = []
    for i in range(16):
        sub = [(k, v) for k, v in pairs if len(k) > d and k[d] == i]
        node.append(_ref(_build(sub, d + 1)) if sub else b"")
    val = [v for k, v in pairs if len(k) == d]
    node.append(val[0] if val else b"")
    return node

def trie_root(items):
    pairs = sorted(([n for x in k for n in (x >> 4, x & 15)], v) for k, v in items.items())
    return keccak(rlp(_build(pairs, 0)))

def receipt_bytes(r):
    status = (b"\x01" if q(r["status"]) else b"") if r.get("status") is not None else hx(r["root"])
    body = rlp([status, q(r["cumulativeGasUsed"]), hx(r["logsBloom"]),
                [[hx(l["address"]), [hx(t) for t in l["topics"]], hx(l["data"])] for l in r["logs"]]])
    t = q(r.get("type", "0x0"))
    return body if t == 0 else bytes([t]) + body

def receipts_root(receipts):
    return "0x" + trie_root({rlp(i): receipt_bytes(r) for i, r in enumerate(receipts)}).hex()
