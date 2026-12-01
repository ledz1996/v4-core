"""Capture the raw material for one state transition of the PoolManager account: headers from two providers, full
blocks, receipts, call trees, and eth_getProof answers at the start and the end of the range. Nothing is checked here;
verify.py does that offline from the saved file. Read-only JSON-RPC only.

  capture.py live <chainId> <minutes> [maxBlocks]     follow the head, capture blocks that hold PoolManager logs
  capture.py range <chainId> <fromBlock> <toBlock>    Avalanche: capture settled ranges that hold PoolManager logs
  capture.py block <chainId> <block>                  one block (must still be inside the proof window)
"""
import json, os, ssl, sys, time, urllib.request, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = {
 137: {"pm": "0x67366782805870060151383f4bbff9dab53e5cd6",
       "head": ["https://polygon-bor-rpc.publicnode.com", "https://rpc-mainnet.matic.quiknode.pro"],
       "second": ["https://polygon.drpc.org", "https://rpc-mainnet.matic.quiknode.pro", "https://polygon.gateway.tenderly.co"],
       "trace": ["https://rpc-mainnet.matic.quiknode.pro", "https://polygon.drpc.org"],
       "proof": ["https://rpc-mainnet.matic.quiknode.pro", "https://polygon-bor-rpc.publicnode.com", "https://polygon.drpc.org"],
       "window": 100, "blocktime": 1.5},
 56: {"pm": "0x28e2ea090877bf75740558f6bfb36a5ffee9e9df",
      "head": ["https://bsc-rpc.publicnode.com", "https://bsc.api.pocket.network"],
      "second": ["https://bsc-dataseed1.bnbchain.org", "https://bsc-dataseed2.bnbchain.org", "https://bsc.blockrazor.xyz"],
      "trace": ["https://bsc.api.pocket.network", "https://bsc.drpc.org"],
      "proof": ["https://bsc-mainnet.public.blastapi.io", "https://api.zan.top/bsc-mainnet", "https://bsc.rpc.blxrbdn.com", "https://bsc.meowrpc.com", "https://bsc.api.pocket.network"],
      "window": 100, "blocktime": 0.45},
 4217: {"pm": "0x33620f62c5b9b2086dd6b62f4a297a9f30347029",
       "head": ["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"],
       "second": ["https://tempo-mainnet.drpc.org", "https://tempo.drpc.org"],
       "trace": ["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"],
       "proof": ["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"],
       "window": 1000, "blocktime": 0.5},
 43114: {"pm": "0x06380c0e0912312b5150364b9dc4542ba0dbbc85",
         "head": ["https://api.avax.network/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com"],
         "second": ["https://avalanche-c-chain-rpc.publicnode.com", "https://avalanche.drpc.org"],
         "trace": ["https://avax.api.pocket.network", "https://avalanche.drpc.org"],
         "proof": ["https://api.zan.top/avax-mainnet/ext/bc/C/rpc", "https://avax.api.pocket.network", "https://avalanche.api.onfinality.io/public/ext/bc/C/rpc"],
         "window": 10 ** 9, "blocktime": 0.85, "settled": True},
}
_ctx = ssl.create_default_context()
CALLS = []  # (time, url, method) log of every request, for the manifest

def rpc1(url, method, params, timeout=25):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r: d = json.load(r)
    if "error" in d: raise RuntimeError(f"{method}: {str(d['error'])[:200]}")
    if d.get("result") is None: raise RuntimeError(f"{method}: null result")
    return d["result"]

TRIES = 2
def rpc(urls, method, params, timeout=25, tries=None, ok=None):
    """Try the endpoints in order. Returns (result, url). ok is an optional predicate on the result."""
    err = None
    for attempt in range(tries or TRIES):
        for u in urls:
            try:
                r = rpc1(u, method, params, timeout)
                if ok and not ok(r): raise RuntimeError("rejected answer")
                CALLS.append((round(time.time(), 1), u, method)); return r, u
            except Exception as e:
                err = f"{u}: {str(e)[:160]}"
        time.sleep(0.5 + 1.5 * attempt)
    raise RuntimeError(err)

def proof_ok(r): return bool(r.get("accountProof")) and r.get("storageProof") is not None

def pm_slots(prestate_block, pm):
    """Union of PoolManager slot keys named by the prestate trace of a block, and the indexes of the transactions that touch it."""
    keys = set(); txs = []
    for i, x in enumerate(prestate_block):
        res = x.get("result") or {}
        for a, v in res.items():
            if a.lower() == pm:
                txs.append(i); keys.update(k for k in (v.get("storage") or {}))
    return keys, txs

def norm_key(k, settled):
    b = bytes.fromhex(k[2:].rjust(64, "0"))
    if settled: b = bytes([b[0] & 0xfe]) + b[1:]   # the C-Chain clears bit 248 of an EVM slot index before hashing
    return "0x" + b.hex()

