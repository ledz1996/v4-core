"""Premise of R1 (cleared[5]): which height does an Avalanche header's stateRoot commit to, and which trie
key holds a storage slot. Read-only. Writes out/avax_semantics.json."""
import json, time
from vlib import rpc, hx, account_from_proof, storage_from_proof, ProofError
PM = "0x06380c0e0912312b5150364b9dc4542ba0dbbc85"
A = "https://api.avax.network/ext/bc/C/rpc"; P = "https://avalanche-c-chain-rpc.publicnode.com"
out = dict(headerProvider=A, proofProvider=P, rows=[], keyRule=[])
bn = int(rpc(A, "eth_blockNumber", []), 16) - 40
for n in range(bn, bn + 8):
    H = rpc(A, "eth_getBlockByNumber", [hex(n), False]); S = int(H["settledHeight"], 16)
    row = dict(header=n, hash=H["hash"], stateRoot=H["stateRoot"], settledHeight=S, verifies={})
    for q in (S - 1, S, S + 1, n):
        try:
            res = rpc(P, "eth_getProof", [PM, ["0x0"], hex(q)])
            try: account_from_proof(hx(H["stateRoot"]), hx(PM), res["accountProof"]); row["verifies"][str(q)] = True
            except ProofError as e: row["verifies"][str(q)] = False
        except Exception as e: row["verifies"][str(q)] = "unanswered: " + str(e)[:60]
    out["rows"].append(row); print(n, S, row["verifies"], flush=True)
# key rule: a slot whose first byte is odd. Proof for the raw key and for the key with bit 248 cleared, same root.
H = None
for r in out["rows"]:
    if r["verifies"].get(str(r["settledHeight"])) is True: H = r
slot = int("6799664ec32eff3f7a364440e6b53f60d949efaf4d3734e3a7452b74c56f7c9b", 16)  # slot0 word of a pool, first byte 0x67
for label, k in (("raw key", slot), ("bit 248 cleared", slot & ~(1 << 248))):
    res = rpc(P, "eth_getProof", [PM, ["0x%064x" % k], hex(H["settledHeight"])])
    a = account_from_proof(hx(H["stateRoot"]), hx(PM), res["accountProof"])
    v = storage_from_proof(a["storageRoot"], k, res["storageProof"][0]["proof"])
    out["keyRule"].append(dict(key="0x%064x" % k, kind=label, provenWord=hex(v), valueFieldOfTheNode=res["storageProof"][0]["value"], height=H["settledHeight"], stateRoot=H["stateRoot"]))
    print(label, hex(v), res["storageProof"][0]["value"])
out["getStorageAtRawKey"] = rpc(A, "eth_getStorageAt", [PM, "0x%064x" % slot, hex(H["settledHeight"])])
out["readAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(out, open("out/avax_semantics.json", "w"), indent=1)
