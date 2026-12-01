"""A3, network half, own answer for chains whose network unit file is missing. Grade D by the review's scale: RPC answers.
For each chain: client version, chain id, base fee of the latest block with the cost of 58,000 and 94,000 gas, the
PoolManager's native balance, and a differential probe: balanceOf(PoolManager) is called at every candidate address with
the PoolManager's native balance overridden to 1 wei and to 10^24 + 123456789 wei. An address whose two answers differ
reads the native balance and is a face candidate. Candidates: 0x00 to 0x1ff on every chain (this holds the Arbitrum precompiles 0x64 to 0xff), the 0x4200...0000 to 00ff
predeploy range on OP Stack chains and MegaETH, 0x0700 to 0x07ff on Arbitrum chains, 0x1000 to 0x10ff on Monad, the
0x2000...00xx and 0x08xx ranges on HyperEVM, the OP legacy face and other known face addresses, and the wrapped native
token named per chain.
Read-only JSON-RPC, no keys. Usage: python3 -I scripts/a3_probe.py <networks.json> <outdir> <chainId> [chainId ...]"""
import json, sys, urllib.request
nets = {n["chainId"]: n for n in json.load(open(sys.argv[1]))["networks"]}
OUT = sys.argv[2]
EXTRA = {
 "common": ["0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000", "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE", "0x000000000000000000000000000000000000800A", "0x0000000000000000000000000000000000001010",
            "0x4e59b44847b379578588920cA78FbF26c0B4956C", "0xfffffffffffffffffffffffffffffffffffffffe", "0x000F3df6D732807Ef1319fB7B8bB8522d0Beac02", "0x0000F90827F1C53a10cb7A02335B175320002935"],
 42161: ["0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "0x912CE59144191C1204E64559FE8253a0e49E6548", "0xA4b05FffffFffFFFFfFFfffFfffFFfffFfFfFFFf", "0x00000000000000000000000000000000000A4B05"],
 4663: ["0xA4b05FffffFffFFFFfFFfffFfffFFfffFfFfFFFf", "0x00000000000000000000000000000000000A4B05"],
 99901: ["0xA4b05FffffFffFFFFfFFfffFfffFFfffFfFfFFFf", "0x00000000000000000000000000000000000A4B05"],
 143: ["0x3bd359C1119dA7Da1D913D1C4D2B7c461115433A", "0x0000000000000000000000000000000000001000"],
 4326: ["0x4200000000000000000000000000000000000006", "0x6342000000000000000000000000000000000001", "0x6342000000000000000000000000000000000002", "0x6342000000000000000000000000000000000003", "0x6342000000000000000000000000000000000004"],
 999: ["0x5555555555555555555555555555555555555555", "0x2222222222222222222222222222222222222222", "0x3333333333333333333333333333333333333333", "0x2000000000000000000000000000000000000000",
       "0x200000000000000000000000000000000000010E", "0x0000000000000000000000000000000000000800", "0x0000000000000000000000000000000000000801"],
}
def mk(url):
    def rpc(payload):
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
        return json.loads(urllib.request.urlopen(req, timeout=90).read())
    return rpc
def cands(cid):
    c = ["0x%040x" % i for i in range(0, 0x200)]
    if cid in (8453, 130, 480, 57073, 1868, 4326): c += ["0x42000000000000000000000000000000000000%02x" % i for i in range(256)]
    if cid == 143: c += ["0x%040x" % i for i in range(0x1000, 0x1100)]
    if cid in (42161, 4663, 99901): c += ["0x%040x" % i for i in range(0x700, 0x800)]
    if cid == 999: c += ["0x20000000000000000000000000000000000000%02x" % i for i in range(256)] + ["0x00000000000000000000000000000000000008%02x" % i for i in range(256)]
    c += EXTRA["common"] + EXTRA.get(cid, [])
    seen = set(); out = []
    for a in c:
        if a.lower() not in seen: seen.add(a.lower()); out.append(a)
    return out
for cid in [int(x) for x in sys.argv[3:]]:
    n = nets[cid]; rpc = mk(n["rpc"]); pm = n["poolManager"]; res = {"chainId": cid, "rpc": n["rpc"], "poolManager": pm}
    try:
        one = lambda m, p: rpc({"jsonrpc": "2.0", "id": 1, "method": m, "params": p})
        res["clientVersion"] = one("web3_clientVersion", []).get("result")
        res["chainIdAnswer"] = one("eth_chainId", []).get("result")
        blk = one("eth_getBlockByNumber", ["latest", False])["result"]
        bf = int(blk.get("baseFeePerGas") or "0x0", 16); res["block"] = int(blk["number"], 16); res["blockHash"] = blk["hash"]; res["baseFeeWei"] = bf
        res["cost58000GasWei"] = bf * 58000; res["cost94000GasWei"] = bf * 94000
        res["poolManagerNative"] = str(int(one("eth_getBalance", [pm, blk["number"]])["result"], 16))
        data = "0x70a08231" + "0" * 24 + pm[2:]
        cs = cands(cid); res["candidates"] = len(cs)
        ans = {}
        for bal in (1, 10**24 + 123456789):
            ov = {pm: {"balance": hex(bal)}}
            got = {}
            import concurrent.futures
            def single(a):
                for attempt in range(3):
                    try:
                        o = one("eth_call", [{"to": a, "data": data}, blk["number"], ov])
                        if "result" in o: return a, o["result"]
                        msg = json.dumps(o.get("error"))[:80]
                        if "limit" in msg.lower() or "429" in msg or "too many" in msg.lower(): raise RuntimeError(msg)
                        return a, "ERR:" + msg
                    except Exception as e2:
                        last = "EXC:" + repr(e2)[:60]; import time; time.sleep(2 + attempt * 3)
                return a, last
            batch_ok = __import__("os").environ.get("PROBE_NOBATCH") != "1"
            for i in range(0, len(cs), 50):
                chunk = cs[i:i+50]
                done = False
                if batch_ok:
                    batch = [{"jsonrpc": "2.0", "id": j, "method": "eth_call", "params": [{"to": a, "data": data}, blk["number"], ov]} for j, a in enumerate(chunk)]
                    try:
                        out = rpc(batch)
                        if isinstance(out, dict) or len(out) != len(chunk): raise RuntimeError("batch refused")
                        for o in out:
                            got[chunk[o["id"]]] = o.get("result") if "result" in o else "ERR:" + json.dumps(o.get("error"))[:80]
                        done = True
                    except Exception as e:
                        batch_ok = False; res["batchRefused"] = repr(e)[:120]
                if not done:
                    with concurrent.futures.ThreadPoolExecutor(int(__import__("os").environ.get("PROBE_THREADS", "6"))) as ex:
                        for a, v in ex.map(single, chunk): got[a] = v
            ans[bal] = got
        a1, a2 = ans[1], ans[10**24 + 123456789]
        ok = lambda v: isinstance(v, str) and (v.startswith("0x") or v.startswith("ERR:"))  # an answer or an execution error from the node
        both = [a for a in cs if ok(a1.get(a)) and ok(a2.get(a))]
        res["candidatesAnsweredUnderBothOverrides"] = len(both)
        res["candidatesNotAnswered"] = [a for a in cs if a not in both]
        res["addressesWhoseAnswerFollowsTheOverride"] = {a: [a1[a], a2[a]] for a in both if a1[a] != a2[a]}
        res["addressesWithANonEmptyAnswer"] = {a: a1[a] for a in both if a1[a].startswith("0x") and len(a1[a]) > 2}
        res["sampleAnswers"] = {a: a1.get(a) for a in EXTRA["common"][:2] + EXTRA.get(cid, [])}
        # control: does the override reach the EVM at all? BALANCE read through a tiny contract placed by override
        probe = "0x00000000000000000000000000000000000c0de1"
        code = "0x73" + pm[2:] + "3160005260206000f3"  # PUSH20 pm BALANCE PUSH1 0 MSTORE PUSH1 32 PUSH1 0 RETURN
        ctl = one("eth_call", [{"to": probe, "data": "0x"}, blk["number"], {pm: {"balance": hex(12345)}, probe: {"code": code}}])
        res["overrideControl"] = ctl.get("result") or ctl.get("error")
    except Exception as e:
        res["exception"] = repr(e)[:300]
    json.dump(res, open("%s/probe_%d.json" % (OUT, cid), "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("sampleAnswers",)}, indent=1)[:1500], flush=True)
