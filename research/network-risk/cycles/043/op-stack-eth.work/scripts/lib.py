"""Shared helpers of the op-stack-eth unit, cycle 43. Written for this unit; shares no code with other units.
keccak, RLP, Merkle Patricia proof walk, JSON-RPC over HTTPS. Run with python3 -I."""
import json, os, sys, time
import requests
from eth_hash.auto import keccak as _k

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(W, "raw")

CHAINS = {
    8453: {"name": "Base", "pm": "0x498581ff718922c3f8e6a244956af099b2652b2b",
           "rpc": ["https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://base.drpc.org"]},
    130: {"name": "Unichain", "pm": "0x1f98400000000000000000000000000000000004",
          "rpc": ["https://mainnet.unichain.org", "https://unichain-rpc.publicnode.com", "https://unichain.drpc.org"]},
    480: {"name": "Worldchain", "pm": "0xb1860d529182ac3bc1f51fa2abd56662b7d13f33",
          "rpc": ["https://worldchain-mainnet.g.alchemy.com/public", "https://worldchain.drpc.org"]},
    57073: {"name": "Ink", "pm": "0x360e68faccca8ca495c1b759fd9eee466db9fb32",
            "rpc": ["https://rpc-gel.inkonchain.com", "https://rpc-qnd.inkonchain.com", "https://ink.drpc.org"]},
    1868: {"name": "Soneium", "pm": "0x360e68faccca8ca495c1b759fd9eee466db9fb32",
           "rpc": ["https://rpc.soneium.org", "https://soneium.drpc.org"]},
}
L1_RPC = ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://rpc.flashbots.net"]


def keccak(b: bytes) -> bytes:
    return _k(b)


def h2b(h: str) -> bytes:
    h = h[2:] if h.startswith("0x") else h
    if len(h) % 2:
        h = "0" + h
    return bytes.fromhex(h)


def b2h(b: bytes) -> str:
    return "0x" + b.hex()


# ---------- RLP ----------
def rlp_encode(x) -> bytes:
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80:
            return x
        return _len(len(x), 0x80) + x
    if isinstance(x, list):
        body = b"".join(rlp_encode(i) for i in x)
        return _len(len(body), 0xC0) + body
    raise TypeError(type(x))


def _len(n, off):
    if n < 56:
        return bytes([off + n])
    nb = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(nb)]) + nb


def rlp_decode(b: bytes):
    item, rest = _dec(b, 0)
    if rest != len(b):
        raise ValueError("trailing bytes")
    return item


def _dec(b, i):
    p = b[i]
    if p < 0x80:
        return b[i:i + 1], i + 1
    if p < 0xB8:
        n = p - 0x80
        return b[i + 1:i + 1 + n], i + 1 + n
    if p < 0xC0:
        ln = p - 0xB7
        n = int.from_bytes(b[i + 1:i + 1 + ln], "big")
        return b[i + 1 + ln:i + 1 + ln + n], i + 1 + ln + n
    if p < 0xF8:
        n = p - 0xC0
        start = i + 1
    else:
        ln = p - 0xF7
        n = int.from_bytes(b[i + 1:i + 1 + ln], "big")
        start = i + 1 + ln
    out, j = [], start
    while j < start + n:
        it, j = _dec(b, j)
        out.append(it)
    if j != start + n:
        raise ValueError("bad list")
    return out, j


