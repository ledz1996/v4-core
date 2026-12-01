#!/usr/bin/env python3
"""Face (0x3600..0000) runtime code on Arc: proxy + implementation, compared with the arc-node artifact.
Read-only: eth_getCode, eth_getStorageAt. Run: python3 -I face_code.py"""
import hashlib, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcrpc import rpc, call, word, WORK

FACE = "0x3600000000000000000000000000000000000000"
ART = os.path.join(WORK, "src", "arc-node", "assets", "artifacts", "stablecoin-contracts")


def selectors(code):
    """PUSH4 x; EQ / PUSH4 x DUP EQ patterns in a linear sweep (skipping push data)."""
    b = bytes.fromhex(code[2:] if code.startswith("0x") else code)
    out, i = [], 0
    while i < len(b):
        op = b[i]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f
            if op == 0x63 and i + 5 < len(b) and b[i + 5] in (0x14, 0x81, 0x11, 0x10):
                out.append(b[i + 1:i + 5].hex())
            i += 1 + n
        else:
            i += 1
    return out


def strip_meta(h):
    b = bytes.fromhex(h[2:] if h.startswith("0x") else h)
    n = int.from_bytes(b[-2:], "big")
    return b[:-(n + 2)] if 0 < n < 200 else b


def main():
    head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
    blk = head["number"]
    res = {"block": blk}
    proxy = rpc("eth_getCode", [FACE, blk])["result"]
    impl_addr = "0x" + rpc("eth_getStorageAt", [FACE, "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3", blk])["result"][-40:]
    impl = rpc("eth_getCode", [impl_addr, blk])["result"]
    open(os.path.join(WORK, "raw", "face_impl_code.hex"), "w").write(impl)
    res["proxy"] = {"len": (len(proxy) - 2) // 2, "sha256": hashlib.sha256(bytes.fromhex(proxy[2:])).hexdigest(),
                    "selectors": selectors(proxy)}
    res["impl"] = {"address": impl_addr, "len": (len(impl) - 2) // 2,
                   "sha256": hashlib.sha256(bytes.fromhex(impl[2:])).hexdigest()}
    art = json.load(open(os.path.join(ART, "NativeFiatTokenV2_2.json")))
    dep = art["deployedBytecode"]
    refs = art.get("deployedLinkReferences", {})
    res["artifact"] = {"len": (len(dep) - 2) // 2, "linkReferences": refs}
    # mask library link placeholders (and the same byte ranges in the live code) before comparing
    live_b = bytearray(bytes.fromhex(impl[2:]))
    art_hex = dep[2:]
    art_hex = re.sub(r"__\$[0-9a-f]{34}\$__", "00" * 20, art_hex)
    art_b = bytearray(bytes.fromhex(art_hex))
    masked = []
    for f in refs.values():
        for lib in f.values():
            for r in lib:
                masked.append((r["start"], r["length"]))
                for k in range(r["start"], r["start"] + r["length"]):
                    if k < len(live_b):
                        live_b[k] = 0
                    if k < len(art_b):
                        art_b[k] = 0
    res["artifact"]["masked_ranges"] = masked
    res["impl_equals_artifact_masked"] = bytes(live_b) == bytes(art_b)
    if not res["impl_equals_artifact_masked"]:
        la, aa = strip_meta(bytes(live_b).hex()), strip_meta(bytes(art_b).hex())
        res["impl_equals_artifact_masked_no_metadata"] = la == aa
        res["first_diff"] = next((i for i, (x, y) in enumerate(zip(live_b, art_b)) if x != y), None)
    sels = sorted(set(selectors(impl)))
    abi = {}
    for x in art["abi"]:
        if x.get("type") == "function":
            sig = "%s(%s)" % (x["name"], ",".join(i["type"] for i in x["inputs"]))
            s = subprocess.run(["cast", "sig", sig], capture_output=True, text=True).stdout.strip()[2:]
            abi[s] = (sig, x.get("stateMutability"))
    res["impl"]["dispatch_selectors"] = len(sels)
    res["impl"]["selectors_not_in_abi"] = [s for s in sels if s not in abi]
    res["impl"]["abi_not_in_dispatch"] = [abi[s][0] for s in abi if s not in sels]
    res["impl"]["payable_functions"] = [v[0] for v in abi.values() if v[1] == "payable"]
    res["impl"]["nonview_functions"] = sorted(v[0] for v in abi.values() if v[1] not in ("view", "pure"))
    res["impl"]["has_receive_or_fallback"] = [x["type"] for x in art["abi"] if x.get("type") in ("receive", "fallback")]
    json.dump(res, open(os.path.join(WORK, "results", "face_code.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