def capture(cid, start, end, start_hdr_block=None, end_hdr_block=None, outdir=None):
    """Transition of the PoolManager account from the state after block `start` to the state after block `end`.
    On Polygon and BNB Chain the roots are in the headers of `start` and `end`; on Avalanche they are in the headers
    of the blocks that settle them (start_hdr_block, end_hdr_block)."""
    c = CFG[cid]; pm = c["pm"]; settled = c.get("settled", False)
    t0 = time.time(); cap = {"chainId": cid, "pm": pm, "start": start, "end": end, "capturedAt": t0, "blocks": []}
    # 1. slot index first (time critical on BNB Chain)
    keys = set(); pres = {}
    for n in range(start + 1, end + 1):
        pre, u = rpc(c["trace"], "debug_traceBlockByNumber", [hex(n), {"tracer": "prestateTracer"}], 40)
        k, txs = pm_slots(pre, pm); keys |= k; pres[n] = (txs, u, [x.get("txHash") for x in pre])
    keys = sorted({norm_key(k, settled) for k in keys})
    cap["slotIndexSource"] = "prestateTracer"; cap["keys"] = keys
    # 2. proofs at both ends
    for tag, n in (("pre", start), ("post", end)):
        pr, u = rpc(c["proof"], "eth_getProof", [pm, keys, hex(n)], 40, ok=proof_ok)
        cap[tag] = {"block": n, "rpc": u, "proof": pr}
    cap["proofSeconds"] = round(time.time() - t0, 2)
    # 3. headers that carry the roots, from two providers
    hb = {"pre": start_hdr_block or start, "post": end_hdr_block or end}
    for tag, n in hb.items():
        h1, u1 = rpc(c["head"], "eth_getBlockByNumber", [hex(n), False])
        h2, u2 = rpc([u for u in c["second"] if u != u1], "eth_getBlockByNumber", [hex(n), False])
        cap[tag]["header"] = h1; cap[tag]["headerRpc"] = u1; cap[tag]["header2"] = h2; cap[tag]["header2Rpc"] = u2
    # 4. blocks, receipts, call trees
    for n in range(start + 1, end + 1):
        blk, u1 = rpc(c["head"], "eth_getBlockByNumber", [hex(n), True])
        rc, u2 = rpc(c["head"] + c["second"], "eth_getBlockReceipts", [hex(n)], 40)
        txs, ut, hashes = pres[n]
        calls = {}
        if txs:
            ct, u3 = rpc(c["trace"], "debug_traceBlockByNumber", [hex(n), {"tracer": "callTracer"}], 60)
            for i in txs: calls[str(i)] = ct[i].get("result")
            # any transaction whose call tree reaches the PoolManager but which the prestate index missed
            for i, x in enumerate(ct):
                if str(i) not in calls and pm in json.dumps(x.get("result") or {}).lower(): calls[str(i)] = x.get("result")
        else: u3 = None
        cap["blocks"].append({"number": n, "block": blk, "blockRpc": u1, "receipts": rc, "receiptsRpc": u2, "calls": calls, "traceRpc": u3,
                              "prestateRpc": ut, "prestateTxHashes": hashes})
    code, u = rpc(c["head"], "eth_getCode", [pm, hex(end)])
    cap["code"] = code
    cap["clients"] = {}
    for u in {cap["pre"]["rpc"], cap["post"]["rpc"], cap["pre"]["headerRpc"], cap["pre"]["header2Rpc"], *[b["traceRpc"] for b in cap["blocks"] if b["traceRpc"]]}:
        try: cap["clients"][u] = rpc1(u, "web3_clientVersion", [])
        except Exception as e: cap["clients"][u] = "unavailable: " + str(e)[:80]
    outdir = outdir or os.path.join(HERE, "..", "raw", str(cid)); os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, f"{end}.json")
    with open(path, "w") as f: json.dump(cap, f)
    return path, cap

TOPICS = {  # filled by topics(); names by topic0
}
def topics():
    import sha3
    sigs = ["Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)", "ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)",
            "Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)", "Donate(bytes32,address,uint256,uint256)",
            "Transfer(address,address,address,uint256,uint256)", "OperatorSet(address,address,bool)", "Approval(address,address,uint256,uint256)",
            "ProtocolFeeUpdated(bytes32,uint24)", "ProtocolFeeControllerUpdated(address)", "OwnershipTransferred(address,address)"]
    return {"0x" + sha3.keccak_256(s.encode()).hexdigest(): s.split("(")[0] for s in sigs}

def score(logs, T):
    names = [T.get(l["topics"][0], "?") for l in logs]
    s = 0
    for l, nm in zip(logs, names):
        if nm == "Transfer": s += 1000 if int(l["topics"][2], 16) == 0 else 50
        elif nm == "Donate": s += 40
        elif nm == "ModifyLiquidity":
            s += 30 if int(l["data"][2 + 128:2 + 192], 16) >> 255 else 12
        elif nm == "Initialize": s += 5
        elif nm == "Swap": s += 1
    return s, names

