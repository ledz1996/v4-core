"""Codes proven at client-defined addresses that are neither empty nor the single byte 0xfe: fetch the code at the
block of raw/state_<chainId>.json (a fresh block for 4663), check keccak against the proven hash, list PUSH4 values
and count BALANCE and SELFBALANCE in a linear disassembly. Output raw/codes.json. Run: python3 -I scripts/codes.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
PROOF_EP = {42161: "https://api.zan.top/arb-one"}
def ops(code):
    i = 0; seen = {}; push4 = []
    while i < len(code):
        op = code[i]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f
            if n == 4: push4.append(code[i + 1:i + 5].hex())
            i += n
        seen[op] = seen.get(op, 0) + 1; i += 1
    return seen, push4
out = {}
for cid in (42161, 4663, 99901):
    st = json.load(open(os.path.join(W, "raw", f"state_{cid}.json"))); u = PROOF_EP.get(cid, EP[cid][0]); rows = []
    for ad, v in st["accounts"].items():
        if not v.get("exists") or v["code"] != "other" or v["label"] == "PoolManager": continue
        tag = hex(st["block"]["number"]) if st["block"]["tiedToRollup"] else "latest"
        code = hb(rpc(u, "eth_getCode", [ad, tag])); seen, push4 = ops(code)
        rows.append({"address": ad, "label": v["label"], "codeLen": len(code), "keccakEqualsProvenHash": "0x" + keccak(code).hex() == v["codeHash"], "codeHash": v["codeHash"],
                     "push4": push4, "BALANCE": seen.get(0x31, 0), "SELFBALANCE": seen.get(0x47, 0), "CALL": seen.get(0xf1, 0), "hasBalanceOfSelector": "70a08231" in push4})
    out[str(cid)] = rows
save("codes.json", out); print(json.dumps(out, indent=1))
