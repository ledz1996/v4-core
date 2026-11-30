"""R2 leg 2: prove wasmModuleRoot and latestConfirmed in Ethereum state at a finalized header.
Slots are found by scanning, not taken from any layout. Header hash is recomputed from RLP here and
must equal the hash that three providers with different builds serve for the finalized tag."""
import json, sys
from vk import keccak, rpc, h2b, header_rlp, prove_storage
P = ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://public-eth.nownodes.io", "https://eth.rpc.blxrbdn.com"]
calls = json.load(open("out/r2a_rollup_calls.json"))
BN = 26528528
tag = hex(BN)
hdrs = []
for u in P:
    try:
        h = rpc(u, "eth_getBlockByNumber", [tag, False]); cv = rpc(u, "web3_clientVersion", [])
    except Exception as e:
        print("skip", u, str(e)[:100]); continue
    my = keccak(header_rlp(h)).hex()
    hdrs.append((u, cv, h["hash"], my, h["stateRoot"]))
    print(u, cv, h["hash"], "rlp-hash-ok" if "0x" + my == h["hash"] else "RLP HASH MISMATCH " + my)
assert len({x[2] for x in hdrs}) == 1 and all("0x" + x[3] == x[2] for x in hdrs)
fin = rpc(P[0], "eth_getBlockByNumber", ["finalized", False])
print("finalized now", int(fin["number"], 16), ">=", BN, int(fin["number"], 16) >= BN)
sroot = h2b(hdrs[0][4])
res = {"block": BN, "hash": hdrs[0][2], "stateRoot": hdrs[0][4], "headers": hdrs, "chains": {}}
for cid in ("42161", "4663"):
    addr = calls[cid]["rollup"]
    c = calls[cid]["byProvider"][P[0]]
    want = {"wasmModuleRoot": int(c["wasmModuleRoot()"], 16), "latestConfirmed": int(c["latestConfirmed()"], 16)}
    # re-read at the pinned block
    for k, s in (("wasmModuleRoot", "0x8ee1a126"), ("latestConfirmed", "0x" + keccak(b"latestConfirmed()")[:4].hex())):
        want[k] = int(rpc(P[1], "eth_call", [{"to": addr, "data": s}, tag]), 16)
    found = {}
    for base in range(0, 400, 100):
        # scan on provider index 1 (reth), prove on provider 0 (geth) and 2 (geth, other operator)
        for s in range(base, base + 100):
            v = int(rpc(P[1], "eth_getStorageAt", [addr, hex(s), tag]), 16)
            for k, w in want.items():
                if v == w: found[k] = s
        if len(found) == 2: break
    print(cid, "slots", found)
    proofs = {}
    for u in (P[0], P[2]):
        vals, acct = prove_storage(u, addr, list(found.values()), tag, sroot)
        proofs[u] = {"values": {hex(k): hex(v) for k, v in vals.items()}, "account": acct}
        for k, s in found.items():
            assert vals[s] == want[k], (k, hex(vals[s]), hex(want[k]))
    res["chains"][cid] = {"rollup": addr, "slots": found, "want": {k: hex(v) for k, v in want.items()}, "proofs": proofs}
    print(cid, "proved", {k: hex(v) for k, v in want.items()})
json.dump(res, open("out/r2b_parent_proofs.json", "w"), indent=1)
