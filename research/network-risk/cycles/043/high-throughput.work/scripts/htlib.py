"""Small JSON-RPC, RLP and keccak helpers for the high-throughput unit, cycle 43. No third-party imports except sha3."""
import json, subprocess, time
import sha3

def keccak(b: bytes) -> bytes:
    k = sha3.keccak_256(); k.update(b); return k.digest()

def rlp_enc(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return _len(len(x), 0x80) + x
    out = b"".join(rlp_enc(i) for i in x)
    return _len(len(out), 0xC0) + out

def _len(n, off):
    if n < 56: return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(b)]) + b

def rlp_dec(b):
    item, rest = _dec(b)
    assert rest == b"", "trailing bytes"
    return item

def _dec(b):
    p = b[0]
    if p < 0x80: return b[:1], b[1:]
    if p < 0xB8: n = p - 0x80; return b[1:1 + n], b[1 + n:]
    if p < 0xC0:
        ll = p - 0xB7; n = int.from_bytes(b[1:1 + ll], "big"); return b[1 + ll:1 + ll + n], b[1 + ll + n:]
    if p < 0xF8: n = p - 0xC0; body, rest = b[1:1 + n], b[1 + n:]
    else:
        ll = p - 0xF7; n = int.from_bytes(b[1:1 + ll], "big"); body, rest = b[1 + ll:1 + ll + n], b[1 + ll + n:]
    out = []
    while body:
        it, body = _dec(body); out.append(it)
    return out, rest

def h2b(h): 
    h = h[2:] if h.startswith("0x") else h
    if len(h) % 2: h = "0" + h
    return bytes.fromhex(h)

def qty(h):
    """hex quantity to minimal big-endian bytes"""
    n = int(h, 16)
    return b"" if n == 0 else n.to_bytes((n.bit_length() + 7) // 8, "big")

def rpc(url, method, params, timeout=40, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    last = None
    for i in range(tries):
        p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json", "--data-binary", "@-", url], input=body.encode(), capture_output=True)
        try:
            return json.loads(p.stdout)
        except Exception as e:
            last = (p.stdout[:200], p.stderr[:200]); time.sleep(1 + i)
    return {"error": {"message": "no json", "raw": str(last)}}

def batch(url, calls, timeout=60, chunk=100):
    out = []
    for i in range(0, len(calls), chunk):
        part = calls[i:i + chunk]
        body = json.dumps([{"jsonrpc": "2.0", "id": j, "method": m, "params": p} for j, (m, p) in enumerate(part)])
        for t in range(3):
            p = subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", "-H", "content-type: application/json", "--data-binary", "@-", url], input=body.encode(), capture_output=True)
            try:
                r = json.loads(p.stdout)
                if isinstance(r, list):
                    r.sort(key=lambda x: x.get("id", 0)); out += r; break
                raise ValueError(str(r)[:200])
            except Exception as e:
                if t == 2: out += [{"error": {"message": "batch failed: " + str(e)[:150]}}] * len(part)
                time.sleep(1 + t)
    return out

HDR = ["parentHash", "sha3Uncles", "miner", "stateRoot", "transactionsRoot", "receiptsRoot", "logsBloom"]
def header_hash(h):
    f = [h2b(h[k]) for k in HDR]
    f += [qty(h["difficulty"]), qty(h["number"]), qty(h["gasLimit"]), qty(h["gasUsed"]), qty(h["timestamp"]), h2b(h["extraData"]), h2b(h["mixHash"]), h2b(h["nonce"])]
    if "baseFeePerGas" in h: f.append(qty(h["baseFeePerGas"]))
    if "withdrawalsRoot" in h: f.append(h2b(h["withdrawalsRoot"]))
    if "blobGasUsed" in h: f += [qty(h["blobGasUsed"]), qty(h["excessBlobGas"])]
    if "parentBeaconBlockRoot" in h: f.append(h2b(h["parentBeaconBlockRoot"]))
    if "requestsHash" in h: f.append(h2b(h["requestsHash"]))
    return "0x" + keccak(rlp_enc(f)).hex()
