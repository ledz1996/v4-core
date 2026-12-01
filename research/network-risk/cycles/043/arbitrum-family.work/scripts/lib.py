"""Shared helpers of the arbitrum-family unit, cycle 43: JSON-RPC over curl, keccak, RLP, Merkle Patricia proofs.
Written for this cycle. Run every script with python3 -I."""
import json, subprocess, time, os, hashlib
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EP = {42161: ["https://arb1.arbitrum.io/rpc", "https://arbitrum-one-rpc.publicnode.com", "https://arbitrum.drpc.org"],
      4663: ["https://rpc.mainnet.chain.robinhood.com"],
      99901: ["https://rpc.elysium.kinetiq.xyz"],
      1: ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://eth.llamarpc.com", "https://rpc.ankr.com/eth"],
      999: ["https://rpc.hyperliquid.xyz/evm", "https://hyperliquid.drpc.org"]}
PM = {42161: "0x360e68faccca8ca495c1b759fd9eee466db9fb32", 4663: "0x8366a39cc670b4001a1121b8f6a443a643e40951",
      99901: "0xe2e105d3f7209a9da11f83ccf3e7398a753823f1"}

def keccak(b):
    import sha3
    return sha3.keccak_256(b).digest()

def rpc(url, method, params, timeout=40, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    last = None
    for i in range(tries):
        p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json",
                            "--data", body, "-w", "\n%{http_code}", url], capture_output=True, text=True)
        out = p.stdout.rsplit("\n", 1)
        code = out[-1] if len(out) == 2 else "000"
        try:
            j = json.loads(out[0])
            if isinstance(j, dict) and "result" in j: return j["result"]
            last = {"http": code, "error": j.get("error") if isinstance(j, dict) else j}
            if isinstance(j, dict) and j.get("error", {}).get("code") in (3, -32000, -32015, -32602, -32601): break
        except Exception:
            last = {"http": code, "body": out[0][:200]}
        if code in ("403",): break
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url} {method}: {last}")

def rpc_try(url, method, params, **kw):
    try: return {"ok": rpc(url, method, params, **kw)}
    except RuntimeError as e: return {"err": str(e)}

# ---- RLP
def rlp_enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    b = b"".join(rlp_enc(i) for i in x)
    return _len(len(b), 0xc0) + b
def _len(n, off):
    if n < 56: return bytes([off + n])
    s = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(s)]) + s
def rlp_dec(b):
    v, n = _dec(b, 0); assert n == len(b); return v
def _dec(b, i):
    p = b[i]
    if p < 0x80: return b[i:i+1], i + 1
    if p < 0xb8: l = p - 0x80; return b[i+1:i+1+l], i + 1 + l
    if p < 0xc0:
        ll = p - 0xb7; l = int.from_bytes(b[i+1:i+1+ll], "big"); return b[i+1+ll:i+1+ll+l], i + 1 + ll + l
    if p < 0xf8: l = p - 0xc0; s = i + 1
    else: ll = p - 0xf7; l = int.from_bytes(b[i+1:i+1+ll], "big"); s = i + 1 + ll
    out = []; j = s
    while j < s + l:
        v, j = _dec(b, j); out.append(v)
    assert j == s + l
    return out, j

