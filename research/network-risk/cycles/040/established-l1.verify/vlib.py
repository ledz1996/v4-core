"""Verifier's own primitives: keccak-256, RLP, Merkle Patricia proof walker, JSON-RPC.
Written for the established-l1 replication of cycle 40. Imports nothing from tools/opdiff
or from the researcher's work directory. Standard library only."""
import json, ssl, time, urllib.request

# ---------------------------------------------------------------- keccak-256 (FIPS 202 permutation, 0x01 padding)
_RC = []
_r = 1
for _i in range(24):
    _c = 0
    for _j in range(7):
        _r = ((_r << 1) ^ ((_r >> 7) * 0x71)) & 0xFF
        if _r & 2:
            _c ^= 1 << ((1 << _j) - 1)
    _RC.append(_c)
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _f(A):
    for rnd in range(24):
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ (((C[(x + 1) % 5] << 1) | (C[(x + 1) % 5] >> 63)) & _M) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                r = _ROT[x][y]
                v = A[x][y]
                B[y][(2 * x + 3 * y) % 5] = ((v << r) | (v >> (64 - r))) & _M if r else v
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= _RC[rnd]
    return A


def keccak(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data)
    p.append(0x01)
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        A = _f(A)
    out = b""
    for i in range(4):
        out += A[i % 5][i // 5].to_bytes(8, "little")
    return out


# ---------------------------------------------------------------- RLP
def rlp_dec(b, pos=0):
    """returns (item, next position). item is bytes or list."""
    x = b[pos]
    if x < 0x80:
        return b[pos:pos + 1], pos + 1
    if x < 0xb8:
        n = x - 0x80
        if pos + 1 + n > len(b): raise ValueError("rlp short string")
        return b[pos + 1:pos + 1 + n], pos + 1 + n
    if x < 0xc0:
        ll = x - 0xb7
        n = int.from_bytes(b[pos + 1:pos + 1 + ll], "big")
        s = pos + 1 + ll
        if s + n > len(b): raise ValueError("rlp short long string")
        return b[s:s + n], s + n
    if x < 0xf8:
        n = x - 0xc0; s = pos + 1
    else:
        ll = x - 0xf7
        n = int.from_bytes(b[pos + 1:pos + 1 + ll], "big"); s = pos + 1 + ll
    end = s + n
    if end > len(b): raise ValueError("rlp short list")
    out = []
    while s < end:
        it, s = rlp_dec(b, s)
        out.append(it)
    if s != end: raise ValueError("rlp list overrun")
    return out, end


def rlp_enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    body = b"".join(rlp_enc(i) for i in x)
    return _len(len(body), 0xc0) + body


def _len(n, off):
    if n < 56: return bytes([off + n])
    bl = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(bl)]) + bl


# ---------------------------------------------------------------- Merkle Patricia proof
class ProofError(Exception):
    pass


def _nib(b):
    o = []
    for x in b:
        o.append(x >> 4); o.append(x & 15)
    return o


def mpt_get(root: bytes, key: bytes, proof):
    """Walk proof nodes for path keccak(key) from root. Returns the leaf payload bytes, or None when
    the proof shows absence. Raises ProofError when a node does not hash to the expected reference,
    when nodes are missing, or when extra nodes follow the end."""
    path = _nib(keccak(key))
    expect = root  # 32 byte hash reference, or an embedded node (list)
    idx = 0
    pos = 0
    while True:
        if isinstance(expect, list):
            node = expect
        else:
            if expect == b"":
                if idx != len(proof): raise ProofError("trailing nodes after empty reference")
                return None
            if idx >= len(proof):
                # an empty trie has root keccak(rlp(b"")) and an empty proof
                if idx == 0 and root == keccak(b"\x80"): return None
                raise ProofError("proof ends early")
            raw = proof[idx]; idx += 1
            if len(expect) != 32: raise ProofError("bad reference length")
            if keccak(raw) != expect: raise ProofError(f"node {idx-1} hash mismatch")
            node, end = rlp_dec(raw)
            if end != len(raw): raise ProofError("junk after node")
        if not isinstance(node, list): raise ProofError("node is not a list")
        if len(node) == 17:
            if pos == len(path):
                if idx != len(proof): raise ProofError("trailing nodes")
                return node[16] or None
            expect = node[path[pos]]; pos += 1
            if isinstance(expect, bytes) and expect == b"":
                if idx != len(proof): raise ProofError("trailing nodes after empty branch slot")
                return None
        elif len(node) == 2:
            hp = _nib(node[0])
            flag = hp[0]
            if flag > 3: raise ProofError("bad hex prefix")
            seg = hp[1:] if flag & 1 else hp[2:]
            leaf = bool(flag & 2)
            if leaf:
                if idx != len(proof): raise ProofError("trailing nodes after leaf")
                if path[pos:] == seg:
                    return node[1]
                return None
            if path[pos:pos + len(seg)] != seg:
                if idx != len(proof): raise ProofError("trailing nodes after diverging extension")
                return None
            pos += len(seg)
            expect = node[1]
        else:
            raise ProofError("node has neither 2 nor 17 items")


