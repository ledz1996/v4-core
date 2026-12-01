"""Rebuild the transactions root of each block from the transaction fields, check every transaction hash,
and recover the signer of the named transactions from their signatures with secp256k1 written out here.
usage: senders.py <scripts dir> <raw dir> <name> <block:txhash,...>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]; name = sys.argv[3]
want = [x.split(":") for x in sys.argv[4].split(",")]
P = 2**256 - 2**32 - 977; N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0: return None
        l = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else: l = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (l * l - a[0] - b[0]) % P
    return (x, (l * (a[0] - x) - a[1]) % P)
def mul(k, p):
    r = None
    while k:
        if k & 1: r = add(r, p)
        p = add(p, p); k >>= 1
    return r
def recover(h, r, s, par):
    y = pow((pow(r, 3, P) + 7) % P, (P + 1) // 4, P)
    if y & 1 != par: y = P - y
    R = (r, y); ri = pow(r, -1, N); z = int.from_bytes(h, "big")
    Q = add(mul(s * ri % N, R), mul((-z * ri) % N, G))
    return "0x" + keccak(Q[0].to_bytes(32, "big") + Q[1].to_bytes(32, "big"))[12:].hex()
def al(t): return [[h2b(a["address"]), [h2b(k) for k in a["storageKeys"]]] for a in t.get("accessList", [])]
def enc(t):
    ty = int(t["type"], 16); to = h2b(t["to"]) if t["to"] else b""
    q = lambda k: q2b(t[k])
    sig = [q2b(t.get("yParity", t["v"])), q("r"), q("s")]
    if ty == 0:
        base = [q("nonce"), q("gasPrice"), q("gas"), to, q("value"), h2b(t["input"])]
        v = int(t["v"], 16)
        if v in (27, 28): signing = rlp(base); par = v - 27
        else:
            cid = (v - 35) // 2; par = (v - 35) % 2; signing = rlp(base + [q2b(hex(cid)), b"", b""])
        return rlp(base + [q("v"), q("r"), q("s")]), signing, par
    if ty == 1: body = [q("chainId"), q("nonce"), q("gasPrice"), q("gas"), to, q("value"), h2b(t["input"]), al(t)]
    elif ty == 2: body = [q("chainId"), q("nonce"), q("maxPriorityFeePerGas"), q("maxFeePerGas"), q("gas"), to, q("value"), h2b(t["input"]), al(t)]
    elif ty == 3: body = [q("chainId"), q("nonce"), q("maxPriorityFeePerGas"), q("maxFeePerGas"), q("gas"), to, q("value"), h2b(t["input"]), al(t), q("maxFeePerBlobGas"), [h2b(x) for x in t["blobVersionedHashes"]]]
    elif ty == 4:
        auth = [[q2b(a["chainId"]), h2b(a["address"]), q2b(a["nonce"]), q2b(a.get("yParity", a.get("v"))), q2b(a["r"]), q2b(a["s"])] for a in t["authorizationList"]]
        body = [q("chainId"), q("nonce"), q("maxPriorityFeePerGas"), q("maxFeePerGas"), q("gas"), to, q("value"), h2b(t["input"]), al(t), auth]
    else: raise ValueError(f"transaction type {ty}")
    pre = bytes([ty])
    return pre + rlp(body + sig), pre + rlp(body), int(t.get("yParity", t["v"]), 16)
res = []
for n, txh in want:
    n = int(n)
    b = None
    for ep in ("publicnode", "tenderly", "drpc"):
        try: b = rpc(ep, "eth_getBlockByNumber", [hex(n), True], timeout=120); src = ep; break
        except Exception as e: print("block", ep, n, "REFUSED", str(e)[:200])
    hh, _ = header_hash(b); assert "0x" + hh.hex() == b["hash"]
    proven = json.load(open(f"{out}/block_{n}.json"))["header"]["hash"]
    assert proven == b["hash"], "block hash differs from the one whose receipts root was rebuilt"
    pairs = []; signing = {}
    for i, t in enumerate(b["transactions"]):
        raw, sg, par = enc(t)
        assert "0x" + keccak(raw).hex() == t["hash"], (n, i, "transaction hash does not recompute")
        pairs.append((rlp(q2b(hex(i))), raw)); signing[t["hash"]] = (sg, par, t, i)
    root = trie_root(pairs)
    assert "0x" + root.hex() == b["transactionsRoot"], (n, "transactions root mismatch")
    sg, par, t, i = signing[txh]
    signer = recover(keccak(sg), int(t["r"], 16), int(t["s"], 16), par)
    assert signer == t["from"].lower(), (signer, t["from"])
    code_then = rpc("mevblocker", "eth_getCode", [signer, hex(n)]); code_now = rpc("publicnode", "eth_getCode", [signer, "finalized"])
    row = {"block": n, "tx": txh, "index": i, "type": int(t["type"], 16), "transactionsRootRebuiltFrom": len(pairs), "signerRecovered": signer, "to": t["to"], "selector": t["input"][:10], "value": int(t["value"], 16), "nonce": int(t["nonce"], 16),
           "signerCodeAtBlock": code_then, "signerCodeAtFinalized": code_now, "blockFrom": src}
    res.append(row); print(json.dumps(row))
json.dump(res, open(f"{out}/senders_{name}.json", "w"), indent=1)
