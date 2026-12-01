"""Merkle Patricia trie code written for cycle 040, unit established-l1. Shares no code with tools/opdiff/anchor.py:
its own RLP, its own proof walk, a partial trie that can be updated from proof nodes, and a full trie builder
(used for receipts roots). keccak comes from the C module safe-pysha3, not from tools/opdiff/evm.py.
"""
import sha3

def keccak(b): return sha3.keccak_256(bytes(b)).digest()

EMPTY_ROOT = bytes.fromhex("56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421")

# ---------------------------------------------------------------- RLP
def _len(n): return n.to_bytes((n.bit_length() + 7) // 8, "big")

def enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        if len(x) < 56: return bytes([0x80 + len(x)]) + x
        l = _len(len(x)); return bytes([0xb7 + len(l)]) + l + x
    body = b"".join(enc(i) for i in x)
    if len(body) < 56: return bytes([0xc0 + len(body)]) + body
    l = _len(len(body)); return bytes([0xf7 + len(l)]) + l + body

def dec1(b, i=0):
    """Strict decode of one item at offset i. Returns (item, next offset)."""
    x = b[i]
    if x < 0x80: return b[i:i + 1], i + 1
    if x < 0xb8:
        n = x - 0x80; s = i + 1
        if n == 1 and b[s] < 0x80: raise ValueError("non canonical single byte")
        if s + n > len(b): raise ValueError("short string")
        return b[s:s + n], s + n
    if x < 0xc0:
        ll = x - 0xb7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll
        if n < 56 or b[i + 1] == 0: raise ValueError("non canonical length")
        if s + n > len(b): raise ValueError("short string")
        return b[s:s + n], s + n
    if x < 0xf8: n = x - 0xc0; s = i + 1
    else:
        ll = x - 0xf7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll
        if n < 56 or b[i + 1] == 0: raise ValueError("non canonical length")
    if s + n > len(b): raise ValueError("short list")
    out = []; j = s
    while j < s + n:
        it, j = dec1(b, j); out.append(it)
    if j != s + n: raise ValueError("list overrun")
    return out, s + n

def dec(b):
    it, j = dec1(bytes(b), 0)
    if j != len(b): raise ValueError("trailing bytes")
    return it

def int_be(n): return _len(n)

# ---------------------------------------------------------------- nibbles and hex prefix
def nib(b): return tuple(n for x in b for n in (x >> 4, x & 15))

def hp(path, leaf):
    f = 2 if leaf else 0
    p = ([f + 1] + list(path)) if len(path) % 2 else ([f, 0] + list(path))
    return bytes(p[i] << 4 | p[i + 1] for i in range(0, len(p), 2))

def unhp(b):
    n = nib(b); f = n[0]
    if f > 3 or (not f & 1 and n[1] != 0): raise ValueError("bad hex prefix")
    return (n[1:] if f & 1 else n[2:]), bool(f & 2)

# ---------------------------------------------------------------- nodes
# None | ("leaf", path, value) | ("ext", path, child) | ("branch", [16 children], value) | ("hash", h32)
class Missing(Exception): pass

def from_item(item):
    """Decoded RLP item (a list, or bytes used as a reference) -> node."""
    if isinstance(item, bytes):
        if item == b"": return None
        if len(item) == 32: return ("hash", item)
        raise ValueError("reference of length %d" % len(item))
    if len(item) == 17:
        return ("branch", [from_item(c) for c in item[:16]], item[16])
    if len(item) == 2:
        path, leaf = unhp(item[0])
        if leaf: return ("leaf", path, item[1])
        return ("ext", path, from_item(item[1]))
    raise ValueError("node with %d items" % len(item))

def to_item(node):
    if node is None: return b""
    k = node[0]
    if k == "hash": return node[1]
    if k == "leaf": return [hp(node[1], True), node[2]]
    if k == "ext": return [hp(node[1], False), ref(node[2])]
    return [ref(c) for c in node[1]] + [node[2]]

def ref(node):
    """How a parent refers to this child: the item itself when its encoding is under 32 bytes, else its hash."""
    if node is None: return b""
    if node[0] == "hash": return node[1]
    it = to_item(node); raw = enc(it)
    return it if len(raw) < 32 else keccak(raw)

def root_hash(node):
    if node is None: return EMPTY_ROOT
    if node[0] == "hash": return node[1]
    return keccak(enc(to_item(node)))

class Trie:
    """A trie whose nodes come from a database of raw nodes keyed by hash (a set of proof nodes). Paths not covered
    by the database stay as hash references, and touching one raises Missing."""
    def __init__(self, root, raws=()):
        self.db = {}
        for r in raws: self.db[keccak(r)] = bytes(r)
        self.root = None if root == EMPTY_ROOT else ("hash", bytes(root))

    def add(self, raws):
        for r in raws: self.db[keccak(r)] = bytes(r)

    def _res(self, node):
        if node is not None and node[0] == "hash":
            raw = self.db.get(node[1])
            if raw is None: raise Missing(node[1].hex())
            return from_item(dec(raw))
        return node

    def get(self, key_path):
        node = self.root; p = tuple(key_path)
        while True:
            node = self._res(node)
            if node is None: return b""
            k = node[0]
            if k == "leaf": return node[2] if node[1] == p else b""
            if k == "ext":
                n = len(node[1])
                if p[:n] != node[1]: return b""
                p = p[n:]; node = node[2]
            else:
                if not p: return node[2]
                node = node[1][p[0]]; p = p[1:]

    def put(self, key_path, value):
        if value == b"": raise ValueError("use the reverse insert for deletions")
        self.root = self._put(self.root, tuple(key_path), value)

    def _put(self, node, p, v):
        node = self._res(node)
        if node is None: return ("leaf", p, v)
        k = node[0]
        if k == "branch":
            if not p: return ("branch", list(node[1]), v)
            ch = list(node[1]); ch[p[0]] = self._put(ch[p[0]], p[1:], v)
            return ("branch", ch, node[2])
        q = node[1]; c = 0
        while c < len(q) and c < len(p) and q[c] == p[c]: c += 1
        if k == "leaf" and c == len(q) == len(p): return ("leaf", p, v)
        if k == "ext" and c == len(q): return ("ext", q, self._put(node[2], p[c:], v))
        # split at c
        ch = [None] * 16; bval = b""
        if k == "leaf":
            if c == len(q): bval = node[2]
            else: ch[q[c]] = ("leaf", q[c + 1:], node[2])
        else:
            rest = q[c + 1:]
            ch[q[c]] = node[2] if not rest else ("ext", rest, node[2])
        if c == len(p): bval = v
        else: ch[p[c]] = ("leaf", p[c + 1:], v)
        br = ("branch", ch, bval)
        return br if c == 0 else ("ext", p[:c], br)

    def hash(self): return root_hash(self.root)

def walk_proof(root, key_path, proof):
    """Independent proof walk: every node must be the one its parent names, in order, with nothing left over.
    Returns the value bytes, or b'' for a proof of absence."""
    t = Trie(root, [])
    # strict order check: node i must hash to the reference reached after consuming nodes 0..i-1
    want = bytes(root); p = tuple(key_path); i = 0
    if root == EMPTY_ROOT and not proof: return b""
    while True:
        if i >= len(proof): raise ValueError("proof ends early")
        raw = bytes(proof[i]); i += 1
        if keccak(raw) != want: raise ValueError("node %d does not hash to its reference" % (i - 1))
        node = from_item(dec(raw))
        while True:  # descend through this node and any inline children
            k = node[0]
            if k == "leaf":
                if i != len(proof): raise ValueError("nodes after the leaf")
                return node[2] if node[1] == p else b""
            if k == "ext":
                n = len(node[1])
                if p[:n] != node[1]:
                    if i != len(proof): raise ValueError("nodes after divergence")
                    return b""
                p = p[n:]; nxt = node[2]
            else:
                if not p:
                    if i != len(proof): raise ValueError("nodes after value")
                    return node[2]
                nxt = node[1][p[0]]; p = p[1:]
            if nxt is None:
                if i != len(proof): raise ValueError("nodes after an empty slot")
                return b""
            if nxt[0] == "hash": want = nxt[1]; break
            node = nxt

def build_root(pairs):
    """Root of a trie built from scratch out of (key bytes, value bytes) pairs; keys are used as given (not hashed)."""
    t = Trie(EMPTY_ROOT)
    for k, v in pairs: t.put(nib(k), v)
    return t.hash()

def selftest():
    import random
    rnd = random.Random(40)
    assert keccak(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert build_root([]) == EMPTY_ROOT
    # vectors fixed by the Ethereum tests repository (TrieTests/trietest.json "dogs" and "puppy" cases are well known)
    r = build_root([(b"doe", b"reindeer"), (b"dog", b"puppy"), (b"dogglesworth", b"cat")])
    assert r.hex() == "8aad789dff2f538bca5d8ea56e8abe10f4c7ba3a5dea95fea4cd6e7c3a1168d3", r.hex()
    r = build_root([(b"do", b"verb"), (b"horse", b"stallion"), (b"doge", b"coin"), (b"dog", b"puppy")])
    assert r.hex() == "5991bb8c6514148a29db676a14ac506cd2cd5775ace63c30a4fe457715e9ac84", r.hex()
    # partial trie: build a full trie, take proofs, update through the proofs only, compare with a full rebuild
    for rnd_i in range(60):
        n = rnd.choice([1, 2, 3, 17, 300])
        kv = {keccak(rnd.randbytes(8)): enc(rnd.randbytes(rnd.randint(1, 32)).lstrip(b"\0") or b"\x01") for _ in range(n)}
        full = Trie(EMPTY_ROOT)
        for k, v in kv.items(): full.put(nib(k), v)
        root = full.hash()
        store = {}
        def collect(node):
            if node is None or node[0] == "hash": return
            raw = enc(to_item(node))
            if len(raw) >= 32 or node is full.root: store[keccak(raw)] = raw
            if node[0] == "ext": collect(node[2])
            if node[0] == "branch":
                for c in node[1]: collect(c)
        collect(full.root)
        def prove(key):
            out = []; node = ("hash", root); p = nib(key)
            while node is not None:
                if node[0] == "hash":
                    raw = store[node[1]]; out.append(raw); node = from_item(dec(raw))
                k = node[0]
                if k == "leaf": break
                if k == "ext":
                    if p[:len(node[1])] != node[1]: break
                    p = p[len(node[1]):]; node = node[2]
                else:
                    if not p: break
                    node = node[1][p[0]]; p = p[1:]
            return out
        keys = rnd.sample(list(kv), min(len(kv), 5)) + [keccak(rnd.randbytes(9)) for _ in range(4)]
        proofs = {k: prove(k) for k in keys}
        for k in keys:
            assert walk_proof(root, nib(k), proofs[k]) == kv.get(k, b"")
            if len(proofs[k][-1]) > 1:
                bad = [bytes(x) for x in proofs[k]]; b = bytearray(bad[-1]); b[-1] ^= 1; bad[-1] = bytes(b)
                try: walk_proof(root, nib(k), bad); raise SystemExit("planted proof fault not caught")
                except ValueError: pass
        part = Trie(root, [x for pr in proofs.values() for x in pr])
        new = dict(kv)
        for k in keys:
            v = enc(rnd.randbytes(rnd.randint(1, 32)).lstrip(b"\0") or b"\x02"); part.put(nib(k), v); new[k] = v
        assert part.hash() == build_root(list(new.items()))
    print("mpt selftest OK")

if __name__ == "__main__": selftest()
