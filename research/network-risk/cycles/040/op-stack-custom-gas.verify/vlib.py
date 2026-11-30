"""Verifier's own primitives for unit op-stack-custom-gas, cycle 040.

Written for the replication. It imports nothing from research/network-risk/tools/opdiff.
keccak256 comes from the pysha3 C extension (module sha3), not from tools/opdiff/evm.py.
Contents: RLP encode and decode, hex-prefix paths, a Merkle Patricia proof walker, a Merkle
Patricia root builder (used to recompute receipts roots), a header hash, a log bloom, and
the consensus encoding of receipts for types 0, 1, 2, 4, 0x7b (Celo fee currency) and 0x7e
(deposit).
"""
import json, ssl, time, urllib.request, urllib.error
import sha3


def k(b):
    return sha3.keccak_256(bytes(b)).digest()


def hx(s):
    s = s[2:] if s.startswith("0x") else s
    if len(s) % 2:
        s = "0" + s
    return bytes.fromhex(s)


def qty(s):
    """JSON quantity -> minimal big endian bytes (zero is the empty string)."""
    n = int(s, 16)
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


# ---------------------------------------------------------------- RPC
_CTX = ssl.create_default_context()


def rpc(url, method, params, timeout=60, tries=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for t in range(tries):
        try:
            req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
                d = json.load(r)
            if "error" in d:
                last = RuntimeError("%s: %s" % (method, json.dumps(d["error"])[:300]))
                if t < tries - 1:
                    time.sleep(1.5 * (t + 1))
                    continue
                raise last
            return d["result"]
        except RuntimeError:
            raise
        except urllib.error.HTTPError as e:
            try:
                last = RuntimeError("%s: HTTP %d %s" % (method, e.code, e.read()[:300].decode("utf8", "replace")))
            except Exception:
                last = e
            time.sleep(1.5 * (t + 1))
        except Exception as e:  # network
            last = e
            time.sleep(1.5 * (t + 1))
    raise last


# ---------------------------------------------------------------- RLP
def enc_len(n, off):
    if n < 56:
        return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(b)]) + b


def enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80:
            return x
        return enc_len(len(x), 0x80) + x
    body = b"".join(enc(i) for i in x)
    return enc_len(len(body), 0xC0) + body


def dec(b):
    item, rest = _dec(memoryview(bytes(b)))
    if len(rest):
        raise ValueError("trailing bytes after rlp item")
    return item


def _dec(b):
    if not len(b):
        raise ValueError("empty")
    x = b[0]
    if x < 0x80:
        return bytes(b[:1]), b[1:]
    if x < 0xB8:
        n = x - 0x80
        if len(b) < 1 + n:
            raise ValueError("short string")
        return bytes(b[1:1 + n]), b[1 + n:]
    if x < 0xC0:
        ll = x - 0xB7
        n = int.from_bytes(b[1:1 + ll], "big")
        if len(b) < 1 + ll + n:
            raise ValueError("short string")
        return bytes(b[1 + ll:1 + ll + n]), b[1 + ll + n:]
    if x < 0xF8:
        n = x - 0xC0
        body, rest = b[1:1 + n], b[1 + n:]
    else:
        ll = x - 0xF7
        n = int.from_bytes(b[1:1 + ll], "big")
        body, rest = b[1 + ll:1 + ll + n], b[1 + ll + n:]
    if len(body) != n:
        raise ValueError("short list")
    out = []
    while len(body):
        it, body = _dec(body)
        out.append(it)
    return out, rest


# ---------------------------------------------------------------- trie paths
def nib(b):
    out = []
    for x in b:
        out.append(x >> 4)
        out.append(x & 15)
    return out


def hp_dec(b):
    n = nib(b)
    f = n[0]
    return (n[1:] if f & 1 else n[2:]), bool(f & 2)


def hp_enc(nibbles, leaf):
    f = 2 if leaf else 0
    if len(nibbles) % 2:
        n = [f + 1] + list(nibbles)
    else:
        n = [f, 0] + list(nibbles)
    return bytes((n[i] << 4) | n[i + 1] for i in range(0, len(n), 2))


# ---------------------------------------------------------------- proof walker
class ProofError(Exception):
    pass


def walk(root, key_hashed, proof):
    """Follow a proof for the 32 byte hashed key from root. Returns the value bytes stored at the
    key, or None when the proof shows absence. Raises ProofError when a node does not hash to the
    reference its parent holds, or when the proof ends before deciding."""
    path = nib(key_hashed)
    ref = root            # bytes: 32 byte hash expected for the next node, or an embedded node list
    i = 0
    idx = 0
    while True:
        if isinstance(ref, list):
            node = ref
        else:
            if idx >= len(proof):
                raise ProofError("proof ended at depth %d with %d nibbles consumed" % (idx, i))
            raw = proof[idx]
            idx += 1
            if k(raw) != ref:
                raise ProofError("node %d does not hash to the expected reference" % (idx - 1))
            node = dec(raw)
        if len(node) == 17:
            if i == len(path):
                return node[16] or None
            child = node[path[i]]
            i += 1
            if child == b"":
                return None
            if isinstance(child, list):
                ref = child
            elif len(child) == 32:
                ref = child
            else:
                raise ProofError("bad child reference length %d" % len(child))
            continue
        if len(node) == 2:
            p, leaf = hp_dec(node[0])
            if leaf:
                if path[i:] == p:
                    return node[1]
                return None
            if path[i:i + len(p)] != p:
                return None
            i += len(p)
            child = node[1]
            if isinstance(child, list):
                ref = child
            elif len(child) == 32:
                ref = child
            else:
                raise ProofError("bad extension child")
            continue
        raise ProofError("node with %d items" % len(node))


