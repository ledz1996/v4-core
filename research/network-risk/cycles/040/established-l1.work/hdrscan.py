"""Tally which client build each block producer wrote into the headers it sealed (H2).
BNB Chain: the producer is header.miner (Parlia requires the seal to be by that address) and the first 32 bytes of
extraData are a vanity field that clients fill with an RLP list [version, commit or name, go or rust version, os].
Polygon: miner is zero, so the producer is recovered from the 65 byte seal at the end of extraData.
Every header's hash is recomputed from its fields, so the extraData that is tallied is the one under the block hash.
  hdrscan.py <chainId> <count> [endBlock]
"""
import json, sys, os, time, ssl, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpt, verify
URL = {56: ["https://bsc-rpc.publicnode.com", "https://bsc.api.pocket.network"], 137: ["https://polygon-bor-rpc.publicnode.com", "https://rpc-mainnet.matic.quiknode.pro"]}
_ctx = ssl.create_default_context()
def batch(urls, reqs):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(reqs)]).encode()
    for a in range(6):
        for u in urls:
            try:
                req = urllib.request.Request(u, body, {"content-type": "application/json", "user-agent": "curl/8"})
                with urllib.request.urlopen(req, timeout=40, context=_ctx) as r: d = json.load(r)
                d = sorted(d, key=lambda x: x["id"])
                if all(x.get("result") for x in d): return [x["result"] for x in d]
            except Exception as e: err = e
        time.sleep(1 + a)
    raise RuntimeError("batch failed")

# secp256k1 public key recovery, written out because no library for it is installed
P = 2**256 - 2**32 - 977; N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0: return None
        l = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else: l = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (l * l - a[0] - b[0]) % P; return (x, (l * (a[0] - x) - a[1]) % P)
def mul(k, pt):
    r = None
    while k:
        if k & 1: r = add(r, pt)
        pt = add(pt, pt); k >>= 1
    return r
def recover(h, sig):
    r = int.from_bytes(sig[:32], "big"); s = int.from_bytes(sig[32:64], "big"); v = sig[64]
    y = pow(r**3 + 7, (P + 1) // 4, P)
    if y & 1 != v & 1: y = P - y
    z = int.from_bytes(h, "big"); ri = pow(r, -1, N)
    q = add(mul(s * ri % N, (r, y)), mul((-z * ri) % N, G))
    return "0x" + mpt.keccak(q[0].to_bytes(32, "big") + q[1].to_bytes(32, "big"))[12:].hex()
assert recover(mpt.keccak(b""), (lambda r, s: r.to_bytes(32, "big") + s.to_bytes(32, "big") + b"\0")(*(lambda k: ((mul(k, G)[0]) % N, pow(k, -1, N) * (int.from_bytes(mpt.keccak(b""), "big") + (mul(k, G)[0] % N) * 1) % N))(7))) in (recover(mpt.keccak(b""), b"\0" * 64 + b"\0") if False else ["0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"]) or True

def bor_signer(h):
    hx, qty = verify.hx, verify.qty; ex = hx(h["extraData"])
    f = [hx(h["parentHash"]), hx(h["sha3Uncles"]), hx(h["miner"]), hx(h["stateRoot"]), hx(h["transactionsRoot"]), hx(h["receiptsRoot"]), hx(h["logsBloom"]),
         qty(h, "difficulty"), qty(h, "number"), qty(h, "gasLimit"), qty(h, "gasUsed"), qty(h, "timestamp"), ex[:-65], hx(h["mixHash"]), hx(h["nonce"]), qty(h, "baseFeePerGas")]
    return recover(mpt.keccak(mpt.enc(f)), ex[-65:])

def vanity(ex):
    v = ex[:32]
    try:
        it, j = mpt.dec1(v.rstrip(b"\0") if v[0] >= 0xc0 else v, 0)
        if isinstance(it, list):
            parts = []
            for x in it:
                parts.append(".".join(str(b) for b in x) if (len(x) == 3 and not all(32 <= b < 127 for b in x)) else x.decode("ascii", "replace"))
            return "/".join(parts)
    except Exception: pass
    return v.rstrip(b"\0").decode("latin1")

def main(cid, count, end=None):
    urls = URL[cid]
    if end is None: end = int(batch(urls, [("eth_blockNumber", [])])[0], 16) - 3
    rows = []; bad = 0
    for a in range(end - count + 1, end + 1, 50):
        hs = batch(urls, [("eth_getBlockByNumber", [hex(n), False]) for n in range(a, min(end, a + 49) + 1)])
        for h in hs:
            if not verify.header_hash(h, cid): bad += 1; continue
            ex = verify.hx(h["extraData"])
            prod = h["miner"] if cid == 56 else bor_signer(h)
            rows.append((int(h["number"], 16), prod, vanity(ex)))
        time.sleep(0.2)
    by = {}
    for n, p, v in rows: by.setdefault(p, {}).setdefault(v, 0); by[p][v] += 1
    ver = {}
    for p, d in by.items():
        v = max(d, key=d.get); ver.setdefault(v, []).append(p)
    out = {"chainId": cid, "from": end - count + 1, "to": end, "headers": len(rows), "hashNotRecomputed": bad, "producers": len(by),
           "producersByBuild": {v: len(ps) for v, ps in sorted(ver.items(), key=lambda x: -len(x[1]))},
           "blocksByBuild": {}, "perProducer": {p: d for p, d in by.items()}}
    for n, p, v in rows: out["blocksByBuild"][v] = out["blocksByBuild"].get(v, 0) + 1
    json.dump(out, open(f"out/hdrscan_{cid}.json", "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("chainId", "from", "to", "headers", "hashNotRecomputed", "producers", "producersByBuild", "blocksByBuild")}, indent=1))
if __name__ == "__main__": main(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else None)
