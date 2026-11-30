"""Lead L-1359: the IHooks selector shapes against the 337 precompile and system addresses, called from the PoolManager.
For each address whose low 14 bits pass Hooks.isValidHookAddress (src/libraries/Hooks.sol:109-127, static fee), eth_call
with "from" = PoolManager for every hook the flags permit, with a 64 byte and a 1,000 byte hookData. A hit is a call
that does not revert and returns at least 32 bytes that start with the selector (src/libraries/Hooks.sol:131-160).
Writes raw/l1359-<chain>.json."""
import sys, random; from lib import *
PM = {"42161": "0x360e68faccca8ca495c1b759fd9eee466db9fb32", "4663": "0x8366a39cc670b4001a1121b8f6a443a643e40951", "99901": "0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1"}
MAIN = {"42161": "https://arb1.arbitrum.io/rpc", "4663": "https://rpc.mainnet.chain.robinhood.com", "99901": "https://rpc.elysium.kinetiq.xyz"}
ADDRS = list(range(1, 0x120)) + list(range(0x800, 0x820)) + list(range(0xa4b000, 0xa4b010)) + [0xfffe, 0xffff]
KEY = "(address,address,uint24,int24,address)"; MLP = "(int24,int24,int256,bytes32)"; SP = "(bool,int256,uint160)"
HOOKS = [  # (flag bit, signature, number of static words between key and hookData or None when there is no hookData, returns-delta flag bit)
 (13, f"beforeInitialize(address,{KEY},uint160)", None, None), (12, f"afterInitialize(address,{KEY},uint160,int24)", None, None),
 (11, f"beforeAddLiquidity(address,{KEY},{MLP},bytes)", 4, None), (10, f"afterAddLiquidity(address,{KEY},{MLP},int256,int256,bytes)", 6, 1),
 (9, f"beforeRemoveLiquidity(address,{KEY},{MLP},bytes)", 4, None), (8, f"afterRemoveLiquidity(address,{KEY},{MLP},int256,int256,bytes)", 6, 0),
 (7, f"beforeSwap(address,{KEY},{SP},bytes)", 3, 3), (6, f"afterSwap(address,{KEY},{SP},int256,bytes)", 4, 2),
 (5, f"beforeDonate(address,{KEY},uint256,uint256,bytes)", 2, None), (4, f"afterDonate(address,{KEY},uint256,uint256,bytes)", 2, None)]
def valid(a):
    f = a & 0x3fff; b = lambda n: (f >> n) & 1
    if not b(7) and b(3): return False
    if not b(6) and b(2): return False
    if not b(10) and b(1): return False
    if not b(8) and b(0): return False
    return f > 0
def w(x): return (x % (1 << 256)).to_bytes(32, "big")
def calldata(sig, nstatic, hook, hd):
    s = keccak(sig.encode())[:4]
    head = w(0x1111111111111111111111111111111111111111) + w(0) + w(0xaf88d065e77c8cc2239327c5edb3a432268e5831) + w(3000) + w(60) + w(hook)
    if nstatic is None:
        extra = w(79228162514264337593543950336) + (w(0) if "int24)" in sig.split(KEY)[1] else b"")
        return s + head + extra
    stat = [w(-60), w(60), w(10**18), w(0), w(5), w(-7)][:nstatic] if "int24,int24" in sig else ([w(1), w(-10**18), w(4295128740), w(12345)][:nstatic] if "bool" in sig else [w(10**6), w(10**6)])
    off = 32 * (6 + nstatic + 1)
    return s + head + b"".join(stat) + w(off) + w(len(hd)) + hd + b"\0" * (-len(hd) % 32)
def run(cid):
    u = MAIN[cid]; rng = random.Random(1359); hd64 = bytes(rng.getrandbits(8) for _ in range(64)); hd1000 = bytes(rng.getrandbits(8) for _ in range(1000))
    head = rpc(u, "eth_getBlockByNumber", ["latest", False]); blk = head["number"]
    jobs = []
    for a in ADDRS:
        if not valid(a): continue
        for bit, sig, nstatic, rd in HOOKS:
            if not (a >> bit) & 1: continue
            for hd in ([None] if nstatic is None else [hd64, hd1000]):
                jobs.append((a, sig, 0 if hd is None else len(hd), rd, calldata(sig, nstatic, a, hd or b"")))
    out = {"chainId": cid, "block": int(blk, 16), "blockHash": head["hash"], "client": rpc(u, "web3_clientVersion", []), "addresses": len(ADDRS), "validHookAddresses": sum(valid(a) for a in ADDRS), "calls": len(jobs), "rows": [], "hits": [], "nonRevert": 0}
    # batch with per-item error capture
    B = int(os.environ.get("BATCH", "40"))
    for i in range(0, len(jobs), B):
        time.sleep(float(os.environ.get("PAUSE", "0")))
        part = jobs[i:i + B]
        for t in range(6):
            try:
                body = json.dumps([{"jsonrpc": "2.0", "id": k, "method": "eth_call", "params": [{"from": PM[cid], "to": "0x" + format(a, "040x"), "data": "0x" + cd.hex()}, blk]} for k, (a, sig, n, rd, cd) in enumerate(part)]).encode()
                req = urllib.request.Request(u, body, {"content-type": "application/json", "user-agent": "curl/8"})
                with urllib.request.urlopen(req, timeout=90, context=CTX) as r: d = json.load(r)
                assert isinstance(d, list) and len(d) == len(part)
                if any("error" in x and ("rate" in json.dumps(x["error"]).lower() or "limit" in json.dumps(x["error"]).lower()) for x in d): raise RuntimeError("rate limited")
                break
            except Exception as e:
                time.sleep(2 * (t + 1)); d = None
        if d is None: raise RuntimeError("batch failed")
        d.sort(key=lambda x: x["id"])
        for (a, sig, n, rd, cd), x in zip(part, d):
            if "error" in x: row = {"address": hex(a), "hook": sig.split("(")[0], "hookData": n, "result": "revert", "message": str(x["error"].get("message"))[:60]}
            else:
                ret = hx(x["result"]); out["nonRevert"] += 1
                echo = len(ret) >= 32 and ret[:4] == cd[:4]
                row = {"address": hex(a), "hook": sig.split("(")[0], "hookData": n, "result": "returned", "returnLen": len(ret), "returnHead": ret[:40].hex(), "startsWithSelector": echo,
                       "secondWord": ret[32:64].hex() if len(ret) >= 64 else None, "returnsDeltaFlag": bool(rd is not None and (a >> rd) & 1)}
                if echo: out["hits"].append(row)
            out["rows"].append(row)
    save(f"l1359-{cid}.json", out)
    nr = [r for r in out["rows"] if r["result"] == "returned"]
    print(cid, {k: out[k] for k in ("block", "client", "validHookAddresses", "calls", "nonRevert")}, "hits", len(out["hits"]))
    import collections
    print("   non-reverting addresses:", sorted(collections.Counter((r["address"], r["returnLen"]) for r in nr).items())[:40])
    for h in out["hits"][:10]: print("   HIT", h)
if __name__ == "__main__":
    for cid in sys.argv[1:]: run(cid)