def prove_account(state_root, address, account_proof):
    v = walk(state_root, k(address), [hx(p) for p in account_proof])
    if v is None:
        return None
    nonce, bal, sroot, chash = dec(v)
    return {"nonce": int.from_bytes(nonce, "big"), "balance": int.from_bytes(bal, "big"),
            "storageRoot": sroot, "codeHash": chash}


def prove_slot(storage_root, slot32, proof):
    v = walk(storage_root, k(slot32), [hx(p) for p in proof])
    if v is None:
        return 0
    return int.from_bytes(dec(v), "big")


# ---------------------------------------------------------------- trie root builder
def _node_ref(node):
    e = enc(node)
    if len(e) < 32:
        return node
    return k(e)


def _build(items, depth):
    """items: list of (nibble list, value bytes), distinct keys sharing the first depth nibbles."""
    if not items:
        return b""
    if len(items) == 1:
        p, v = items[0]
        return [hp_enc(p[depth:], True), v]
    # common prefix beyond depth
    first = items[0][0]
    cp = len(first)
    for p, _ in items[1:]:
        j = depth
        while j < cp and j < len(p) and p[j] == first[j]:
            j += 1
        cp = j
    if cp > depth:
        child = _build(items, cp)
        return [hp_enc(first[depth:cp], False), _node_ref(child)]
    branch = [b""] * 17
    buckets = {}
    for p, v in items:
        if len(p) == depth:
            branch[16] = v
        else:
            buckets.setdefault(p[depth], []).append((p, v))
    for n, sub in buckets.items():
        branch[n] = _node_ref(_build(sub, depth + 1))
    return branch


def trie_root(pairs):
    """pairs: iterable of (key bytes, value bytes). Keys are used as given (not hashed)."""
    items = [(nib(a), b) for a, b in pairs]
    if not items:
        return k(enc(b""))
    node = _build(items, 0)
    return k(enc(node))


def index_trie_root(values):
    def key(i):
        return enc(i.to_bytes((i.bit_length() + 7) // 8, "big"))
    return trie_root([(key(i), v) for i, v in enumerate(values)])


# ---------------------------------------------------------------- header
def header_hash(h):
    f = [hx(h["parentHash"]), hx(h["sha3Uncles"]), hx(h["miner"]), hx(h["stateRoot"]),
         hx(h["transactionsRoot"]), hx(h["receiptsRoot"]), hx(h["logsBloom"]), qty(h["difficulty"]),
         qty(h["number"]), qty(h["gasLimit"]), qty(h["gasUsed"]), qty(h["timestamp"]),
         hx(h["extraData"]), hx(h["mixHash"]), hx(h["nonce"])]
    if "baseFeePerGas" in h and h["baseFeePerGas"] is not None:
        f.append(qty(h["baseFeePerGas"]))
        if h.get("withdrawalsRoot") is not None:
            f.append(hx(h["withdrawalsRoot"]))
            if h.get("blobGasUsed") is not None:
                f.append(qty(h["blobGasUsed"]))
                f.append(qty(h["excessBlobGas"]))
                if h.get("parentBeaconBlockRoot") is not None:
                    f.append(hx(h["parentBeaconBlockRoot"]))
                    if h.get("requestsHash") is not None:
                        f.append(hx(h["requestsHash"]))
    return k(enc(f))


# ---------------------------------------------------------------- receipts
def bloom_of(logs):
    bits = 0
    for lg in logs:
        for item in [hx(lg["address"])] + [hx(t) for t in lg["topics"]]:
            d = k(item)
            for j in (0, 2, 4):
                bit = ((d[j] << 8) | d[j + 1]) & 2047
                bits |= 1 << bit
    return bits.to_bytes(256, "big")


def receipt_enc(r, variant="auto"):
    """Consensus encoding of one receipt built from the JSON fields. The bloom is recomputed
    from the logs, so a log that was altered, dropped or reordered changes the encoding twice."""
    t = int(r.get("type", "0x0"), 16)
    logs = [[hx(l["address"]), [hx(x) for x in l["topics"]], hx(l["data"])] for l in r["logs"]]
    if "status" in r and r["status"] is not None:
        st = qty(r["status"])
    else:
        st = hx(r["root"])
    body = [st, qty(r["cumulativeGasUsed"]), bloom_of(r["logs"]), logs]
    if t == 0x7E:
        if r.get("depositNonce") is not None:
            body.append(qty(r["depositNonce"]))
            if r.get("depositReceiptVersion") is not None:
                body.append(qty(r["depositReceiptVersion"]))
    if t == 0x7B and variant != "plain":
        if r.get("baseFee") is not None:
            body.append(qty(r["baseFee"]))
    e = enc(body)
    return e if t == 0 else bytes([t]) + e


def receipts_root(receipts, variant="auto"):
    return index_trie_root([receipt_enc(r, variant) for r in receipts])


TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def addr_topic(a):
    return "0x" + "00" * 12 + a[2:].lower()
