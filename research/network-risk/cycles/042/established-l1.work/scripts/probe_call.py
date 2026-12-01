"""eth_call with a state override: the probe runtime is placed at an unused address with 10 native units. Read-only.
usage: probe_call.py <tag> <rpc> <pm> <face or 0x0> <wrap or 0x0>"""
import sys, json, os, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from lib import rpc
tag, url, pm, face, wrap = sys.argv[1:6]
Z = "0x" + "00"*20
face = Z if face == "0x0" else face; wrap = Z if wrap == "0x0" else wrap
probe = "0x00000000000000000000000000000000e57ab115"  # unused address
code = "0x" + open("raw/probe_runtime.hex").read().strip()
head = int(rpc(url, "eth_blockNumber", [])["result"], 16); b = hex(head - 2)
pre = rpc(url, "eth_getCode", [probe, b]).get("result")
data = "0xe182a503" + "".join(a[2:].rjust(64, "0") for a in (pm, face, wrap))
r = rpc(url, "eth_call", [{"from": "0x000000000000000000000000000000000000dEaD", "to": probe, "data": data, "gas": hex(3_000_000)}, b,
                          {probe: {"code": code, "balance": hex(10 * 10**18)}}])
out = {"rpc": url, "block": int(b, 16), "probe": probe, "probeCodeBefore": pre, "pm": pm, "face": face, "wrap": wrap, "raw": r}
if "result" in r and r["result"] != "0x":
    typ = "((uint256,uint256,bool,bool,uint256,bool,bytes,uint256,uint256,bool,bytes,uint256,bool,bytes,uint256,bool,uint256,uint256,bool,bool,uint256,uint256,uint256,uint256,uint256))"
    dec = subprocess.run(["cast", "abi-decode", "--json", "f()" + typ, r["result"]], capture_output=True, text=True).stdout
    names = "pmNative0 faceBal0 faceBalOk plainOk pmNative1 faceXferOk faceXferRet pmNative2 probeNative2 faceXferNoValueOk faceXferNoValueRet pmNative3 eoaXferOk eoaXferRet eoaNative bombOk pmNative4 faceBal4 wrapDepositOk wrapXferOk pmNative5 wrapBalOfPm0 wrapBalOfPm1 wrapNative0 wrapNative1".split()
    try:
        vals = json.loads(dec)[0]
        if isinstance(vals, str):
            # cast prints a tuple as one string; fall back to plain output
            raise ValueError
        out["decoded"] = dict(zip(names, vals))
    except Exception:
        out["decodedText"] = subprocess.run(["cast", "abi-decode", "f()" + typ, r["result"]], capture_output=True, text=True).stdout
json.dump(out, open(f"raw/{tag}_probe.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "raw"}, indent=1)); 
if "decoded" not in out and "decodedText" not in out: print(r)
