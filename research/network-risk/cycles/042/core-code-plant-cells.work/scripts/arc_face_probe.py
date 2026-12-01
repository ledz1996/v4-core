"""A3, network half, Arc (5042). Read-only: native balance of the PoolManager and the answer of the USDC face
0x3600...0000 at the same block, several blocks. Raw answers to raw/a3/arc_face_probe.json.
Usage: python3 -I scripts/arc_face_probe.py <outfile>"""
import json, sys, urllib.request, time
R = "https://rpc.mainnet.arc.io"; PM = "0x8366a39CC670B4001A1121B8F6A443A643e40951"; F = "0x3600000000000000000000000000000000000000"
def rpc(m, p):
    req = urllib.request.Request(R, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
    return json.loads(urllib.request.urlopen(req, timeout=25).read())
out = []
head = int(rpc("eth_blockNumber", [])["result"], 16)
for b in [head - 5, head - 50, head - 500, head - 5000, head - 50000]:
    hb = hex(b)
    nat = rpc("eth_getBalance", [PM, hb]); face = rpc("eth_call", [{"to": F, "data": "0x70a08231" + "0" * 24 + PM[2:]}, hb])
    rec = {"block": b, "native_raw": nat, "face_raw": face}
    if "result" in nat and "result" in face:
        n = int(nat["result"], 16); f = int(face["result"], 16)
        rec.update({"native_wei": str(n), "face_units": str(f), "native_div_1e12": str(n // 10**12), "native_mod_1e12": str(n % 10**12), "face_minus_floor": str(f - n // 10**12)})
    out.append(rec); print(json.dumps({k: v for k, v in rec.items() if not k.endswith("_raw")})); time.sleep(0.3)
for name, data in [("decimals", "0x313ce567"), ("symbol", "0x95d89b41"), ("totalSupply", "0x18160ddd")]:
    out.append({name: rpc("eth_call", [{"to": F, "data": data}, hex(head - 5)])})
out.append({"impl_slot_eip1967": rpc("eth_getStorageAt", [F, "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", hex(head - 5)])})
out.append({"impl_slot_zeppelinos": rpc("eth_getStorageAt", [F, "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3", hex(head - 5)])})
out.append({"gasPrice": rpc("eth_gasPrice", []), "feeHistory": rpc("eth_feeHistory", ["0x14", "latest", [50]])})
json.dump(out, open(sys.argv[1], "w"), indent=1)
for o in out[5:]: print(json.dumps(o)[:500])
