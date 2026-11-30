"""Read-only eth_call helper for Ethereum L1, asked of several providers at one block.
Usage as module: q(to, "sig(types)", [args as 32 byte hex words]) -> {provider: result}"""
import sys, json
import vlib as v
PROV = ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://rpc.flashbots.net", "https://eth.merkle.io"]
def sel(sig): return v.k(sig.encode())[:4].hex()
def pad(a):
    if isinstance(a, int): return "%064x" % a
    a = a[2:] if a.startswith("0x") else a
    return a.rjust(64, "0")
def q(to, sig, args=(), block="latest", provs=None):
    data = "0x" + sel(sig) + "".join(pad(a) for a in args)
    out = {}
    for u in (provs or PROV[:2]):
        try: out[u] = v.rpc(u, "eth_call", [{"to": to, "data": data}, block], tries=2)
        except Exception as e: out[u] = "ERR " + str(e)[:120]
    return out
def one(to, sig, args=(), block="latest", provs=None):
    import time
    for attempt in range(5):
        r = q(to, sig, args, block, provs); vals = set(r.values())
        # a provider error is retried; two different non-error answers are returned at once as a disagreement
        if len(vals) == 1 or not any(isinstance(x, str) and x.startswith("ERR") and "revert" not in x for x in vals): break
        time.sleep(2 * (attempt + 1))
    return (list(vals)[0] if len(vals) == 1 else r), len(vals) == 1
def code(addr, block="latest", provs=None):
    out = {}
    for u in (provs or PROV[:2]):
        try:
            c = v.hx(v.rpc(u, "eth_getCode", [addr, block], tries=2)); out[u] = (len(c), v.k(c).hex()[:16], c[:23].hex())
        except Exception as e: out[u] = "ERR " + str(e)[:100]
    return out
