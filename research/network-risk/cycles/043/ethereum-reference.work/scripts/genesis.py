"""Decode the mainnet genesis allocation from two client sources, check that no account carries code,
nonce or storage, compute the state root of each allocation, and compare it with block 0."""
import json, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ethlib import keccak, rlp_encode, rlp_decode, trie_root, EMPTY_CODE, EMPTY_TRIE, header_hash

def go_string(src, name):
    """Return the bytes of the Go interpreted string constant `name`."""
    raw = open(src, "rb").read()
    start = raw.index(b"const " + name.encode() + b" = \"") + len(b"const " + name.encode() + b" = \"")
    out = bytearray(); i = start
    simple = {ord("a"): 7, ord("b"): 8, ord("f"): 12, ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("v"): 11, ord("\\"): 92, ord('"'): 34, ord("'"): 39}
    while True:
        c = raw[i]
        if c == 0x22: break
        if c != 0x5C:
            out.append(c); i += 1; continue
        e = raw[i + 1]
        if e == ord("x"): out.append(int(raw[i + 2:i + 4], 16)); i += 4
        elif e == ord("u"): out += chr(int(raw[i + 2:i + 6], 16)).encode("utf-8"); i += 6
        elif e == ord("U"): out += chr(int(raw[i + 2:i + 10], 16)).encode("utf-8"); i += 10
        elif e in simple: out.append(simple[e]); i += 2
        elif 0x30 <= e <= 0x37: out.append(int(raw[i + 1:i + 4], 8)); i += 4
        else: raise ValueError("escape %r" % raw[i:i + 4])
    return bytes(out)

def summarise(accts):
    """accts: list of (addr20 bytes, balance int, nonce int, code bytes, storage dict)."""
    with_code = [a.hex() for a, b, n, c, s in accts if c]
    with_nonce = [a.hex() for a, b, n, c, s in accts if n]
    with_storage = [a.hex() for a, b, n, c, s in accts if s]
    pairs = []
    for a, b, n, c, s in accts:
        if c or s: raise SystemExit("account with code or storage: state root needs more work")
        bal = b.to_bytes((b.bit_length() + 7) // 8, "big"); nn = n.to_bytes((n.bit_length() + 7) // 8, "big")
        pairs.append((keccak(a), rlp_encode([nn, bal, EMPTY_TRIE, EMPTY_CODE])))
    return {"accounts": len(accts), "withCode": with_code, "withNonce": with_nonce, "withStorage": with_storage,
            "totalWei": sum(b for _, b, _, _, _ in accts), "stateRoot": "0x" + trie_root(pairs).hex(),
            "lowAddresses": sorted(a.hex() for a, *_ in accts if int.from_bytes(a, "big") < 0x10000)}

geth_src, reth_json, block0_json, out = sys.argv[1:5]
res = {}
items = rlp_decode(go_string(geth_src, "mainnetAllocData"))
accts = []
for it in items:
    addr = it[0].rjust(20, b"\0"); bal = int.from_bytes(it[1], "big")
    nonce, code, slots = 0, b"", {}
    if len(it) > 2:
        nonce = int.from_bytes(it[2][0], "big"); code = it[2][1]; slots = {k: v for k, v in it[2][2]}
    accts.append((addr, bal, nonce, code, slots))
res["geth"] = summarise(accts)

g = json.load(open(reth_json))
accts = []
for a, v in g["alloc"].items():
    accts.append((bytes.fromhex(a[2:] if a.startswith("0x") else a).rjust(20, b"\0"), int(v.get("balance", "0"), 0),
                  int(str(v.get("nonce", "0")), 0), bytes.fromhex(v.get("code", "0x")[2:]), v.get("storage") or {}))
res["reth"] = summarise(accts)
res["reth"]["topLevelKeys"] = sorted(g.keys())

b0 = json.load(open(block0_json))["result"]
res["block0"] = {"stateRoot": b0["stateRoot"], "hash": b0["hash"], "recomputedHash": "0x" + header_hash(b0).hex()}
res["sameRootGethAlloc"] = res["geth"]["stateRoot"] == b0["stateRoot"]
res["sameRootRethAlloc"] = res["reth"]["stateRoot"] == b0["stateRoot"]
json.dump(res, open(out, "w"), indent=1)
for k in ("geth", "reth"):
    r = res[k]; print(k, r["accounts"], "accounts, with code", len(r["withCode"]), "with nonce", len(r["withNonce"]), "with storage", len(r["withStorage"]), "total", r["totalWei"], r["stateRoot"], "low", r["lowAddresses"])
print("block0", res["block0"], res["sameRootGethAlloc"], res["sameRootRethAlloc"])
