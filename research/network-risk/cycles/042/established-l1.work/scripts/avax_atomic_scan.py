"""Scan recent C-Chain blocks for a non-empty blockExtraData (atomic transactions). usage: avax_atomic_scan.py <rpc> <blocks>"""
import sys, json, os, urllib.request, time
sys.path.insert(0, os.path.dirname(__file__))
from lib import rpc
url = sys.argv[1]; n = int(sys.argv[2])
head = int(rpc(url, "eth_blockNumber", [])["result"], 16); found = []
for lo in range(head - n, head, 100):
    body = json.dumps([{"jsonrpc": "2.0", "id": b, "method": "eth_getBlockByNumber", "params": [hex(b), False]} for b in range(lo, lo + 100)]).encode()
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"}), timeout=60).read())
    except Exception as e:
        print("refused", lo, e); break
    if not isinstance(r, list): print("refused", lo, str(r)[:200]); break
    for x in r:
        h = x.get("result") or {}
        if h.get("blockExtraData") not in (None, "0x", ""):
            found.append({"number": int(h["number"], 16), "hash": h["hash"], "blockExtraData": h["blockExtraData"], "extDataGasUsed": h.get("extDataGasUsed"), "txCount": len(h.get("transactions", []))})
    if len(found) >= 3: break
json.dump({"rpc": url, "head": head, "scannedFrom": head - n, "found": found}, open("raw/avalanche_atomic_blocks.json", "w"), indent=1)
print(len(found)); [print(f["number"], f["txCount"], f["blockExtraData"][:200], len(f["blockExtraData"])) for f in found]
