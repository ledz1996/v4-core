"""Second reading of the precompile method list, from the shipped binary instead of the source: scan the
consensus-v61 replay.wasm (release asset, sha256 in the output) for embedded JSON ABI arrays, decode them, compute
each function selector, and compare with raw/precompile_selectors.json. Output raw/replay_abi.json.
Run: python3 -I scripts/replay_abi.py"""
import sys, os, re, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
def typ(i):
    t = i["type"]
    if t.startswith("tuple"): return "(" + ",".join(typ(c) for c in i["components"]) + ")" + t[5:]
    return t
def main():
    b = open(os.path.join(W, "dl/cv61/replay.wasm"), "rb").read(); dec = json.JSONDecoder(); abis = []
    for m in re.finditer(rb'\[\{"', b):
        s = b[m.start():m.start() + 200000]
        try: txt = s.decode("utf-8", "ignore"); v, n = dec.raw_decode(txt)
        except Exception: continue
        if isinstance(v, list) and v and all(isinstance(x, dict) and "type" in x for x in v): abis.append(v)
    sels = {}; per = []
    for v in abis:
        fn = {}
        for x in v:
            if x["type"] == "function":
                sig = x["name"] + "(" + ",".join(typ(i) for i in x["inputs"]) + ")"; fn[sig] = keccak(sig.encode())[:4].hex()
        if fn: per.append(fn); sels.update(fn)
    src = json.load(open(os.path.join(W, "raw/precompile_selectors.json")))["precompiles"]
    srcsel = {sel: (n, sig) for n, p in src.items() for sig, sel in p["methods"].items()}
    binsel = set(sels.values())
    matched = {}
    for n, p in src.items():
        want = set(p["methods"].values())
        matched[n] = any(set(f.values()) == want for f in per) if want else None
    erc = {"70a08231": "balanceOf(address)", "a9059cbb": "transfer(address,uint256)", "23b872dd": "transferFrom(address,address,uint256)", "095ea7b3": "approve(address,uint256)", "18160ddd": "totalSupply()"}
    out = {"file": "dl/cv61/replay.wasm", "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "abiArraysWithFunctions": len(per),
           "functionSelectorsInBinary": len(binsel), "sourceSelectors": len(srcsel),
           "sourceSelectorsMissingFromBinary": sorted(f"{srcsel[s][0]}.{srcsel[s][1]}" for s in set(srcsel) - binsel),
           "binarySelectorsNotInSource": sorted(sig for sig, s in sels.items() if s not in srcsel),
           "precompileAbiFoundWithSameSelectorSet": matched,
           "erc20SelectorsInBinaryAbis": sorted(erc[s] for s in binsel if s in erc),
           "literalCounts": {k: b.count(k.encode()) for k in ('"name":"balanceOf"', '"name":"getBalance"', '"name":"mintNativeToken"', '"name":"transfer"')}}
    save("replay_abi.json", out); print(json.dumps(out, indent=1))
main()
