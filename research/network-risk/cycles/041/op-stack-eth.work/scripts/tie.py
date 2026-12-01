"""Tie one mined PoolManager swap of an OP Stack chain to a dispute game claim on Ethereum.
1. Ethereum, finalized block, two providers: the registry's anchor game and the newest games of the respected type.
2. Choose the most settled game (anchor game, else resolved for the defender, else in progress) for which an L2 endpoint serves proofs.
3. Recompute the output root from the L2 header at the game's block: keccak(0 || stateRoot || messagePasserStorageRoot || blockHash),
   the header hash recomputed from its fields, the message passer storage root proven by account proof and compared with the header's
   withdrawalsRoot. Super root games: extraData must be 0x01 || timestamp || chainId || outputRoot and keccak(extraData) the rootClaim.
4. Find the newest Swap log of the PoolManager at or below that block that is the pool's only event in its block and whose pool key is
   known to the PositionManager (key authenticated by keccak(abi.encode(key)) == pool id).
5. Walk parent hashes from the game's block down to the block before the swap, recomputing every header hash.
6. Prove slot0, both fee growth words, liquidity and the tick bitmap word of the pool before and after, against the two state roots.
7. Recompute the receipts root of the swap's block from its receipts and find the Swap log in them.
8. Apply the source's single step swap math (two transcriptions) to the proven words before; compare with the log and the proven words after.
Usage: tie.py <chainId> <out.json> [maxLogWindows]"""
import sys, json, time; sys.path.insert(0, "scripts"); sys.path.insert(0, "/home/user/v4-core/research/network-risk/tools/opdiff")
from lib import *
from anchor import verify_proof, rlp_decode
import swapmath2 as S2, v4math as V1
E = ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org"]
NET = json.load(open("/home/user/v4-core/research/network-risk/state/networks.json"))["networks"]
CH = {10: {"l2": ["https://optimism.drpc.org", "https://mainnet.optimism.io"], "l2b": "https://optimism-rpc.publicnode.com", "kind": "super", "gen": (1686068903, 105235063, 2), "logs": ["https://mainnet.optimism.io"], "ptries": 6},
      8453: {"l2": ["https://base.drpc.org"], "l2b": "https://mainnet.base.org", "kind": "agg", "step": 100, "logs": ["https://base-rpc.publicnode.com"], "hdr": ["https://base-rpc.publicnode.com"], "ptries": 8},
      130: {"l2": ["https://mainnet.unichain.org"], "l2b": "https://unichain-rpc.publicnode.com", "kind": "super", "gen": (1730748359, 0, 1)},
      7777777: {"l2": ["https://rpc.zora.energy"], "l2b": "https://zora.drpc.org", "kind": "output", "step": 2000},
      480: {"l2": ["https://worldchain-mainnet.g.alchemy.com/public"], "l2b": "https://480.rpc.thirdweb.com", "kind": "output", "rcpt": "https://480.rpc.thirdweb.com", "step": 100},
      57073: {"l2": ["https://rpc-gel.inkonchain.com"], "l2b": "https://rpc-qnd.inkonchain.com", "kind": "super", "gen": (1733498411, 0, 1)},
      1868: {"l2": ["https://rpc.soneium.org"], "l2b": "https://soneium-rpc.publicnode.com", "kind": "super", "gen": (1733134751, 0, 2)}}
