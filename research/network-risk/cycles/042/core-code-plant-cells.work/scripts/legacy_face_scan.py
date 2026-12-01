"""A3, network half: is there code at the LegacyERC20ETH address 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 on each of
the 21 networks, and does its balanceOf(PoolManager) equal the PoolManager's native balance at the same block?
Read-only JSON-RPC, no keys. Usage: python3 -I scripts/legacy_face_scan.py <networks.json> <outfile>"""
import json, sys, urllib.request, time
FACE = "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000"
def mk(url):
    def rpc(m, p):
        req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    return rpc
out = []
for n in json.load(open(sys.argv[1]))["networks"]:
    rec = {"chainId": n["chainId"], "name": n["name"]}
    try:
        rpc = mk(n["rpc"]); pm = n["poolManager"]
        bn = hex(int(rpc("eth_blockNumber", [])["result"], 16) - 2); rec["block"] = int(bn, 16)
        code = rpc("eth_getCode", [FACE, bn]).get("result", "0x"); rec["codeLen"] = (len(code) - 2) // 2
        bal = rpc("eth_getBalance", [pm, bn]); rec["nativeBalance"] = str(int(bal["result"], 16)) if "result" in bal else bal
        if rec["codeLen"]:
            bo = rpc("eth_call", [{"to": FACE, "data": "0x70a08231" + "0" * 24 + pm[2:]}, bn])
            rec["faceBalanceOf"] = str(int(bo["result"], 16)) if bo.get("result") not in (None, "0x") else bo
            rec["mirrors"] = rec["faceBalanceOf"] == rec["nativeBalance"]
    except Exception as e:
        rec["error"] = repr(e)[:160]
    out.append(rec); print(json.dumps(rec)); time.sleep(0.3)
json.dump(out, open(sys.argv[2], "w"), indent=1)
