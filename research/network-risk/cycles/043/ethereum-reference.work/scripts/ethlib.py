"""Small RLP, keccak, header-hash and Merkle Patricia helpers. No network access here."""
import sha3


def keccak(b):
    return sha3.keccak_256(b).digest()


def rlp_encode(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80:
            return x
        return _len_prefix(len(x), 0x80) + x
    out = b"".join(rlp_encode(i) for i in x)
    return _len_prefix(len(out), 0xC0) + out


def _len_prefix(n, off):
    if n < 56:
        return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(b)]) + b


def rlp_decode(b):
    item, rest = _dec(bytes(b))
    if rest:
        raise ValueError("trailing bytes")
    return item


def _dec(b):
    p = b[0]
    if p < 0x80:
        return b[:1], b[1:]
    if p < 0xB8:
        n = p - 0x80
        return b[1:1 + n], b[1 + n:]
    if p < 0xC0:
        ll = p - 0xB7
        n = int.from_bytes(b[1:1 + ll], "big")
        return b[1 + ll:1 + ll + n], b[1 + ll + n:]
    if p < 0xF8:
        n = p - 0xC0
        body, rest = b[1:1 + n], b[1 + n:]
    else:
        ll = p - 0xF7
        n = int.from_bytes(b[1:1 + ll], "big")
        body, rest = b[1 + ll:1 + ll + n], b[1 + ll + n:]
    items = []
    while body:
        it, body = _dec(body)
        items.append(it)
    return items, rest


def h2b(h):
    h = h[2:] if h.startswith("0x") else h
    if len(h) % 2:
        h = "0" + h
    return bytes.fromhex(h)


def qty(h):
    """JSON-RPC quantity to minimal big-endian bytes (RLP integer)."""
    n = int(h, 16)
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def header_hash(b):
    """keccak(rlp(header)) from a JSON-RPC block object. Covers forks up to Prague/Osaka."""
    f = [h2b(b["parentHash"]), h2b(b["sha3Uncles"]), h2b(b["miner"]), h2b(b["stateRoot"]),
         h2b(b["transactionsRoot"]), h2b(b["receiptsRoot"]), h2b(b["logsBloom"]), qty(b["difficulty"]),
         qty(b["number"]), qty(b["gasLimit"]), qty(b["gasUsed"]), qty(b["timestamp"]), h2b(b["extraData"]),
         h2b(b["mixHash"]), h2b(b["nonce"])]
    if "baseFeePerGas" in b:
        f.append(qty(b["baseFeePerGas"]))
    if "withdrawalsRoot" in b:
        f.append(h2b(b["withdrawalsRoot"]))
    if "blobGasUsed" in b:
        f += [qty(b["blobGasUsed"]), qty(b["excessBlobGas"])]
    if "parentBeaconBlockRoot" in b:
        f.append(h2b(b["parentBeaconBlockRoot"]))
    if "requestsHash" in b:
        f.append(h2b(b["requestsHash"]))
    return keccak(rlp_encode(f))


def _nibbles(b):
    out = []
    for x in b:
        out += [x >> 4, x & 15]
    return out


def _hp_decode(b):
    n = _nibbles(b)
    flag = n[0]
    leaf = flag >= 2
    return (n[1:] if flag & 1 else n[2:]), leaf


def verify_proof(root, key, proof):
    """Walk an eth_getProof node list from root along keccak-hashed key.
    Returns the value bytes at the key, or None when the proof shows the key is absent.
    Raises ValueError when a node does not hash to what its parent names."""
    path = _nibbles(key)
    want = root
    i = 0
    for raw in proof:
        if len(raw) >= 32:
            if keccak(raw) != want:
                raise ValueError("node hash mismatch")
        node = rlp_decode(raw) if not isinstance(raw, list) else raw
        while True:
            if len(node) == 17:
                if i == len(path):
                    return node[16] or None
                nxt = node[path[i]]
                i += 1
            elif len(node) == 2:
                part, leaf = _hp_decode(node[0])
                if path[i:i + len(part)] != part:
                    return None
                i += len(part)
                if leaf:
                    if i != len(path):
                        return None
                    return node[1]
                nxt = node[1]
            else:
                raise ValueError("bad node")
            if isinstance(nxt, list):
                node = nxt  # embedded node shorter than 32 bytes
                continue
            if nxt == b"":
                return None
            want = nxt
            break
    raise ValueError("proof ended before a leaf or an empty slot")


EMPTY_CODE = keccak(b"")
EMPTY_TRIE = keccak(rlp_encode(b""))


def trie_root(pairs):
    """Root of a Merkle Patricia trie over (key bytes, value bytes) pairs. Keys must be distinct."""
    items = sorted((_nibbles(k), v) for k, v in pairs)

    def hp(nib, leaf):
        flag = (2 if leaf else 0) + (len(nib) & 1)
        n = ([flag] if len(nib) & 1 else [flag, 0]) + nib
        return bytes((n[j] << 4) | n[j + 1] for j in range(0, len(n), 2))

    def ref(node):
        enc = rlp_encode(node)
        return node if len(enc) < 32 else keccak(enc)

    def build(lo, hi, depth):
        if hi - lo == 1:
            k, v = items[lo]
            return [hp(k[depth:], True), v]
        first, last = items[lo][0], items[hi - 1][0]
        j = depth
        while j < len(first) and first[j] == last[j]:
            j += 1
        if j > depth:
            return [hp(first[depth:j], False), ref(build(lo, hi, j))]
        node = [b""] * 17
        s = lo
        while s < hi:
            if len(items[s][0]) == depth:
                node[16] = items[s][1]
                s += 1
                continue
            nb = items[s][0][depth]
            e = s
            while e < hi and len(items[e][0]) > depth and items[e][0][depth] == nb:
                e += 1
            node[nb] = ref(build(s, e, depth + 1))
            s = e
        return node

    if not items:
        return EMPTY_TRIE
    return keccak(rlp_encode(build(0, len(items), 0)))
