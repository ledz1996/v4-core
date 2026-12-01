"""Decode the registry genesis files (zstd with the registry dictionary) and the Base client's genesis into raw/genesis/<chain>.json.
usage: python3 -I scripts/genesis_decode.py"""
import sys, os, json, hashlib
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(W, "dl", "pylib"))
import zstandard
G = os.path.join(W, "dl", "git")
reg = os.path.join(G, "superchain-registry", "superchain", "extra")
d = zstandard.ZstdCompressionDict(open(os.path.join(reg, "dictionary"), "rb").read())
out = {}
for name in ["unichain", "worldchain", "ink", "soneium"]:
    src = os.path.join(reg, "genesis", "mainnet", name + ".json.zst")
    raw = open(src, "rb").read()
    data = zstandard.ZstdDecompressor(dict_data=d).decompressobj().decompress(raw)
    open(os.path.join(W, "raw", "genesis", name + ".json"), "wb").write(data)
    out[name] = {"src": src.replace(W + "/", ""), "zstSha256": hashlib.sha256(raw).hexdigest(), "jsonBytes": len(data)}
src = os.path.join(G, "base", "crates", "common", "chains", "res", "genesis", "base.json")
data = open(src, "rb").read()
open(os.path.join(W, "raw", "genesis", "base.json"), "wb").write(data)
out["base"] = {"src": src.replace(W + "/", ""), "sha256": hashlib.sha256(data).hexdigest(), "jsonBytes": len(data)}
for n in out:
    j = json.load(open(os.path.join(W, "raw", "genesis", n + ".json")))
    out[n]["topKeys"] = sorted(j.keys())
    al = j.get("alloc", {})
    out[n]["allocAccounts"] = len(al)
    out[n]["sampleKeys"] = sorted({k for a in list(al.values())[:3000] for k in a.keys()})
print(json.dumps(out, indent=1))
