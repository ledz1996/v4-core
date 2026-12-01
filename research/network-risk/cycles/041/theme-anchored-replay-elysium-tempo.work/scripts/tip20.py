"""Tempo: for each captured block, prove the PoolManager's balance word in every TIP-20 precompile whose Transfer logs
name the PoolManager, and in each transaction's fee token, at block N-1 and N, and compare the change with the logs.
The balance slot is found as keccak(pad(PoolManager) . p) for the mapping position p in 0..63 that the node's
prestateTracer (diffMode) lists for that token; its value is then taken only from proofs.
  tip20.py <capture.json> ...   writes ../raw/4217/tip20_<block>.json and prints one line each"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mpt, verify
from rpc import rpc
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools", "opdiff")); import anchor
U = ["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"]
TRANSFER = "0x" + mpt.keccak(b"Transfer(address,address,uint256)").hex()
def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def prove(root, addr, key, pr):
    ap = [hx(x) for x in pr["accountProof"]]
    a1 = mpt.walk_proof(root, mpt.nib(mpt.keccak(addr)), ap); a2 = anchor.verify_proof(root, addr, ap)
    assert a1 == a2 and a1, "account proof"
    sroot = mpt.dec(a1)[2]
    sp = pr["storageProof"][0]; p = [hx(x) for x in sp["proof"]]
    v1 = mpt.walk_proof(sroot, mpt.nib(mpt.keccak(key)), p); v2 = anchor.verify_proof(sroot, key, p) if p else b""
    assert v1 == v2, "storage verifiers disagree"
    v = int.from_bytes(mpt.dec(v1), "big") if v1 else 0
    assert v == int(sp["value"], 16), "value field"
    return v
for path in sys.argv[1:]:
    cap = json.load(open(path)); n = cap["end"]; pm = cap["pm"].lower(); pmb = hx(pm)
    blk = cap["blocks"][-1]; rcs = blk["receipts"]
    diff = rpc(U, "debug_traceBlockByNumber", [hex(n), {"tracer": "prestateTracer", "tracerConfig": {"diffMode": True}}], 60)[0]
    tokens = {}
    for i, rc in enumerate(rcs):
        if hex(i) and str(i) not in blk["calls"]: continue
        for l in rc["logs"]:
            if l["topics"][0] == TRANSFER and len(l["topics"]) == 3:
                fr, to = "0x" + l["topics"][1][-40:], "0x" + l["topics"][2][-40:]
                d = int(l["data"][:66], 16)
                if pm in (fr, to): tokens.setdefault(l["address"].lower(), 0); tokens[l["address"].lower()] += d if to == pm else -d
        ft = blk["block"]["transactions"][i].get("feeToken")
        if ft: tokens.setdefault(ft.lower(), 0)
    res = {"block": n, "tokens": {}, "clientVersion": rpc(U, "web3_clientVersion", [])[0]}
    for t, logged in tokens.items():
        keys = set()
        for x in diff:
            for side in ("pre", "post"):
                for a, v in ((x.get("result") or {}).get(side) or {}).items():
                    if a.lower() == t: keys.update((v.get("storage") or {}).keys())
        slot = None
        for p in range(64):
            k = "0x" + mpt.keccak(pmb.rjust(32, b"\0") + p.to_bytes(32, "big")).hex()
            if k in keys: slot = (p, k); break
        if slot is None:
            res["tokens"][t] = {"logged": logged, "slot": None, "note": "no PoolManager balance slot of this token among the keys the block touched"}; continue
        vals = {}
        for tag, b in (("pre", n - 1), ("post", n)):
            hdr = cap[tag]["header"]
            pr = rpc(U, "eth_getProof", [t, [slot[1]], hex(b)], 40)[0]
            vals[tag] = prove(hx(hdr["stateRoot"]), hx(t), hx(slot[1]), pr)
        res["tokens"][t] = {"logged": logged, "mappingPosition": slot[0], "slot": slot[1], "pre": vals["pre"], "post": vals["post"],
                            "provenDelta": vals["post"] - vals["pre"], "equal": vals["post"] - vals["pre"] == logged}
    json.dump(res, open(os.path.join(os.path.dirname(path), f"tip20_{n}.json"), "w"), indent=1)
    print(json.dumps(res), flush=True)