def hb(h): return bytes.fromhex(h[2:] if h.startswith("0x") else h)
def qty(h):
    v = int(h, 16); return b"" if v == 0 else v.to_bytes((v.bit_length() + 7) // 8, "big")

def header_hash(h):
    """Recompute a block hash from the JSON header fields. Optional fields are appended in fork order when present."""
    f = [hb(h["parentHash"]), hb(h["sha3Uncles"]), hb(h["miner"]), hb(h["stateRoot"]), hb(h["transactionsRoot"]),
         hb(h["receiptsRoot"]), hb(h["logsBloom"]), qty(h["difficulty"]), qty(h["number"]), qty(h["gasLimit"]),
         qty(h["gasUsed"]), qty(h["timestamp"]), hb(h["extraData"]), hb(h["mixHash"]), hb(h["nonce"])]
    if "baseFeePerGas" in h: f.append(qty(h["baseFeePerGas"]))
    if "withdrawalsRoot" in h: f.append(hb(h["withdrawalsRoot"]))
    if "blobGasUsed" in h: f.append(qty(h["blobGasUsed"])); f.append(qty(h["excessBlobGas"]))
    if "parentBeaconBlockRoot" in h: f.append(hb(h["parentBeaconBlockRoot"]))
    if "requestsHash" in h: f.append(hb(h["requestsHash"]))
    return "0x" + keccak(rlp_enc(f)).hex()

# ---- Merkle Patricia proof walk
def _nibbles(b): return [n for x in b for n in (x >> 4, x & 15)]
def _hp(b):
    n = _nibbles(b); leaf = n[0] >= 2
    return (n[2:] if n[0] % 2 == 0 else n[1:]), leaf
def mpt_get(root, key, proof):
    """Walk proof (list of RLP node bytes) from root for key (bytes). Return the value bytes or None when the proof
    shows absence. Raises when a node hash does not match."""
    path = _nibbles(keccak(key)); want = root; i = 0
    for k, node in enumerate(proof):
        if len(node) >= 32:
            assert keccak(node) == want, f"node {k} hash mismatch"
        else:
            assert node == want, f"inline node {k} mismatch"
        d = rlp_dec(node)
        if len(d) == 17:
            if i == len(path): return d[16] or None
            nxt = d[path[i]]; i += 1
            if nxt == b"": assert k == len(proof) - 1; return None
            want = nxt if isinstance(nxt, bytes) else rlp_enc(nxt)
        else:
            p, leaf = _hp(d[0])
            if path[i:i+len(p)] != p:
                assert k == len(proof) - 1; return None
            i += len(p)
            if leaf:
                assert i == len(path); return d[1]
            want = d[1] if isinstance(d[1], bytes) else rlp_enc(d[1])
    raise AssertionError("proof ended early")

def verify_account(state_root, addr, proof_json):
    """Return dict(nonce,balance,storageRoot,codeHash) proven for addr, or None when proven absent."""
    v = mpt_get(hb(state_root), hb(addr), [hb(x) for x in proof_json["accountProof"]])
    if v is None: return None
    n, bal, sr, ch = rlp_dec(v)
    return {"nonce": int.from_bytes(n, "big"), "balance": int.from_bytes(bal, "big"), "storageRoot": "0x" + sr.hex(), "codeHash": "0x" + ch.hex()}
def verify_storage(storage_root, slot_hex, sp):
    v = mpt_get(hb(storage_root), hb(slot_hex).rjust(32, b"\0"), [hb(x) for x in sp["proof"]])
    return 0 if v is None else int.from_bytes(rlp_dec(v), "big")
EMPTY_CODE = "0x" + keccak(b"").hex()
FE_CODE = "0x" + keccak(b"\xfe").hex()
EMPTY_ROOT = "0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
def save(name, obj):
    json.dump(obj, open(os.path.join(W, "raw", name), "w"), indent=1)

def rpc_batch(url, calls, timeout=60, chunk=32):
    """calls: list of (method, params). Returns results in order; raises on any error."""
    res = []
    for i in range(0, len(calls), chunk):
        part = calls[i:i + chunk]
        body = json.dumps([{"jsonrpc": "2.0", "id": k, "method": m, "params": p} for k, (m, p) in enumerate(part)])
        for t in range(4):
            p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json", "--data", body, url], capture_output=True, text=True)
            try:
                j = json.loads(p.stdout); assert isinstance(j, list) and all("result" in x for x in j)
                j.sort(key=lambda x: x["id"]); res += [x["result"] for x in j]; break
            except Exception:
                if t == 3: res += [rpc(url, m, pp) for m, pp in part]
                else: time.sleep(2 * (t + 1))
    return res
