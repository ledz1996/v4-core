"""Verifier's own primitives for unit arbitrum-family, cycle 040.

Written from the specifications (FIPS 202 permutation with Keccak padding 0x01, Ethereum yellow
paper appendix B for RLP, appendix C and D for hex-prefix and the trie). Shares no code with
tools/opdiff/anchor.py or evm.py. Standard library only.
"""
import json, subprocess, sys, time

# ---------------------------------------------------------------- keccak-256
_RC = []
_r = 1
for _i in range(24):
    rc = 0
    for _j in range(7):
        if _r & 1:
            rc ^= 1 << ((1 << _j) - 1)
        _r <<= 1
        if _r & 0x100:
            _r ^= 0x171
    _RC.append(rc)
_ROT = [[0] * 5 for _ in range(5)]
_x, _y = 1, 0
for _t in range(24):
    _ROT[_x][_y] = ((_t + 1) * (_t + 2) // 2) % 64
    _x, _y = _y, (2 * _x + 3 * _y) % 5
_M = (1 << 64) - 1


def _f1600(a):
    for rnd in range(24):
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ (((c[(x + 1) % 5] << 1) | (c[(x + 1) % 5] >> 63)) & _M) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                r = _ROT[x][y]
                v = a[x][y]
                b[y][(2 * x + 3 * y) % 5] = ((v << r) | (v >> (64 - r))) & _M if r else v
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        a[0][0] ^= _RC[rnd]
    return a


def keccak(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data)
    p.append(0x01)
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            a[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        a = _f1600(a)
    out = b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
    return out


# ---------------------------------------------------------------- RLP
def rlp_enc(x) -> bytes:
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80:
            return x
        return _len(len(x), 0x80) + x
    body = b"".join(rlp_enc(i) for i in x)
    return _len(len(body), 0xc0) + body


def _len(n, base):
    if n < 56:
        return bytes([base + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([base + 55 + len(b)]) + b


def rlp_dec(b: bytes):
    item, used = _dec(b, 0)
    if used != len(b):
        raise ValueError("trailing bytes after rlp item")
    return item


def _dec(b, i):
    x = b[i]
    if x < 0x80:
        return b[i:i + 1], i + 1
    if x < 0xb8:
        n = x - 0x80
        s, e = i + 1, i + 1 + n
        if e > len(b): raise ValueError("short string")
        return b[s:e], e
    if x < 0xc0:
        ll = x - 0xb7
        n = int.from_bytes(b[i + 1:i + 1 + ll], "big")
        s = i + 1 + ll
        if s + n > len(b): raise ValueError("short string")
        return b[s:s + n], s + n
    if x < 0xf8:
        n = x - 0xc0
        s = i + 1
    else:
        ll = x - 0xf7
        n = int.from_bytes(b[i + 1:i + 1 + ll], "big")
        s = i + 1 + ll
    e = s + n
    if e > len(b): raise ValueError("short list")
    out = []
    while s < e:
        it, s = _dec(b, s)
        out.append(it)
    if s != e: raise ValueError("list overrun")
    return out, e


def nib(b):
    out = []
    for v in b:
        out.append(v >> 4); out.append(v & 15)
    return out


def hp_dec(b):
    n = nib(b)
    leaf = bool(n[0] & 2)
    return (n[1:] if n[0] & 1 else n[2:]), leaf


def hp_enc(nibs, leaf):
    flag = 2 if leaf else 0
    if len(nibs) % 2:
        n = [flag | 1] + list(nibs)
    else:
        n = [flag, 0] + list(nibs)
    return bytes((n[i] << 4) | n[i + 1] for i in range(0, len(n), 2))


# ---------------------------------------------------------------- proof walk
def walk(root: bytes, keyhash: bytes, proof):
    """Follow a Merkle Patricia proof (list of raw node bytes) from root along nibbles of keyhash.
    Returns the value bytes, or None for a proven absence. Raises ValueError if a node does not
    hash to the reference held by its parent, or if the proof ends before a decision."""
    path = nib(keyhash)
    pos = 0
    want = root            # 32 byte hash reference, or an embedded node (list)
    idx = 0
    while True:
        if isinstance(want, list):
            node = want
        else:
            if want == b"":
                return None
            if idx >= len(proof):
                raise ValueError("proof ends before the path is decided")
            raw = proof[idx]; idx += 1
            if len(want) != 32:
                raise ValueError("bad reference length")
            if keccak(raw) != want:
                raise ValueError(f"node {idx-1} does not hash to its reference")
            node = rlp_dec(raw)
        if len(node) == 17:
            if pos == len(path):
                return node[16] or None
            want = node[path[pos]]; pos += 1
            if want == b"":
                return None
            continue
        if len(node) == 2:
            p, leaf = hp_dec(node[0])
            if leaf:
                if path[pos:] == p:
                    return node[1]
                return None
            if path[pos:pos + len(p)] != p:
                return None
            pos += len(p)
            want = node[1]
            continue
        raise ValueError("node of unexpected arity")


# ---------------------------------------------------------------- trie build (for receipts/tx roots)
def trie_root(pairs):
    """pairs: dict key bytes -> value bytes. Returns the root hash of the Merkle Patricia trie."""
    items = sorted((nib(k), v) for k, v in pairs.items())
    if not items:
        return keccak(rlp_enc(b""))
    node = _build(items, 0)
    enc = rlp_enc(node)
    return keccak(enc)


def _ref(node):
    enc = rlp_enc(node)
    return node if len(enc) < 32 else keccak(enc)


def _build(items, depth):
    if len(items) == 1:
        k, v = items[0]
        return [hp_enc(k[depth:], True), v]
    # common prefix
    first, last = items[0][0], items[-1][0]
    cp = depth
    while cp < len(first) and cp < len(last) and first[cp] == last[cp]:
        cp += 1
    if cp > depth:
        child = _build(items, cp)
        return [hp_enc(first[depth:cp], False), _ref(child)]
    branch = [b""] * 17
    i = 0
    while i < len(items):
        k, v = items[i]
        if len(k) == depth:
            branch[16] = v; i += 1; continue
        n = k[depth]
        j = i
        while j < len(items) and len(items[j][0]) > depth and items[j][0][depth] == n:
            j += 1
        branch[n] = _ref(_build(items[i:j], depth + 1))
        i = j
    return branch


# ---------------------------------------------------------------- rpc through curl (proxy aware)
def rpc(url, method, params, timeout=60, tries=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    last = None
    for t in range(tries):
        p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json",
                            "--data-binary", "@-", url], input=body.encode(), capture_output=True)
        try:
            d = json.loads(p.stdout)
        except Exception:
            last = p.stdout[:200]; time.sleep(1.5 * (t + 1)); continue
        if isinstance(d, dict) and "result" in d:
            return d["result"]
        last = d
        msg = json.dumps(d)
        if "rate" in msg.lower() or "limit" in msg.lower() or "timeout" in msg.lower():
            time.sleep(2 * (t + 1)); continue
        break
    raise RuntimeError(f"{url} {method}: {last}")


def h2b(s):
    s = s[2:] if s.startswith("0x") else s
    if len(s) % 2: s = "0" + s
    return bytes.fromhex(s)


def qty(s):
    """hex quantity -> minimal big endian bytes (RLP scalar)."""
    v = int(s, 16)
    return v.to_bytes((v.bit_length() + 7) // 8, "big")


def header_rlp(h):
    """RLP of a block header from an eth_getBlockByNumber object, covering the fork fields present."""
    f = [h2b(h["parentHash"]), h2b(h["sha3Uncles"]), h2b(h["miner"]), h2b(h["stateRoot"]),
         h2b(h["transactionsRoot"]), h2b(h["receiptsRoot"]), h2b(h["logsBloom"]), qty(h["difficulty"]),
         qty(h["number"]), qty(h["gasLimit"]), qty(h["gasUsed"]), qty(h["timestamp"]), h2b(h["extraData"]),
         h2b(h["mixHash"]), h2b(h["nonce"])]
    if "baseFeePerGas" in h and h["baseFeePerGas"] is not None:
        f.append(qty(h["baseFeePerGas"]))
        if h.get("withdrawalsRoot") is not None:
            f.append(h2b(h["withdrawalsRoot"]))
            if h.get("blobGasUsed") is not None:
                f.append(qty(h["blobGasUsed"])); f.append(qty(h["excessBlobGas"]))
                if h.get("parentBeaconBlockRoot") is not None:
                    f.append(h2b(h["parentBeaconBlockRoot"]))
                    if h.get("requestsHash") is not None:
                        f.append(h2b(h["requestsHash"]))
                        if h.get("blockAccessListHash") is not None:
                            f.append(h2b(h["blockAccessListHash"]))
                            if h.get("slotNumber") is not None:
                                f.append(qty(h["slotNumber"]))
    return rlp_enc(f)


def prove_storage(url, addr, slots, block_hex, state_root: bytes):
    """eth_getProof, verified here. Returns ({slot: int value}, account fields)."""
    pr = rpc(url, "eth_getProof", [addr, ["0x%064x" % s for s in slots], block_hex])
    acct = walk(state_root, keccak(h2b(addr)), [h2b(x) for x in pr["accountProof"]])
    if acct is None:
        raise ValueError("account proven absent")
    nonce, bal, sroot, chash = rlp_dec(acct)[:4]
    out = {}
    for sp in pr["storageProof"]:
        k = int(sp["key"], 16)
        v = walk(sroot, keccak(k.to_bytes(32, "big")), [h2b(x) for x in sp["proof"]])
        val = int.from_bytes(rlp_dec(v), "big") if v is not None else 0
        if val != int(sp["value"], 16):
            raise ValueError(f"slot {k:x}: proven {val:x} differs from stated {sp['value']}")
        out[k] = val
    return out, {"nonce": int.from_bytes(nonce, "big"), "balance": int.from_bytes(bal, "big"),
                 "storageRoot": sroot.hex(), "codeHash": chash.hex()}


if __name__ == "__main__":
    # self test: known vectors, and a second keccak implementation (pysha3 package) on random input
    assert keccak(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    assert keccak(rlp_enc(b"")).hex() == "56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
    assert trie_root({}).hex() == "56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
    import os
    try:
        import sha3
        for n in (0, 1, 135, 136, 137, 271, 272, 273, 1000, 5000):
            d = os.urandom(n)
            assert sha3.keccak_256(d).digest() == keccak(d), n
        print("keccak agrees with pysha3 on 10 lengths around the block edge")
    except ImportError:
        print("pysha3 absent, fixed vectors only")
    # trie build against walk: build a trie over 300 random keys, then prove by brute force is not
    # possible without node storage; instead check the yellow paper example roots.
    t = {b"doe": b"reindeer", b"dog": b"puppy", b"dogglesworth": b"cat"}
    assert trie_root(t).hex() == "8aad789dff2f538bca5d8ea56e8abe10f4c7ba3a5dea95fea4cd6e7c3a1168d3", trie_root(t).hex()
    print("selftest OK")
