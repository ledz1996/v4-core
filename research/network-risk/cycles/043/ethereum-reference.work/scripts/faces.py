"""Read-only eth_call probes on one endpoint at one pinned block.
(1) balanceOf(PoolManager) at every precompile and system address, with the PoolManager's native balance
    overridden to 1 wei and then to 1e24 wei. A face would answer differently in the two runs.
(2) A caller contract (override) reads BALANCE(PoolManager), calls a second override contract that holds
    1 ether and runs SELFDESTRUCT(PoolManager), and reads BALANCE(PoolManager) again.
(3) A plain value call of 1 wei with empty calldata to the PoolManager."""
import json, sys, urllib.request, time
url, block, out, pause = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
def rpc(method, params):
    time.sleep(pause)
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"content-type": "application/json", "user-agent": "curl/8"})
    try: return json.load(urllib.request.urlopen(req, timeout=60))
    except Exception as e: return {"transport": str(e)[:120]}
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
cands = ["0x%040x" % n for n in list(range(1, 0x12)) + [0x100]] + [
    "0xfffffffffffffffffffffffffffffffffffffffe", "0x000f3df6d732807ef1319fb7b8bb8522d0beac02", "0x0000f90827f1c53a10cb7a02335b175320002935",
    "0x00000961ef480eb55e80d19ad83579a64c007002", "0x0000bbddc7ce488642fb579f8b00f3a590007251", "0x00000000219ab540356cbb839cbe05303d7705fa",
    "0x0000bff46984e3725691fa540a8c7589300d8282", "0x000064d678505ad48f8ccb093bc65613800e8282", "0x4e59b44847b379578588920ca78fbf26c0b4956c"]
data = "0x70a08231" + "00" * 12 + PM[2:]
res = {"endpoint": url, "block": block, "client": rpc("web3_clientVersion", []).get("result"), "balanceOf": [], }
def short(r):
    if "result" in r: return r["result"]
    return "error: " + json.dumps(r.get("error", r))[:140]
for a in cands:
    lo = short(rpc("eth_call", [{"to": a, "data": data}, block, {PM: {"balance": "0x1"}}]))
    hi = short(rpc("eth_call", [{"to": a, "data": data}, block, {PM: {"balance": hex(10**24)}}]))
    res["balanceOf"].append({"address": a, "pmBalance1wei": lo, "pmBalance1e24wei": hi, "sameAnswer": lo == hi})
    print(a, lo == hi, lo[:80], flush=True)
A = "0x00000000000000000000000000000000000a11ce"; B = "0x0000000000000000000000000000000000000b0b"
codeA = "73" + PM[2:] + "31" + "5f52" + "5f5f5f5f5f" + "73" + B[2:] + "5a" + "f1" + "604052" + "73" + PM[2:] + "31" + "602052" + "60605ff3"
codeB = "73" + PM[2:] + "ff"
r = rpc("eth_call", [{"to": A}, block, {A: {"code": "0x" + codeA}, B: {"code": "0x" + codeB, "balance": hex(10**18)}}])
if "result" in r and len(r["result"]) == 2 + 192:
    h = r["result"][2:]; before, after, ok = int(h[:64], 16), int(h[64:128], 16), int(h[128:], 16)
    res["selfdestructForceIn"] = {"pmBalanceBefore": before, "pmBalanceAfter": after, "rise": after - before, "innerCallSucceeded": ok}
else:
    res["selfdestructForceIn"] = {"answer": short(r)}
print("selfdestruct", res["selfdestructForceIn"], flush=True)
r = rpc("eth_call", [{"from": "0x000000000000000000000000000000000000dead", "to": PM, "value": "0x1"}, block,
                     {"0x000000000000000000000000000000000000dead": {"balance": hex(10**18)}}])
res["plainValueCallToPoolManager"] = short(r)
print("plain value call", res["plainValueCallToPoolManager"], flush=True)
json.dump(res, open(out, "w"), indent=1)
