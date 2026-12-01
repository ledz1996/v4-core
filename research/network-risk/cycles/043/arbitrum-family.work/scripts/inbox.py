"""Parent chain Inbox of each rollup, by eth_call and eth_getCode (endpoint answers, grade D): is the allow list on,
is the Inbox paused, and does the implementation code compare the selector of unsafeCreateRetryableTicket.
Output raw/inbox.json. Run: python3 -I scripts/inbox.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
def sel(sig): return keccak(sig.encode())[:4].hex()
out = {}
for cid in (42161, 4663, 99901):
    an = json.load(open(os.path.join(W, "raw", f"anchor_{cid}.json"))); u = EP[an["parentChainId"]][0]; inbox = "0x" + an["inbox()"][26:]
    r = {"parentChainId": an["parentChainId"], "inbox": inbox}
    for name in ("allowListEnabled()", "paused()", "bridge()"):
        x = rpc_try(u, "eth_call", [{"to": inbox, "data": "0x" + sel(name)}, "latest"]); r[name] = x.get("ok", x.get("err", "")[-120:])
    impl = "0x" + rpc(u, "eth_getStorageAt", [inbox, IMPL, "latest"])[26:]; code = rpc(u, "eth_getCode", [impl, "latest"]); r["implementation"] = impl; r["implementationCodeLen"] = len(code) // 2 - 1
    for name in ("unsafeCreateRetryableTicket(address,uint256,uint256,address,address,uint256,uint256,bytes)", "createRetryableTicket(address,uint256,uint256,address,address,uint256,uint256,bytes)", "depositEth()"):
        r["codeHasSelector " + name.split("(")[0]] = ("63" + sel(name)) in code
    out[str(cid)] = r
save("inbox.json", out); print(json.dumps(out, indent=1))