def live(cid, minutes, max_blocks=10 ** 9):
    c = CFG[cid]; T = topics(); end_t = time.time() + minutes * 60; done = 0
    last = int(rpc(c["head"], "eth_blockNumber", [])[0], 16); queue = {}
    log = open(os.path.join(HERE, "..", "out", f"live_{cid}.log"), "a")
    seen_kinds = {}
    while time.time() < end_t and done < max_blocks:
        try:
            head = int(rpc(c["head"], "eth_blockNumber", [])[0], 16)
            if head > last:
                lg, _ = rpc(c["head"], "eth_getLogs", [{"address": c["pm"], "fromBlock": hex(last + 1), "toBlock": hex(head)}])
                for l in lg: queue.setdefault(int(l["blockNumber"], 16), []).append(l)
                last = head
            for n in [n for n in queue if head - n > c["window"] * 0.6]: del queue[n]
            minscore = int(os.environ.get("MINSCORE", "0"))
            if minscore:
                for n in [n for n in queue if score(queue[n], T)[0] < minscore]: del queue[n]
            if not queue: time.sleep(c["blocktime"]); continue
            # rare kinds first; among equals, a kind not yet captured often; then the newest
            def prio(n):
                s, names = score(queue[n], T)
                return (s >= 12, -min(seen_kinds.get(k, 0) for k in set(names)), s, n)
            n = max(queue, key=prio); lg = queue.pop(n)
            if cid != 43114 and head - n < 1: queue[n] = lg; time.sleep(c["blocktime"]); continue
            t0 = time.time()
            path, cap = capture(cid, n - 1, n)
            s, names = score(lg, T)
            for k in set(names): seen_kinds[k] = seen_kinds.get(k, 0) + 1
            done += 1
            print(json.dumps({"block": n, "age_blocks": head - n, "seconds": round(time.time() - t0, 1), "keys": len(cap["keys"]), "kinds": sorted(set(names)), "file": os.path.relpath(path, HERE)}), file=log, flush=True)
        except Exception as e:
            print(json.dumps({"error": str(e)[:300]}), file=log, flush=True); time.sleep(1)

def settle_map(cid, lo, hi):
    """Avalanche: for blocks lo..hi read settledHeight from each header. Returns {block: settledHeight}."""
    c = CFG[cid]; out = {}
    for n in range(lo, hi + 1):
        h, _ = rpc(c["head"], "eth_getBlockByNumber", [hex(n), False]); out[n] = int(h["settledHeight"], 16)
    return out

def avax_range_for(cid, h):
    """The smallest settled range (s1, s2] that contains block h, with the blocks whose headers carry the two roots."""
    c = CFG[cid]; n = h
    sm = {}
    def sh(n):
        if n not in sm: sm[n] = int(rpc(c["head"], "eth_getBlockByNumber", [hex(n), False])[0]["settledHeight"], 16)
        return sm[n]
    b = h + 1
    while sh(b) < h: b += 1
    s2 = sh(b); s1 = sh(b - 1); a = b - 1
    return s1, s2, a, b

def ranges(cid, lo, hi, max_caps=10 ** 9):
    c = CFG[cid]; T = topics(); log = open(os.path.join(HERE, "..", "out", f"range_{cid}.log"), "a"); done = 0
    lg = []
    step = 2000
    for a in range(lo, hi + 1, step):
        r, _ = rpc(c["head"], "eth_getLogs", [{"address": c["pm"], "fromBlock": hex(a), "toBlock": hex(min(hi, a + step - 1))}], 40); lg += r
    by = {}
    for l in lg: by.setdefault(int(l["blockNumber"], 16), []).append(l)
    order = sorted(by, key=lambda n: (-score(by[n], T)[0], -n))
    covered = set()
    for n in order:
        if done >= max_caps: break
        if n in covered: continue
        try:
            s1, s2, a, b = avax_range_for(cid, n)
            if os.path.exists(os.path.join(HERE, "..", "raw", str(cid), f"{s2}.json")): covered.update(range(s1 + 1, s2 + 1)); continue
            t0 = time.time(); path, cap = capture(cid, s1, s2, a, b); covered.update(range(s1 + 1, s2 + 1)); done += 1
            print(json.dumps({"block": n, "range": [s1, s2], "rootHeaders": [a, b], "seconds": round(time.time() - t0, 1), "keys": len(cap["keys"]),
                              "kinds": sorted(set(score(by[n], T)[1])), "file": os.path.relpath(path, HERE)}), file=log, flush=True)
        except Exception as e:
            print(json.dumps({"block": n, "error": str(e)[:300]}), file=log, flush=True); time.sleep(2)
        time.sleep(1.0)

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] != "live": TRIES = 5
    if a[0] == "live": live(int(a[1]), float(a[2]), int(a[3]) if len(a) > 3 else 10 ** 9)
    elif a[0] == "range": ranges(int(a[1]), int(a[2]), int(a[3]), int(a[4]) if len(a) > 4 else 10 ** 9)
    elif a[0] == "block": print(capture(int(a[1]), int(a[2]) - 1, int(a[2]))[0])
