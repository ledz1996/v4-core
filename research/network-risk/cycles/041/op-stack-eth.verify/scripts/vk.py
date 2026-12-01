"""Verifier's own primitives: Keccak-256, RLP encoding/decoding, JSON-RPC, MPT proof walk.
Written for this replication; shares no code with tools/opdiff."""
import json, ssl, urllib.request, time
RC = [0x0000000000000001,0x0000000000008082,0x800000000000808A,0x8000000080008000,0x000000000000808B,0x0000000080000001,0x8000000080008081,0x8000000000008009,0x000000000000008A,0x0000000000000088,0x0000000080008009,0x000000008000000A,0x000000008000808B,0x800000000000008B,0x8000000000008089,0x8000000000008003,0x8000000000008002,0x8000000000000080,0x000000000000800A,0x800000008000000A,0x8000000080008081,0x8000000000008080,0x0000000080000001,0x8000000080008008]
ROT = [[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]]
MK = (1 << 64) - 1
def _rol(x, n): return ((x << n) | (x >> (64 - n))) & MK if n else x
def _f(A):
    for rc in RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        Bm = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5): Bm[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], ROT[x][y])
        A = [[Bm[x][y] ^ ((~Bm[(x + 1) % 5][y]) & Bm[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A
def keccak(data: bytes) -> bytes:
    rate = 136; p = bytearray(data) + b"\x01"
    p += b"\x00" * ((-len(p)) % rate); p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5; A[x][y] ^= int.from_bytes(blk[8 * i:8 * i + 8], "little")
        A = _f(A)
    out = b"".join(A[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
    return out
def rlp(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    body = b"".join(rlp(i) for i in x); return _len(len(body), 0xc0) + body
def _len(n, off):
    if n < 56: return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big"); return bytes([off + 55 + len(b)]) + b
def unrlp(b):
    def item(i):
        x = b[i]
        if x < 0x80: return b[i:i + 1], i + 1
        if x < 0xb8: n = x - 0x80; return b[i + 1:i + 1 + n], i + 1 + n
        if x < 0xc0: ll = x - 0xb7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll; return b[s:s + n], s + n
        if x < 0xf8: n = x - 0xc0; s = i + 1
        else: ll = x - 0xf7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll
        out = []; j = s
        while j < s + n: it, j = item(j); out.append(it)
        if j != s + n: raise ValueError("rlp list length")
        return out, j
    it, j = item(0)
    if j != len(b): raise ValueError("trailing rlp")
    return it
def H(x): return bytes.fromhex(x[2:] if x.startswith("0x") else x)
def qint(x):  # RLP scalar
    v = int(x, 16); return b"" if v == 0 else v.to_bytes((v.bit_length() + 7) // 8, "big")
def call(url, method, params, tries=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for t in range(tries):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r: d = json.load(r)
            if "error" in d: raise RuntimeError(f"{method} {d['error']}")
            return d["result"]
        except Exception as e:
            if t == tries - 1: raise
            time.sleep(2 + 3 * t)
def batch(url, reqs):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(reqs)]).encode()
    req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r: d = json.load(r)
    d = sorted(d, key=lambda x: x["id"])
    for x in d:
        if "error" in x: raise RuntimeError(x["error"])
    return [x["result"] for x in d]
def nib(b): return [n for c in b for n in (c >> 4, c & 15)]
def mpt_get(root: bytes, key: bytes, proof):
    """Return the RLP-encoded value at keccak(key) or None if proven absent. Raise if broken."""
    path = nib(keccak(key)); i = 0; want = root
    nodes = [H(p) for p in proof]
    for k, raw in enumerate(nodes):
        if want is not None:
            if isinstance(want, bytes) and len(want) == 32:
                if keccak(raw) != want: raise ValueError(f"hash mismatch at node {k}")
            else:
                raise ValueError("embedded node handling")
        n = unrlp(raw)
        if len(n) == 17:
            if i == len(path): return n[16] or None
            nxt = n[path[i]]; i += 1
            if nxt == b"" or nxt == []: return None
            if isinstance(nxt, list): raise ValueError("inline child")
            want = nxt; continue
        if len(n) == 2:
            pn = nib(n[0]); flag = pn[0]; pn = pn[1:] if flag & 1 else pn[2:]
            if path[i:i + len(pn)] != pn: return None
            i += len(pn)
            if flag & 2:
                if i != len(path): raise ValueError("leaf early")
                return n[1]
            want = n[1]; continue
        raise ValueError("bad node")
    raise ValueError("proof ended")