def hx(s):
    s = s[2:] if s.startswith("0x") else s
    if len(s) % 2: s = "0" + s
    return bytes.fromhex(s)


def account_from_proof(state_root: bytes, address: bytes, account_proof):
    """returns dict nonce, balance, storageRoot, codeHash or None if absent"""
    v = mpt_get(state_root, address, [hx(p) for p in account_proof])
    if v is None: return None
    it, end = rlp_dec(v)
    if end != len(v) or len(it) < 4: raise ProofError("account rlp")
    return {"nonce": int.from_bytes(it[0], "big"), "balance": int.from_bytes(it[1], "big"),
            "storageRoot": it[2], "codeHash": it[3], "extra": it[4:]}


def storage_from_proof(storage_root: bytes, slot: int, proof):
    v = mpt_get(storage_root, slot.to_bytes(32, "big"), [hx(p) for p in proof])
    if v is None: return 0
    it, end = rlp_dec(v)
    if end != len(v) or not isinstance(it, bytes): raise ProofError("storage rlp")
    return int.from_bytes(it, "big")


# ---------------------------------------------------------------- JSON-RPC
LOG = []  # every call: (url, method, params, ok)


def rpc(url, method, params, timeout=30, retries=2):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for a in range(retries + 1):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8.5.0"})
            with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
                d = json.load(r)
            if "error" in d:
                raise RuntimeError(f"{method}: {json.dumps(d['error'])[:300]}")
            return d["result"]
        except RuntimeError:
            raise
        except Exception as e:
            last = e; time.sleep(0.5 * (a + 1))
    raise RuntimeError(f"{method} at {url}: {last}")


def proven_words(url, address, slots, block_hex, state_root: bytes):
    """eth_getProof for slots at a block, verified against state_root. Returns (account, {slot:int}).
    Raises ProofError if anything does not connect. Does not trust the 'value' fields."""
    res = rpc(url, "eth_getProof", [address, ["0x%064x" % s for s in slots], block_hex])
    acct = account_from_proof(state_root, hx(address), res["accountProof"])
    if acct is None: raise ProofError("account absent")
    out = {}
    sp = res["storageProof"]
    if len(sp) != len(slots): raise ProofError("storageProof count")
    for s, ent in zip(slots, sp):
        if int(ent["key"], 16) != s: raise ProofError("storageProof order")
        out[s] = storage_from_proof(acct["storageRoot"], s, ent["proof"])
        if int(ent["value"], 16) != out[s]:
            raise ProofError(f"node value field {ent['value']} differs from proven word {out[s]:#x}")
    return acct, out, res


if __name__ == "__main__":
    # outside vectors: the empty-string hash and the empty trie root are fixed in the Yellow Paper
    assert keccak(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak(b"\x80").hex() == "56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
    assert keccak(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    # multi block input (rate boundary): 135, 136, 137 bytes cross-checked with hashlib sha3 is not possible
    # (different padding), so the rate boundary is exercised by trie nodes of real proofs instead.
    print("keccak vectors OK")