MP = "0x4200000000000000000000000000000000000016"
SWAP = h(keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)"))
sel = lambda s: h(keccak(s.encode())[:4])
cid = int(sys.argv[1]); outp = sys.argv[2]; MAXW = int(sys.argv[3]) if len(sys.argv) > 3 else 40
C = CH[cid]; N = [n for n in NET if n["chainId"] == cid][0]; PM = N["poolManager"].lower(); POSM = N["contracts"]["PositionManager"]
P1 = json.load(open("out/l1probe.json"))["chains"][str(cid)]; CEN = json.load(open("out/census.json"))["chains"][str(cid)]
out = {"chainId": cid, "poolManager": PM, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
F = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = F["number"]; F2 = rpc(E[1], "eth_getBlockByNumber", [n1, False])
out["l1"] = {"block": q(n1), "hash": F["hash"], "hashRecomputed": h(header_hash(F)) == F["hash"], "secondProviderSameHash": F2["hash"] == F["hash"],
             "providers": [{"rpc": e, "client": rpc(e, "web3_clientVersion", [])} for e in E]}
def call2(to, sig, args=""):
    a = rpc(E[0], "eth_call", [{"to": to, "data": sel(sig) + args}, n1])
    try: b = rpc(E[1], "eth_call", [{"to": to, "data": sel(sig) + args}, n1], tries=4)
    except Exception as e: b = "ERR " + str(e)[:80]
    return a, a == b
def sx(v, bits): return v - (1 << bits) if v >> (bits - 1) else v
def gameinfo(proxy):
    g = {"proxy": proxy, "agree": True}
    for s in ("rootClaim()", "l2SequenceNumber()", "status()", "resolvedAt()", "createdAt()", "gameCreator()", "extraData()", "gameType()", "claimDataLen()", "wasRespectedGameTypeWhenCreated()"):
        try:
            v, same = call2(proxy, s); g[s] = v; g["agree"] &= same
        except Exception as e: g[s] = None
    return g
def l2block_of(g):
    seq = q(g["l2SequenceNumber()"])
    if C["kind"] == "super":
        t0, n0, bt = C["gen"]; return n0 + (seq - t0) // bt, seq
    return seq, None
# candidates: anchor game first, then resolved games oldest first, then the newest game in progress
anchor_game = "0x" + rpc(E[0], "eth_call", [{"to": P1["asr"], "data": sel("anchorGame()")}, n1])[-40:]
anchor_root = rpc(E[0], "eth_call", [{"to": P1["asr"], "data": sel("getAnchorRoot()")}, n1])
out["anchor"] = {"registry": P1["asr"], "anchorGame": anchor_game, "getAnchorRoot": anchor_root, "respectedGameType": P1["respected"]}
cands = [("anchor game of the registry", anchor_game)]
res = [g for g in CEN["games"] if g["gameType"] == P1["respected"] and g["status()"] and q(g["status()"]) == 2]
cands += [("resolved for the defender", g["proxy"]) for g in sorted(res, key=lambda g: -g["index"])[:3]]
prog = [g for g in CEN["games"] if g["gameType"] == P1["respected"] and g["status()"] and q(g["status()"]) == 0]
cands += [("in progress", g["proxy"]) for g in sorted(prog, key=lambda g: g["index"])[:1] + sorted(prog, key=lambda g: -g["index"])[:1]]
chosen = None; out["candidatesTried"] = []
for cls, proxy in cands:
    g = gameinfo(proxy); G, ts = l2block_of(g)
    for L2 in C["l2"]:
        try:
            rpc(L2, "eth_getProof", [MP, [], hex(G)], tries=C.get("ptries", 3)); rpc(L2, "eth_getProof", [PM, [], hex(G - 3000)], tries=C.get("ptries", 3))
            chosen = (cls, g, G, ts, L2); break
        except Exception as e:
            out["candidatesTried"].append({"class": cls, "proxy": proxy, "l2Block": G, "endpoint": L2, "error": str(e)[:100]})
    if chosen: break
if not chosen:
    out["result"] = "no game for which an endpoint serves proofs"; json.dump(out, open(outp, "w"), indent=1); print(cid, out["result"]); sys.exit(1)
cls, g, G, ts, L2 = chosen; L2B = C["l2b"]
out["game"] = dict(g, **{"class": cls, "l2Block": G, "superTimestamp": ts, "statusInt": q(g["status()"]), "factory": P1["dgf"]})
out["l2"] = {"endpoint": L2, "client": rpc(L2, "web3_clientVersion", []), "second": L2B, "secondClient": rpc(L2B, "web3_clientVersion", [])}
def header(n, url=None): return rpc(url or L2, "eth_getBlockByNumber", [hex(n), False], accept_null=False)
def acct_proof(addr, slots, n, root):
    pr = rpc(L2, "eth_getProof", [addr, ["0x" + format(s, "064x") for s in slots], hex(n)], tries=8)
    acct = verify_proof(hx(root), hx(addr), [hx(x) for x in pr["accountProof"]])
    if acct == b"": raise RuntimeError("account absent")
    f, _ = rlp_decode(acct); vals = []
    for s, sp in zip(slots, pr["storageProof"]):
        v = verify_proof(f[2], s.to_bytes(32, "big"), [hx(x) for x in sp["proof"]])
        vals.append(int.from_bytes(rlp_decode(v)[0], "big") if v else 0)
    return {"storageRoot": h(f[2]), "codeHash": h(f[3]), "balance": int.from_bytes(f[1], "big"), "values": vals, "raw": pr}
# 3. output root at G
hdG = header(G); hdGb = header(G, L2B)
t = {"l2Block": G, "hash": hdG["hash"], "stateRoot": hdG["stateRoot"], "timestamp": q(hdG["timestamp"]), "hashRecomputed": h(header_hash(hdG)) == hdG["hash"], "secondProviderSameHash": hdGb["hash"] == hdG["hash"]}
if ts is not None:
    nxt = header(G + 1); t["timestampCovers"] = q(hdG["timestamp"]) <= ts < q(nxt["timestamp"])
mpa = acct_proof(MP, [], G, hdG["stateRoot"]); t["messagePasserStorageRootProven"] = mpa["storageRoot"]; t["headerWithdrawalsRoot"] = hdG.get("withdrawalsRoot")
t["provenEqualsHeaderWithdrawalsRoot"] = mpa["storageRoot"] == hdG.get("withdrawalsRoot")
oroot = keccak(bytes(32) + hx(hdG["stateRoot"]) + hx(mpa["storageRoot"]) + hx(hdG["hash"])); t["outputRootRecomputed"] = h(oroot)
rc = g["rootClaim()"]
if C["kind"] == "super":
    ed = hx(g["extraData()"]); n = int.from_bytes(ed[32:64], "big"); pre = ed[64:64 + n]
    t["superPreimage"] = h(pre); t["superVersion"] = pre[0]; t["superTimestamp"] = int.from_bytes(pre[1:9], "big"); t["superChains"] = (len(pre) - 9) // 64
    t["superChainId"] = int.from_bytes(pre[9:41], "big"); t["superOutputRoot"] = h(pre[41:73])
    t["keccakPreimageEqualsRootClaim"] = h(keccak(pre)) == rc
    t["claimBindsOutputRoot"] = bool(t["keccakPreimageEqualsRootClaim"] and len(pre) == 73 and pre[0] == 1 and t["superTimestamp"] == ts and t["superChainId"] == cid and pre[41:73] == oroot)
else:
    t["claimBindsOutputRoot"] = h(oroot) == rc
    if C["kind"] == "agg":
        ed = hx(g["extraData()"]); n = int.from_bytes(ed[32:64], "big"); body = ed[64:64 + n]
        t["aggParent"] = h(body[32:52]); inter = [h(body[52 + 32 * i:84 + 32 * i]) for i in range((n - 52) // 32)]; t["aggIntermediateRoots"] = len(inter); t["aggLastIntermediateEqualsClaim"] = inter[-1] == rc if inter else None
out["gameBlock"] = t; json.dump(out, open(outp, "w"), indent=1)
print(cid, "game", g["proxy"], cls, "status", q(g["status()"]), "l2", G, "claim binds recomputed output root:", t["claimBindsOutputRoot"], "mp proof==withdrawalsRoot:", t["provenEqualsHeaderWithdrawalsRoot"], flush=True)
# 4. swap search
def logs(a, b):
    err = None
    for u in C.get("logs", []) + [L2] + ([L2B] if L2B else []):
        try: return rpc(u, "eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "address": PM}], tries=2)
        except Exception as e: err = e
    raise err
def poolkey(pid):
    r = hx(rpc(L2, "eth_call", [{"to": POSM, "data": sel("poolKeys(bytes25)") + pid[2:52] + "0" * 14}, hex(G)]))
    if len(r) < 160 or int.from_bytes(r, "big") == 0: return None
    if h(keccak(r[:160])) != pid: return None
    return {"currency0": "0x" + r[12:32].hex(), "currency1": "0x" + r[44:64].hex(), "fee": int.from_bytes(r[64:96], "big"), "tickSpacing": sx(int.from_bytes(r[125:128], "big"), 24), "hooks": "0x" + r[140:160].hex(), "raw": h(r[:160])}
def decode_swap(l):
    d = hx(l["data"]); w = [int.from_bytes(d[i:i + 32], "big") for i in range(0, 192, 32)]
    return {"id": l["topics"][1], "sender": "0x" + l["topics"][2][-40:], "amount0": sx(w[0], 256), "amount1": sx(w[1], 256), "sqrtP": w[2], "L": w[3], "tick": sx(w[4] & 0xffffff, 24), "fee": w[5]}
def slot0_fields(w): return {"sqrtP": w & ((1 << 160) - 1), "tick": sx((w >> 160) & 0xffffff, 24), "pf": (w >> 184) & 0xffffff, "lpFee": (w >> 208) & 0xffffff}
def try_swap(l, blocklogs):
    T = q(l["blockNumber"]); sw = decode_swap(l); pid = sw["id"]
    same = [x for x in blocklogs if q(x["blockNumber"]) == T and len(x["topics"]) > 1 and x["topics"][1] == pid]
    if len(same) != 1: return {"skip": "pool has %d events in the block" % len(same)}
    key = poolkey(pid)
    if not key: return {"skip": "pool key not known to the PositionManager"}
    if sw["amount0"] == 0 or sw["amount1"] == 0: return {"skip": "zero amount"}
    base = int.from_bytes(keccak(hx(pid) + (6).to_bytes(32, "big")), "big")
    h0, h1 = header(T - 1), header(T)
    if h(header_hash(h0)) != h0["hash"] or h(header_hash(h1)) != h1["hash"] or h1["parentHash"] != h0["hash"]: return {"skip": "header hash"}
    a0 = acct_proof(PM, [base, base + 1, base + 2, base + 3], T - 1, h0["stateRoot"])
    pre = slot0_fields(a0["values"][0]); pre["L"] = a0["values"][3]; z = sw["amount0"] < 0
    pre["fg"] = a0["values"][1] if z else a0["values"][2]
    sp = key["tickSpacing"]; wp = (S2.compress(pre["tick"], sp) if z else S2.compress(pre["tick"], sp) + 1) >> 8
    bslot = int.from_bytes(keccak((wp % (1 << 256)).to_bytes(32, "big") + (base + 5).to_bytes(32, "big")), "big")
    ab = acct_proof(PM, [bslot], T - 1, h0["stateRoot"]); word = ab["values"][0]
    tn, init, wp2 = S2.next_tick_in_word(lambda _: word, pre["tick"], sp, z)
    assert wp2 == wp
    tn = max(-887272, min(887272, tn)); target = V1.get_sqrt_price_at_tick(tn); real = S2.price_at_tick_real(tn)
    tgt_route2_ok = abs(real - target) / real < 1e-12
    fee = sw["fee"]; res = None; mode = None
    for mode, spec in (("exact input", sw["amount0"] if z else sw["amount1"]), ("exact output", sw["amount1"] if z else sw["amount0"])):
        try: r = S2.single_step_swap(pre, spec, z, target, fee)
        except S2.Rev: r = None
        if r and r["sqrtP"] == sw["sqrtP"] and r["amount0"] == sw["amount0"] and r["amount1"] == sw["amount1"]: res = r; break
    if not res: return {"skip": "not a single step that stops before the next tick (or a limit, a hook amount or several steps)"}
    spec = sw["amount0"] if (z == (mode == "exact input")) else sw["amount1"]
    # route 1: tools/opdiff/v4math.py
    n1_, ain1, aout1, f1 = V1.compute_swap_step(pre["sqrtP"], target, pre["L"], spec, fee)
    pfdir = (pre["pf"] & 0xfff) if z else (pre["pf"] >> 12); lp1 = f1
    if pfdir > 0: lp1 = f1 - (f1 if fee == pfdir else (ain1 + f1) * pfdir // 10 ** 6)
    fg1 = (pre["fg"] + V1.div(V1.mul(lp1, 1 << 128), pre["L"])) % (1 << 256)
    tick1 = V1.get_tick_at_sqrt_price(n1_); tick2, treal = S2.tick_of_price_real(res["sqrtP"])
    a1 = acct_proof(PM, [base, base + 1, base + 2, base + 3], T, h1["stateRoot"]); post = slot0_fields(a1["values"][0])
    exp_fee = pre["lpFee"] if pfdir == 0 else pfdir + pre["lpFee"] - pfdir * pre["lpFee"] // 10 ** 6
    chk = {"route2.sqrtPrice==log": res["sqrtP"] == sw["sqrtP"], "route1.sqrtPrice==log": n1_ == sw["sqrtP"], "provenAfter.sqrtPrice==log": post["sqrtP"] == sw["sqrtP"],
           "route1.amounts==route2": (ain1, aout1) == (res["amountIn"], res["amountOut"]), "route2.amounts==log": True,
           "route1.tick==log": tick1 == sw["tick"], "route2.tick==log": tick2 == sw["tick"], "provenAfter.tick==log": post["tick"] == sw["tick"],
           "liquidity: provenBefore==log==provenAfter": pre["L"] == sw["L"] == a1["values"][3],
           "feeGrowth input side: route2==provenAfter": res["fg"] == a1["values"][1 if z else 2], "feeGrowth input side: route1==provenAfter": fg1 == a1["values"][1 if z else 2],
           "feeGrowth other side unchanged": a0["values"][2 if z else 1] == a1["values"][2 if z else 1],
           "slot0 fees unchanged": (pre["pf"], pre["lpFee"]) == (post["pf"], post["lpFee"]),
           "target price: two routes within 1e-12": bool(tgt_route2_ok), "stops before target": (res["sqrtP"] > target) if z else (res["sqrtP"] < target)}
    return {"block": T, "tx": l["transactionHash"], "logIndex": q(l["logIndex"]), "poolId": pid, "key": key, "zeroForOne": z, "mode": mode, "log": sw, "before": dict(pre, feeGrowth0=a0["values"][1], feeGrowth1=a0["values"][2], slot0Word=hex(a0["values"][0])),
            "after": dict(post, L=a1["values"][3], feeGrowth0=a1["values"][1], feeGrowth1=a1["values"][2], slot0Word=hex(a1["values"][0])),
            "bitmap": {"wordPos": wp, "word": hex(word), "nextTick": tn, "initialized": init, "targetSqrtPrice": target}, "computed": res, "loggedFeeEqualsSlot0Formula": exp_fee == fee,
            "feeGrowthDelta": (a1["values"][1 if z else 2] - pre["fg"]) % (1 << 256), "checks": chk, "ok": all(chk.values()),
            "headers": {"before": {"n": T - 1, "hash": h0["hash"], "stateRoot": h0["stateRoot"]}, "after": {"n": T, "hash": h1["hash"], "stateRoot": h1["stateRoot"], "receiptsRoot": h1["receiptsRoot"]}},
            "storageRootBefore": a0["storageRoot"], "storageRootAfter": a1["storageRoot"], "codeHash": a1["codeHash"],
            "proofs": {"before": a0["raw"], "bitmap": ab["raw"], "after": a1["raw"]}, "slots": {"base": hex(base), "bitmap": hex(bslot)}}
found = None; hi = G; step_ = C.get("step", 1000); skipped = {}; windows = 0
while not found and windows < MAXW:
    lo = hi - step_ + 1
    try: ls = logs(lo, hi)
    except Exception as e:
        if step_ > 100: step_ = max(100, step_ // 2); continue
        raise
    windows += 1
    for l in sorted([x for x in ls if x["topics"][0] == SWAP], key=lambda x: (-q(x["blockNumber"]), -q(x["logIndex"]))):
        try: r = try_swap(l, ls)
        except Exception as e: r = {"skip": "error " + str(e)[:80]}
        if "skip" in r: skipped[r["skip"]] = skipped.get(r["skip"], 0) + 1; continue
        found = r; break
    hi = lo - 1
out["swapSearch"] = {"windows": windows, "lowestBlockSearched": hi + 1, "skipped": skipped}
if not found:
    out["result"] = "no usable swap found"; json.dump(out, open(outp, "w"), indent=1); print(cid, out["result"], skipped); sys.exit(1)
out["swap"] = found; T = found["block"]; json.dump(out, open(outp, "w"), indent=1)
print(cid, "swap block", T, found["tx"], found["mode"], "checks ok:", found["ok"], {k: v for k, v in found["checks"].items() if not v}, flush=True)
# 5. header walk G -> T-1
def batch_headers(nums):
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(n), False]} for i, n in enumerate(nums)]
    urls = C.get("hdr", []) + [L2, L2B]
    for k in range(6):
        for u in urls:
            try:
                d = post(u, body, timeout=120)
                if isinstance(d, list) and len(d) == len(nums) and all(x.get("result") for x in d):
                    d.sort(key=lambda x: x["id"]); return [x["result"] for x in d]
            except Exception as e: pass
        time.sleep(1 + k)
    res = []
    for n in nums:
        for u in urls * 3:
            try: res.append(rpc(u, "eth_getBlockByNumber", [hex(n), False], tries=3, accept_null=False)); break
            except Exception as e: err = e
        else: raise RuntimeError("headers failed: " + str(err)[:100])
    return res
want = hdG["parentHash"]; n = G - 1; walked = 0; okc = True; low = T - 1; seen = {}
while n >= low and okc:
    nums = list(range(n, max(low - 1, n - 100), -1))
    for num, hd in zip(nums, batch_headers(nums)):
        hh = h(header_hash(hd))
        if hh != want or q(hd["number"]) != num: okc = False; out["chainBreakAt"] = num; break
        if num in (T, T - 1): seen[num] = hh
        want = hd["parentHash"]; walked += 1
    n = nums[-1] - 1
if G == T: seen[T] = hdG["hash"]
out["walk"] = {"from": G, "to": T - 1, "headers": walked, "linked": okc, "reachesSwapHeaders": seen.get(T) == found["headers"]["after"]["hash"] and seen.get(T - 1) == found["headers"]["before"]["hash"]}
# 7. receipts root of T
try:
    rc_url = C.get("rcpt", L2); rcs = rpc(rc_url, "eth_getBlockReceipts", [hex(T)], tries=5); enc = []
    for r in rcs:
        lg = [[hx(x["address"]), [hx(tp) for tp in x["topics"]], hx(x["data"])] for x in r["logs"]]
        body = [q(r["status"]), q(r["cumulativeGasUsed"]), hx(r["logsBloom"]), lg]
        ty = q(r["type"])
        if ty == 0x7e:
            if r.get("depositNonce") is not None: body.append(q(r["depositNonce"]))
            if r.get("depositReceiptVersion") is not None: body.append(q(r["depositReceiptVersion"]))
        e_ = rlp(body) if ty == 0 else bytes([ty]) + rlp(body)
        enc.append(e_)
    root = index_trie_root(enc); hit = [x for r in rcs for x in r["logs"] if x["transactionHash"] == found["tx"] and q(x["logIndex"]) == found["logIndex"]]
    out["receipts"] = {"endpoint": rc_url, "count": len(rcs), "rootRecomputed": h(root), "equalsHeader": h(root) == found["headers"]["after"]["receiptsRoot"],
                       "swapLogInReceipts": bool(hit) and hit[0]["address"].lower() == PM and hit[0]["topics"][0] == SWAP and decode_swap(hit[0]) == found["log"]}
except Exception as e: out["receipts"] = {"error": str(e)[:200]}
tb = out["gameBlock"]
out["ok"] = bool(out["l1"]["hashRecomputed"] and out["l1"]["secondProviderSameHash"] and g["agree"] and tb["hashRecomputed"] and tb["secondProviderSameHash"] and tb["provenEqualsHeaderWithdrawalsRoot"] and tb["claimBindsOutputRoot"]
                 and out["walk"]["linked"] and out["walk"]["reachesSwapHeaders"] and found["ok"] and out["receipts"].get("equalsHeader") and out["receipts"].get("swapLogInReceipts"))
out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(out, open(outp, "w"), indent=1)
print(cid, "walk", out["walk"], "receipts", {k: v for k, v in out["receipts"].items() if k != "rootRecomputed"}, "OK" if out["ok"] else "NOT OK", flush=True)
