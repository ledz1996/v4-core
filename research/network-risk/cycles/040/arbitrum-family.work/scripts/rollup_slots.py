"""Find the storage slots of the rollup proxy that hold latestConfirmed, wasmModuleRoot and the whitelist flag by
scanning slots 0..399 at the pinned block of raw/rollup-<chain>.json, then prove them with tools/opdiff/anchor.py logic
against the pinned header and compare that header with the second provider (hash recomputed from the RLP on both)."""
import sys; from lib import *
import anchor
from rollup_state import R
for cid in sys.argv[1:]:
    st = json.load(open(os.path.join(RAW, f"rollup-{cid}.json"))); c = R[cid]; num = st["header"]["number"]
    vals = {}
    for i in range(0, 400):
        vals[i] = rpc(c["parent"], "eth_getStorageAt", [c["rollup"], hex(i), num])
    want = {"latestConfirmed": st["views"]["latestConfirmed()"], "wasmModuleRoot": st["views"]["wasmModuleRoot()"]}
    found = {k: [i for i, v in vals.items() if v.lower() == w.lower()] for k, w in want.items()}
    nonzero = {i: v for i, v in vals.items() if int(v, 16)}
    res = {"chainId": cid, "block": int(num, 16), "found": found, "nonzeroSlots": nonzero}
    slots = sorted(set(sum(found.values(), [])))
    # proof against the header's state root
    head = st["header"]; root = hx(head["stateRoot"])
    assert header_hash(head) == head["hash"]
    h2 = rpc(c["second"], "eth_getBlockByNumber", [num, False])
    res["second"] = {"rpc": c["second"], "client": rpc(c["second"], "web3_clientVersion", []), "hash": h2["hash"],
                     "hashRecomputed": header_hash(h2), "sameStateRoot": h2["stateRoot"] == head["stateRoot"]}
    slot_hex = ["0x" + format(s, "064x") for s in nonzero]
    try: pr = rpc(c["parent"], "eth_getProof", [c["rollup"], slot_hex, num]); res["proofFrom"] = c["parent"]
    except Exception as e:
        res["proofFromPrimaryError"] = str(e)[:200]
        pr = rpc(c["second"], "eth_getProof", [c["rollup"], slot_hex, num]); res["proofFrom"] = c["second"]
    acct = anchor.verify_proof(root, hx(c["rollup"]), [hx(x) for x in pr["accountProof"]])
    fields, _ = anchor.rlp_decode(acct); sroot = fields[2]
    res["account"] = {"storageRoot": "0x" + sroot.hex(), "codeHash": "0x" + fields[3].hex(), "codeMatches": keccak(hx(st["code"])) == fields[3]}
    res["proven"] = {}
    for s, sp in zip(slot_hex, pr["storageProof"]):
        v = anchor.verify_proof(sroot, hx(s), [hx(x) for x in sp["proof"]])
        proven = int.from_bytes(anchor.rlp_decode(v)[0], "big") if v else 0
        res["proven"][int(s, 16)] = {"proven": hex(proven), "equalsGetStorageAt": proven == int(vals[int(s, 16)], 16)}
    res["proofRaw"] = pr
    save(f"rollup-slots-{cid}.json", res)
    print(cid, "block", int(num, 16), "found", found, "second", res["second"]["hash"] == head["hash"], res["second"]["hashRecomputed"] == head["hash"], res["second"]["client"],
          "allProven", all(x["equalsGetStorageAt"] for x in res["proven"].values()), len(res["proven"]), "codeMatches", res["account"]["codeMatches"])
    for i, v in nonzero.items(): print("   slot", i, v)
