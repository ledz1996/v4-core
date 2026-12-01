"""Gas of balanceOf(PoolManager) on the Arc face 0x3600...00, cold and warm, measured inside one eth_call with the
probe contract placed by a state override. Read-only; grade D. Usage: python3 -I arc_face_gas.py <scriptsdir> <probe.json> <out.json>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
code = json.load(open(sys.argv[2]))["deployedBytecode"]["object"]
PM = "0x8366a39CC670B4001A1121B8F6A443A643e40951"; FACE = "0x3600000000000000000000000000000000000000"
AT = "0x00000000000000000000000000000000c0ffee44"
data = "0x" + "0e2c8f41" 
import subprocess
sel = subprocess.run(["cast", "sig", "p(address,address)"], capture_output=True, text=True).stdout.strip()
data = sel + "0" * 24 + FACE[2:].lower() + "0" * 24 + PM[2:].lower()
out = {}
for url in ["https://rpc.mainnet.arc.io", "https://arc-rpc.publicnode.com", "https://arc.drpc.org"]:
    r = call(url, "eth_call", [{"to": AT, "data": data}, "latest", {AT: {"code": code}}])
    out[url] = r
    if "result" in r and len(r["result"]) >= 2 + 192:
        h = r["result"][2:]; print(url, "cold", int(h[0:64], 16), "warm", int(h[64:128], 16), "balanceOf", int(h[128:192], 16))
    else: print(url, json.dumps(r)[:300])
json.dump(out, open(sys.argv[3], "w"), indent=1)
