"""cleared[4] by another route: eth_getCode from providers the researcher did not use for code, hashed with the
verifier's keccak, against the codeHash proven in the verifier's own account proofs, against the review's build
file with the immutable set, and against the bytes in the researcher's captures. Writes out/code_identity.json."""
import json, glob, hashlib, os, sys
sys.dont_write_bytecode = True
from vlib import keccak, hx, rpc
W = "../established-l1.work"
build = json.load(open("../../../build/PoolManager.json"))
mine = {56: json.load(open("out/56-live2.json"))[0], 137: json.load(open("out/137-live1.json"))[0], 43114: [r for r in json.load(open("out/43114-hist.json")) if r.get("ok")][0]}
other = {137: "https://polygon.gateway.tenderly.co", 56: "https://bsc.blockrazor.xyz", 43114: "https://avalanche.api.onfinality.io/public/ext/bc/C/rpc"}
pm = {137: "0x67366782805870060151383f4bbff9dab53e5cd6", 56: "0x28e2ea090877bf75740558f6bfb36a5ffee9e9df", 43114: "0x06380c0e0912312b5150364b9dc4542ba0dbbc85"}
res = {}
for cid in (137, 56, 43114):
    code = hx(rpc(other[cid], "eth_getCode", [pm[cid], "latest"]))
    kc = keccak(code).hex(); proven = mine[cid]["account"]["codeHash"]
    ref = bytearray(hx(build["runtime"]))
    for refs in build["immutableReferences"].values():
        for r in refs: ref[r["start"]:r["start"] + r["length"]] = hx(pm[cid]).rjust(32, b"\0")
    theirs = json.load(open(sorted(glob.glob(f"{W}/raw/{cid}/*.json"))[0]))["code"]
    res[cid] = dict(endpoint=other[cid], len=len(code), keccak=kc, provenCodeHashInMyProofs=proven, equalProven=kc == proven, equalBuildWithImmutable=bytes(ref) == code,
                    equalResearcherCapture=hx(theirs) == code, immutableOffsets=[r["start"] for refs in build["immutableReferences"].values() for r in refs], sha256=hashlib.sha256(code).hexdigest())
    print(cid, res[cid])
json.dump(res, open("out/code_identity.json", "w"), indent=1)