def int_b(n: int) -> bytes:
    return b"" if n == 0 else n.to_bytes((n.bit_length() + 7) // 8, "big")


# ---------- Merkle Patricia proof ----------
def _nibbles(b):
    out = []
    for x in b:
        out.append(x >> 4); out.append(x & 15)
    return out


def _hp(b):
    n = _nibbles(b)
    flag = n[0]
    leaf = flag >= 2
    n = n[1:] if flag & 1 else n[2:]
    return leaf, n


def mpt_verify(root: bytes, key: bytes, proof: list):
    """Walk `proof` (list of RLP nodes as bytes) from `root` along keccak-free `key` (already hashed path bytes).
    Returns the value bytes, or None when the proof shows the key is absent. Raises on a broken proof."""
    path = _nibbles(key)
    want = root
    i = 0
    for idx, raw in enumerate(proof):
        if len(raw) >= 32:
            if keccak(raw) != want:
                raise ValueError(f"node {idx} hash mismatch")
        else:
            if raw != want:
                raise ValueError(f"inline node {idx} mismatch")
        node = rlp_decode(raw)
        while True:
            if len(node) == 17:
                if i == len(path):
                    return node[16] or None
                child = node[path[i]]
                i += 1
                if child == b"":
                    return None
                if isinstance(child, list):
                    node = child
                    continue
                want = child
                break
            elif len(node) == 2:
                leaf, n = _hp(node[0])
                if leaf:
                    if path[i:] == n:
                        return node[1]
                    return None
                if path[i:i + len(n)] != n:
                    return None
                i += len(n)
                child = node[1]
                if isinstance(child, list):
                    node = child
                    continue
                want = child
                break
            else:
                raise ValueError("bad node")
    raise ValueError("proof ended early")


EMPTY_CODE = keccak(b"")
EMPTY_ROOT = keccak(rlp_encode(b""))


def verify_account(state_root: bytes, addr: str, proof_json: dict):
    """Returns dict(nonce,balance,storageRoot,codeHash,exists) proven against state_root."""
    proof = [h2b(p) for p in proof_json["accountProof"]]
    v = mpt_verify(state_root, keccak(h2b(addr)), proof)
    if v is None:
        return {"exists": False, "nonce": 0, "balance": 0, "storageRoot": b2h(EMPTY_ROOT), "codeHash": b2h(EMPTY_CODE)}
    acc = rlp_decode(v)
    return {"exists": True, "nonce": int.from_bytes(acc[0], "big"), "balance": int.from_bytes(acc[1], "big"),
            "storageRoot": b2h(acc[2]), "codeHash": b2h(acc[3])}


def verify_storage(storage_root: bytes, slot: bytes, proof: list) -> int:
    v = mpt_verify(storage_root, keccak(slot), [h2b(p) for p in proof])
    if v is None:
        return 0
    return int.from_bytes(rlp_decode(v), "big")


# ---------- header hash ----------
HDR_FIELDS = ["parentHash", "sha3Uncles", "miner", "stateRoot", "transactionsRoot", "receiptsRoot", "logsBloom",
              "difficulty", "number", "gasLimit", "gasUsed", "timestamp", "extraData", "mixHash", "nonce"]
HDR_OPT = ["baseFeePerGas", "withdrawalsRoot", "blobGasUsed", "excessBlobGas", "parentBeaconBlockRoot", "requestsHash"]
HDR_INT = {"difficulty", "number", "gasLimit", "gasUsed", "timestamp", "baseFeePerGas", "blobGasUsed", "excessBlobGas"}


def header_hash(h: dict) -> bytes:
    items = []
    for f in HDR_FIELDS:
        items.append(int_b(int(h[f], 16)) if f in HDR_INT else h2b(h[f]))
    for f in HDR_OPT:
        if f not in h or h[f] is None:
            break
        items.append(int_b(int(h[f], 16)) if f in HDR_INT else h2b(h[f]))
    return keccak(rlp_encode(items))


# ---------- RPC ----------
S = requests.Session()
REFUSALS = []


def rpc(url, method, params, timeout=40, retries=4):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    last = None
    for a in range(retries + 1):
        try:
            r = S.post(url, json=body, timeout=timeout, headers={"content-type": "application/json"})
            if r.status_code != 200:
                last = f"HTTP {r.status_code}: {r.text[:160]}"
                if r.status_code == 403:
                    REFUSALS.append({"url": url, "method": method, "status": 403, "body": r.text[:120]})
                    break
                if r.status_code == 429:
                    # a throttle: slow down and try again later; recorded when it never clears
                    if a == retries:
                        REFUSALS.append({"url": url, "method": method, "status": 429, "body": r.text[:120]})
                        break
                    time.sleep(4.0 + 4.0 * a)
                    continue
                time.sleep(1.0)
                continue
            j = r.json()
            if "error" in j:
                raise RpcError(j["error"])
            return j["result"]
        except RpcError:
            raise
        except Exception as e:  # network
            last = repr(e)[:200]
            time.sleep(1.0)
    raise IOError(f"{url} {method}: {last}")


class RpcError(Exception):
    pass


def rpc_batch(url, calls, timeout=60):
    body = [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]
    r = S.post(url, json=body, timeout=timeout, headers={"content-type": "application/json"})
    if r.status_code != 200:
        raise IOError(f"{url} batch: HTTP {r.status_code} {r.text[:160]}")
    j = r.json()
    if not isinstance(j, list):
        raise IOError(f"{url} batch: {str(j)[:200]}")
    j.sort(key=lambda x: x["id"])
    return j


def save(name, obj):
    p = os.path.join(RAW, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f, indent=1)
    return p


def load(name):
    with open(os.path.join(RAW, name)) as f:
        return json.load(f)
