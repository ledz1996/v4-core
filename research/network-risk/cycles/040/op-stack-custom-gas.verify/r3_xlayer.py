"""R3: X Layer PoolManager code, owner and fee controller by Merkle proof, with my own walker.
Usage: r3_xlayer.py <proof rpc> <header rpc 2> <header rpc 3> <out.json> [block]"""
import sys, json, hashlib
import vlib as v
purl, h2url, h3url, out = sys.argv[1:5]
PM = "0x360e68faccca8ca495c1b759fd9eee466db9fb32"
ART = "/home/user/v4-core/out/PoolManager.sol/PoolManager.json"
res = {"proofRpc": purl, "builds": {u: v.rpc(u, "web3_clientVersion", []) for u in (purl, h2url, h3url)}}
slots = ["0x" + "%064x" % i for i in range(0, 7)]
# The proof provider serves proofs only at "latest". Take the proof first, hash its top node, and
# find the block whose header carries that state root. The node cannot choose a root that no header has.
import time
for attempt in range(8):
    p = v.rpc(purl, "eth_getProof", [PM, slots, "latest"])
    top = "0x" + v.k(v.hx(p["accountProof"][0])).hex()
    head = int(v.rpc(h2url, "eth_blockNumber", []), 16)
    bn = None
    for cand in range(head, head - 40, -1):
        hh = v.rpc(h2url, "eth_getBlockByNumber", [hex(cand), False])
        if hh and hh["stateRoot"] == top: bn = cand; break
    if bn is not None: break
    time.sleep(1)
assert bn is not None, "no header found with the state root the proof hashes to"
hdrs = {u: v.rpc(u, "eth_getBlockByNumber", [hex(bn), False]) for u in (purl, h2url, h3url)}
h = hdrs[h2url]
res["block"] = bn
res["headerHashRecomputed"] = "0x" + v.header_hash(h).hex()
res["headerHashServed"] = {u: x["hash"] for u, x in hdrs.items()}
res["stateRootServed"] = {u: x["stateRoot"] for u, x in hdrs.items()}
res["headerOk"] = all(x["hash"] == res["headerHashRecomputed"] for x in hdrs.values())
acct = v.prove_account(v.hx(h["stateRoot"]), v.hx(PM), p["accountProof"])
res["account"] = {"nonce": acct["nonce"], "balance": str(acct["balance"]), "storageRoot": "0x" + acct["storageRoot"].hex(), "codeHash": "0x" + acct["codeHash"].hex()}
vals = {}
for sp in p["storageProof"]:
    vals[int(sp["key"], 16)] = prove_val = v.prove_slot(acct["storageRoot"], int(sp["key"], 16).to_bytes(32, "big"), sp["proof"])
res["provenSlots"] = {str(kk): "0x%064x" % vv for kk, vv in sorted(vals.items())}
res["owner"] = "0x%040x" % vals[0]
res["protocolFeeController"] = "0x%040x" % vals[2]
codes = {}
for u in (purl, h2url, h3url):
    try: codes[u] = v.hx(v.rpc(u, "eth_getCode", [PM, hex(bn)]))
    except Exception as e: codes[u] = None; res.setdefault("codeErr", {})[u] = str(e)[:200]
res["code"] = {u: ({"len": len(c), "keccak": "0x" + v.k(c).hex(), "sha256": hashlib.sha256(c).hexdigest(), "keccakEqualsProvenCodeHash": v.k(c) == acct["codeHash"]} if c else None) for u, c in codes.items()}
code = next(c for c in codes.values() if c)
art = json.load(open(ART)); dep = v.hx(art["deployedBytecode"]["object"]); imm = art["deployedBytecode"]["immutableReferences"]
diff = [i for i in range(min(len(code), len(dep))) if code[i] != dep[i]]
spans = [(r["start"], r["start"] + r["length"]) for rs in imm.values() for r in rs]
outside = [i for i in diff if not any(a <= i < b for a, b in spans)]
res["artifact"] = {"path": ART, "sha256": hashlib.sha256(open(ART, "rb").read()).hexdigest(), "deployedLen": len(dep), "immutableSpans": spans,
                   "diffBytes": len(diff), "diffOutsideImmutables": len(outside),
                   "immutableWordOnChain": "0x" + code[spans[0][0]:spans[0][1]].hex()}
res["immutableIsSelf"] = int.from_bytes(code[spans[0][0]:spans[0][1]], "big") == int(PM, 16)
# owner account: code hash by proof too
OW = res["owner"]
po = v.rpc(purl, "eth_getProof", [OW, [], "latest"])
res["ownerProofRoot"] = "0x" + v.k(v.hx(po["accountProof"][0])).hex()
ho = None
hd = int(v.rpc(h2url, "eth_blockNumber", []), 16)
for cand in range(hd, hd - 60, -1):
    hh = v.rpc(h2url, "eth_getBlockByNumber", [hex(cand), False])
    if hh["stateRoot"] == res["ownerProofRoot"]: ho = hh; break
assert ho, "owner proof root not found in headers"
res["ownerProofBlock"] = int(ho["number"], 16)
assert v.header_hash(ho).hex() == ho["hash"][2:]
ao = v.prove_account(v.hx(ho["stateRoot"]), v.hx(OW), po["accountProof"])
oc = v.hx(v.rpc(purl, "eth_getCode", [OW, hex(bn)]))
res["ownerAccount"] = {"codeLen": len(oc), "codeKeccak": "0x" + v.k(oc).hex(), "provenCodeHash": "0x" + ao["codeHash"].hex() if ao else None, "match": bool(ao) and v.k(oc) == ao["codeHash"], "nonce": ao["nonce"] if ao else None}
json.dump(res, open(out, "w"), indent=1); print(json.dumps(res, indent=1))
