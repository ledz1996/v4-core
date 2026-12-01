"""A2, network half, Ethereum: the PoolManager's stETH balance rises with no transfer.
Steps: find the latest TokenRebased log of stETH; rebuild the hash of that block's header and its parent's; rebuild the
receipts root of the block from all receipts; read the pre and post totals from the TokenRebased log of the mined
report transaction; check that no log of stETH in that block names the PoolManager; walk account and storage proofs of
the PoolManager's share slot in stETH from the state roots of the parent block and of the block; compare with
balanceOf(PoolManager) answered at both blocks. Read-only JSON-RPC, no keys. Raw answers go to <outdir>.
Usage: python3 -I scripts/a2_steth.py <outdir> [rpc ...]"""
import json, sys, urllib.request, sha3, os
OUT = sys.argv[1]
RPCS = sys.argv[2:] or ["https://ethereum-rpc.publicnode.com", "https://eth.llamarpc.com", "https://rpc.ankr.com/eth", "https://eth.drpc.org", "https://1rpc.io/eth", "https://eth.merkle.io"]
PROOF_RPCS = ["https://eth.blockrazor.xyz", "https://rpc.flashbots.net", "https://eth.drpc.org", "https://ethereum.publicnode.com", "https://eth-mainnet.public.blastapi.io", "https://rpc.mevblocker.io", "https://eth.meowrpc.com", "https://ethereum-rpc.publicnode.com"]
PM = "0x000000000004444c5dc75cB358380D2e3dE08A90"
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
def k(b): return sha3.keccak_256(b).digest()
T_REBASED = "0x" + k(b"TokenRebased(uint256,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
def mk(url):
    def rpc(m, p):
        req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
        d = json.loads(urllib.request.urlopen(req, timeout=60).read())
        if "error" in d: raise RuntimeError(json.dumps(d["error"])[:300])
        return d["result"]
    return rpc
# ---- rlp and trie ----
def enc(x):
    if isinstance(x, list):
        b = b"".join(enc(i) for i in x)
        if len(b) < 56: return bytes([0xc0 + len(b)]) + b
        L = len(b).to_bytes((len(b).bit_length() + 7) // 8, "big"); return bytes([0xf7 + len(L)]) + L + b
    if len(x) == 1 and x[0] < 0x80: return x
    if len(x) < 56: return bytes([0x80 + len(x)]) + x
    L = len(x).to_bytes((len(x).bit_length() + 7) // 8, "big"); return bytes([0xb7 + len(L)]) + L + x
def dec(b, i=0):
    x = b[i]
    if x < 0x80: return b[i:i+1], i+1
    if x < 0xb8: l = x-0x80; return b[i+1:i+1+l], i+1+l
    if x < 0xc0: ll = x-0xb7; l = int.from_bytes(b[i+1:i+1+ll], "big"); return b[i+1+ll:i+1+ll+l], i+1+ll+l
    if x < 0xf8: l = x-0xc0; s = i+1
    else: ll = x-0xf7; l = int.from_bytes(b[i+1:i+1+ll], "big"); s = i+1+ll
    out = []; j = s
    while j < s+l:
        v, j = dec(b, j); out.append(v)
    return out, s+l
def nib(b): return [n for x in b for n in (x >> 4, x & 15)]
def walk(root, key, proof):
    """value at keccak(key) in the trie with this root, None if the proof shows absence"""
    path = nib(k(key)); want = root; pi = 0
    for raw in proof:
        nb = bytes.fromhex(raw[2:])
        if len(nb) >= 32: assert k(nb) == want, "node hash mismatch"
        node, _ = dec(nb)
        if len(node) == 17:
            want = node[path[pi]]; pi += 1
            if want == b"": return None
        else:
            h = nib(node[0]); seg = h[1:] if h[0] & 1 else h[2:]
            if path[pi:pi+len(seg)] != seg: return None
            pi += len(seg)
            if h[0] & 2: return node[1]
            want = node[1]
    raise Exception("proof ended early")
I = lambda h: (lambda v: v.to_bytes((v.bit_length() + 7) // 8, "big"))(int(h, 16))
H = lambda h: bytes.fromhex(h[2:])
def header_hash(h):
    f = [H(h["parentHash"]), H(h["sha3Uncles"]), H(h["miner"]), H(h["stateRoot"]), H(h["transactionsRoot"]), H(h["receiptsRoot"]), H(h["logsBloom"]),
         I(h["difficulty"]), I(h["number"]), I(h["gasLimit"]), I(h["gasUsed"]), I(h["timestamp"]), H(h["extraData"]), H(h["mixHash"]), H(h["nonce"])]
    for name, kind in (("baseFeePerGas", I), ("withdrawalsRoot", H), ("blobGasUsed", I), ("excessBlobGas", I), ("parentBeaconBlockRoot", H), ("requestsHash", H)):
        if name in h and h[name] is not None: f.append(kind(h[name]))
    return "0x" + k(enc(f)).hex()
def rec(r):
    st = I(r["status"]) if "status" in r else H(r["root"])
    body = enc([st, I(r["cumulativeGasUsed"]), H(r["logsBloom"]), [[H(l["address"]), [H(t) for t in l["topics"]], H(l["data"])] for l in r["logs"]]])
    t = int(r.get("type", "0x0"), 16)
    return body if t == 0 else bytes([t]) + body
def hp(ns, leaf):
    f = 2 if leaf else 0
    ns = ([f + 1] + ns) if len(ns) % 2 else ([f, 0] + ns)
    return bytes(ns[i] * 16 + ns[i + 1] for i in range(0, len(ns), 2))
def ref(node):
    e = enc(node); return node if len(e) < 32 else k(e)
def build(items):
    if len(items) == 1:
        kk, v = items[0]; return [hp(kk, True), v]
    pre = os.path.commonprefix([kk for kk, _ in items])
    if pre: return [hp(pre, False), ref(build([(kk[len(pre):], v) for kk, v in items]))]
    br = [b""] * 17
    for i in range(16):
        sub = [(kk[1:], v) for kk, v in items if kk and kk[0] == i]
        if sub: br[i] = ref(build(sub))
    for kk, v in items:
        if not kk: br[16] = v
    return br
def receipts_root(rs):
    items = [(nib(enc(I(hex(i)) if i else b"")), rec(r)) for i, r in enumerate(rs)]
    return "0x" + k(enc(build(items))).hex()
res = {"poolManager": PM, "stETH": STETH, "topicTokenRebased": T_REBASED, "attempts": []}
raw = {}
done = False
for url in RPCS:
    rpc = mk(url); att = {"rpc": url}
    try:
        head = int(rpc("eth_blockNumber", []), 16); att["head"] = head
        log = None; hi = head
        while hi > head - 60000 and log is None:
            lo = hi - 4999
            ls = rpc("eth_getLogs", [{"address": STETH, "topics": [T_REBASED], "fromBlock": hex(lo), "toBlock": hex(hi)}])
            if ls: log = ls[-1]
            hi = lo - 1
        if log is None: raise RuntimeError("no TokenRebased log in the last 60000 blocks")
        N = int(log["blockNumber"], 16); att["block"] = N; att["tx"] = log["transactionHash"]
        hN = rpc("eth_getBlockByNumber", [hex(N), False]); hP = rpc("eth_getBlockByNumber", [hex(N - 1), False])
        att["headerHashRebuilt"] = header_hash(hN); att["headerHashServed"] = hN["hash"]
        att["parentHashRebuilt"] = header_hash(hP); att["parentHashInHeader"] = hN["parentHash"]
        assert att["headerHashRebuilt"] == hN["hash"] and att["parentHashRebuilt"] == hN["parentHash"], "header hash"
        rs = rpc("eth_getBlockReceipts", [hex(N)])
        att["receiptsRootRebuilt"] = receipts_root(rs); att["receiptsRootHeader"] = hN["receiptsRoot"]; att["receipts"] = len(rs)
        assert att["receiptsRootRebuilt"] == hN["receiptsRoot"], "receipts root"
        pm32 = "0x" + "0" * 24 + PM[2:].lower()
        steth_logs = [l for r in rs for l in r["logs"] if l["address"].lower() == STETH.lower()]
        att["stETHLogsInBlock"] = len(steth_logs)
        att["stETHLogsNamingPoolManager"] = [l for l in steth_logs if pm32 in [t.lower() for t in l["topics"]] or PM[2:].lower() in l["data"].lower()]
        att["anyLogInBlockWithPoolManagerTopic"] = sum(1 for r in rs for l in r["logs"] if pm32 in [t.lower() for t in l["topics"]])
        att["logsEmittedByPoolManagerInBlock"] = sum(1 for r in rs for l in r["logs"] if l["address"].lower() == PM.lower())
        rb = [l for l in steth_logs if l["topics"][0] == T_REBASED][-1]
        d = H(rb["data"]); w = [int.from_bytes(d[i:i+32], "big") for i in range(0, len(d), 32)]
        att["tokenRebased"] = {"reportTimestamp": int(rb["topics"][1], 16), "timeElapsed": w[0], "preTotalShares": str(w[1]), "preTotalEther": str(w[2]), "postTotalShares": str(w[3]), "postTotalEther": str(w[4]), "sharesMintedAsFees": str(w[5])}
        txr = [r for r in rs if r["transactionHash"] == log["transactionHash"]][0]
        att["reportTx"] = {"hash": txr["transactionHash"], "from": txr["from"], "to": txr["to"], "status": txr["status"], "logs": len(txr["logs"])}
        slot = k(bytes(12) + H(PM) + (0).to_bytes(32, "big"))
        shares = {}; att["proofAttempts"] = []
        for purl in [url] + [u for u in PROOF_RPCS if u != url]:
            prpc = mk(purl); pa = {"rpc": purl}
            try:
                for name, hdr in (("parent", hP), ("block", hN)):
                    bn = hdr["number"]
                    pr = prpc("eth_getProof", [STETH, ["0x" + slot.hex()], bn])
                    raw["proof_" + name] = pr
                    acct = walk(H(hdr["stateRoot"]), H(STETH), pr["accountProof"])
                    a = dec(acct)[0]; sroot = a[2]
                    v = walk(sroot, slot, pr["storageProof"][0]["proof"])
                    shares[name] = int.from_bytes(dec(v)[0], "big") if v is not None else 0
                    att["stateRoot_" + name] = hdr["stateRoot"]; att["storageRoot_" + name] = "0x" + sroot.hex()
                pa["ok"] = True; att["proofAttempts"].append(pa); break
            except Exception as e:
                pa["error"] = repr(e)[:300]; att["proofAttempts"].append(pa); shares = {}
        for purl in [url] + [u for u in PROOF_RPCS if u != url]:
            try:
                prpc = mk(purl)
                for name, hdr in (("parent", hP), ("block", hN)):
                    bo = prpc("eth_call", [{"to": STETH, "data": "0x70a08231" + "0" * 24 + PM[2:]}, hdr["number"]])
                    att["balanceOf_" + name] = str(int(bo, 16))
                    so = prpc("eth_call", [{"to": STETH, "data": "0xf5eb42dc" + "0" * 24 + PM[2:]}, hdr["number"]])
                    att["sharesOf_" + name] = str(int(so, 16))
                att["balanceOfFrom"] = purl; break
            except Exception as e:
                att.setdefault("callErrors", []).append({"rpc": purl, "error": repr(e)[:200]})
        att["provenShares"] = {x: str(y) for x, y in shares.items()}
        if shares:
            att["computedBalanceBefore"] = str(shares["parent"] * w[2] // w[1]); att["computedBalanceAfter"] = str(shares["block"] * w[4] // w[3])
        if "balanceOf_block" in att: att["rise"] = str(int(att["balanceOf_block"]) - int(att["balanceOf_parent"]))
        raw["receipt_report"] = txr; raw["header"] = hN; raw["parent"] = hP
        att["ok"] = True; done = True
    except Exception as e:
        att["error"] = repr(e)[:400]
    res["attempts"].append(att); print(json.dumps(att, indent=1)[:3000])
    if done: break
json.dump(res, open(OUT + "/steth_rebase_summary.json", "w"), indent=1); json.dump(raw, open(OUT + "/steth_rebase_raw.json", "w"))
