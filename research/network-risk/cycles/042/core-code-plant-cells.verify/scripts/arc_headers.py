#!/usr/bin/env python3
"""Fetch Arc block headers spread over a block range, rebuild each header hash from its fields
(RLP + keccak256) and report baseFeePerGas and gasLimit. Read-only RPC. Usage: arc_headers.py OUTDIR"""
import json, sys, urllib.request, os
import sha3

RPC = "https://rpc.mainnet.arc.io"
out = sys.argv[1]

def rpc(method, params):
    req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["result"]

def enc_len(n, off):
    if n < 56:
        return bytes([off + n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(b)]) + b

def rlp(x):
    if isinstance(x, list):
        body = b"".join(rlp(i) for i in x)
        return enc_len(len(body), 0xC0) + body
    if len(x) == 1 and x[0] < 0x80:
        return x
    return enc_len(len(x), 0x80) + x

def raw(h):
    return bytes.fromhex(h[2:])

def num(h):
    v = int(h, 16)
    return b"" if v == 0 else v.to_bytes((v.bit_length() + 7) // 8, "big")

def header_hash(b):
    f = [raw(b["parentHash"]), raw(b["sha3Uncles"]), raw(b["miner"]), raw(b["stateRoot"]), raw(b["transactionsRoot"]),
         raw(b["receiptsRoot"]), raw(b["logsBloom"]), num(b["difficulty"]), num(b["number"]), num(b["gasLimit"]),
         num(b["gasUsed"]), num(b["timestamp"]), raw(b["extraData"]), raw(b["mixHash"]), raw(b["nonce"])]
    for k, kind in [("baseFeePerGas", "n"), ("withdrawalsRoot", "r"), ("blobGasUsed", "n"), ("excessBlobGas", "n"),
                    ("parentBeaconBlockRoot", "r"), ("requestsHash", "r")]:
        if k in b and b[k] is not None:
            f.append(num(b[k]) if kind == "n" else raw(b[k]))
    return "0x" + sha3.keccak_256(rlp(f)).hexdigest()

latest = int(rpc("eth_blockNumber", []), 16)
rows = []
N = 24
for i in range(N):
    n = latest - i * (latest // N)
    if n < 1:
        break
    b = rpc("eth_getBlockByNumber", [hex(n), False])
    with open(os.path.join(out, "block_%d.json" % n), "w") as fh:
        json.dump(b, fh)
    rows.append({"number": n, "timestamp": int(b["timestamp"], 16), "baseFeePerGas": int(b["baseFeePerGas"], 16),
                 "gasLimit": int(b["gasLimit"], 16), "gasUsed": int(b["gasUsed"], 16),
                 "hash": b["hash"], "rebuilt": header_hash(b), "hashMatches": header_hash(b) == b["hash"]})
json.dump({"rpc": RPC, "latest": latest, "rows": rows}, open(os.path.join(out, "summary.json"), "w"), indent=1)
for r in rows:
    print(r["number"], r["timestamp"], "baseFee gwei", r["baseFeePerGas"] / 1e9, "gasLimit", r["gasLimit"], "used", r["gasUsed"], "hash ok", r["hashMatches"])
print("min base fee wei", min(r["baseFeePerGas"] for r in rows), "max", max(r["baseFeePerGas"] for r in rows),
      "all hashes rebuilt", all(r["hashMatches"] for r in rows))
