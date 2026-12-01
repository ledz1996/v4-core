"""Compare the PoolManager code hash proven by account proof in each tie (against the state root of the swap block) with keccak of the
runtime the endpoint serves at that block and at head. Usage: codehash.py <out.json>"""
import sys, json, hashlib; sys.path.insert(0, "scripts")
from lib import *
out = {}
for c in (10, 8453, 130, 7777777, 480, 57073, 1868):
    try:
        d = json.load(open(f"out/tie-{c}.json")); s = d["swap"]; url = d["l2"]["endpoint"]
        code_head = hx(rpc(url, "eth_getCode", [d["poolManager"], "latest"]))
        try: code_at = hx(rpc(url, "eth_getCode", [d["poolManager"], hex(s["block"])]))
        except Exception as e: code_at = None
        out[c] = {"provenCodeHash": s["codeHash"], "block": s["block"], "keccakOfRuntimeAtHead": h(keccak(code_head)), "equalAtHead": h(keccak(code_head)) == s["codeHash"],
                  "equalAtBlock": None if code_at is None else h(keccak(code_at)) == s["codeHash"], "runtimeLen": len(code_head), "runtimeSha256": hashlib.sha256(code_head).hexdigest()}
    except Exception as e: out[c] = {"error": str(e)[:100]}
    print(c, out[c])
json.dump(out, open(sys.argv[1], "w"), indent=1)
