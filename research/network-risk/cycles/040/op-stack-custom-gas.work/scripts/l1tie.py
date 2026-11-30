"""Tie an L2 block to an output root posted on Ethereum.
For each target L2 block T: find the dispute game with the smallest L2 block number >= T (binary search over the factory's
games on Ethereum, read from two providers), recompute the output root from the L2 header at the game's block
(keccak(0 || stateRoot || messagePasserStorageRoot || blockHash), with the header hash recomputed from its fields and the
message passer storage root taken from the header's withdrawalsRoot and, where the node serves it, proven by account proof),
compare with the game's rootClaim, then walk parent hashes from that block down to T-1, recomputing every header hash.
Usage: l1tie.py <celo|xlayer> <out.json> <block> [<block> ...]"""
import sys, json, time; sys.path.insert(0, "scripts")
from lib import *
from anchor import verify_proof, rlp_decode
E = ["https://ethereum-rpc.publicnode.com", "https://rpc.mevblocker.io"]
CH = {"celo": {"l2": "https://forno.celo.org", "l2b": "https://rpc.ankr.com/celo", "dgf": "0xfbac162162f4009bb007c6debc36b1dac10af683", "type": 42},
      "xlayer": {"l2": "https://rpc.xlayer.tech", "l2b": "https://xlayerrpc.okx.com", "dgf": "0x9d4c8faeaddddeee1ed0c92dabad815c2484f675", "type": 42}}
MP = "0x4200000000000000000000000000000000000016"
sel = lambda s: h(keccak(s.encode())[:4])
name, outp, targets = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3:]]
import os
C = dict(CH[name])
if os.environ.get("L2URL"): C["l2"], C["l2b"] = os.environ["L2URL"], CH[name]["l2"]
L1N = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = L1N["number"]
def call2(to, sig, args=""):
    a = rpc(E[0], "eth_call", [{"to": to, "data": sel(sig) + args}, n1]); b = None
    try: b = rpc(E[1], "eth_call", [{"to": to, "data": sel(sig) + args}, n1], tries=3)
    except Exception as e: b = "ERR " + str(e)[:60]
    return a, a == b
def call1(to, sig, args=""):
    return rpc(E[0], "eth_call", [{"to": to, "data": sel(sig) + args}, n1])
count = q(call1(C["dgf"], "gameCount()"))
cache = {}
def game(i):
    if i in cache: return cache[i]
    r = call1(C["dgf"], "gameAtIndex(uint256)", i.to_bytes(32, "big").hex()); b = hx(r)
    g = {"index": i, "gameType": int.from_bytes(b[0:32], "big"), "createdAt": int.from_bytes(b[32:64], "big"), "proxy": "0x" + b[76:96].hex()}
    try: g["l2Block"] = q(call1(g["proxy"], "l2SequenceNumber()"))
    except Exception: g["l2Block"] = q(call1(g["proxy"], "l2BlockNumber()"))
    cache[i] = g; return g
def find(T):
    lo, hi = 0, count - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if game(mid)["l2Block"] >= T: hi = mid
        else: lo = mid + 1
    # prefer a game of the respected type that resolved for the defender, scanning forward a little
    best = None
    for i in range(lo, min(lo + 12, count)):
        g = game(i)
        if g["l2Block"] < T or g["gameType"] != C["type"]: continue
        st = q(call1(g["proxy"], "status()")); g["status"] = st
        if best is None: best = g
        if st == 2: return g
    return best
def batch_headers(url, nums):
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(n), False]} for i, n in enumerate(nums)]
    for t in range(8):
        try:
            d = post(url, body, timeout=120)
            if isinstance(d, list) and all(x.get("result") for x in d):
                d.sort(key=lambda x: x["id"]); return [x["result"] for x in d]
        except Exception as e: pass
        time.sleep(1 + t)
    raise RuntimeError("batch failed")
out = {"chain": name, "l1Block": q(n1), "l1Hash": L1N["hash"], "l1HeaderHashRecomputed": h(header_hash(L1N)) == L1N["hash"], "l1Providers": [{"rpc": e, "client": rpc(e, "web3_clientVersion", [])} for e in E],
       "l2Endpoint": C["l2"], "l2Client": rpc(C["l2"], "web3_clientVersion", []), "factory": C["dgf"], "gameCount": count, "ties": []}
for T in targets:
    L1N = rpc(E[0], "eth_getBlockByNumber", ["finalized", False]); n1 = L1N["number"]   # publicnode refuses calls at blocks that have aged out, so refresh per target
    g = find(T); P = g["proxy"]; tie = {"target": T, "game": g, "l1Block": q(n1), "l1Hash": L1N["hash"]}
    rc, same1 = call2(P, "rootClaim()"); st, same2 = call2(P, "status()"); tie["rootClaim"] = rc; tie["status"] = q(st); tie["l1ProvidersAgree"] = same1 and same2
    for s in ("createdAt()", "resolvedAt()", "gameCreator()", "claimData()", "wasRespectedGameTypeWhenCreated()", "parentIndex()"):
        try: tie[s] = call1(P, s)
        except Exception as e: tie[s] = None
    G = g["l2Block"]
    hdG = rpc(C["l2"], "eth_getBlockByNumber", [hex(G), False], accept_null=False); hdGb = rpc(C["l2b"], "eth_getBlockByNumber", [hex(G), False], accept_null=False)
    tie["l2HeaderHashRecomputed"] = h(header_hash(hdG)) == hdG["hash"]; tie["l2SecondProviderSame"] = hdGb["hash"] == hdG["hash"]
    mpr = hx(hdG["withdrawalsRoot"])
    try:
        pr = rpc(C["l2"], "eth_getProof", [MP, [], hex(G)], tries=4)
        acct = verify_proof(hx(hdG["stateRoot"]), hx(MP), [hx(x) for x in pr["accountProof"]]); f, _ = rlp_decode(acct)
        tie["messagePasserStorageRootProven"] = h(f[2]); tie["equalsHeaderWithdrawalsRoot"] = f[2] == mpr
    except Exception as e: tie["messagePasserStorageRootProven"] = None; tie["proofNote"] = str(e)[:120]
    oroot = keccak(bytes(32) + hx(hdG["stateRoot"]) + mpr + hx(hdG["hash"]))
    tie["outputRootRecomputed"] = h(oroot); tie["outputRootEqualsRootClaim"] = h(oroot) == rc
    tie["l2BlockOfGame"] = G; tie["l2HashOfGame"] = hdG["hash"]
    # walk parents from G down to T-1
    want = hdG["parentHash"]; n = G - 1; walked = 0; okc = True; low = T - 1; hashes = {}
    while n >= low:
        nums = list(range(n, max(low - 1, n - 100), -1)); hs = batch_headers(C["l2"], nums)
        for num, hd in zip(nums, hs):
            hh = h(header_hash(hd))
            if hh != want or q(hd["number"]) != num: okc = False; tie["chainBreakAt"] = num; break
            if num in (T, T - 1): hashes[num] = {"hash": hh, "stateRoot": hd["stateRoot"], "receiptsRoot": hd["receiptsRoot"]}
            want = hd["parentHash"]; walked += 1
        if not okc: break
        n = nums[-1] - 1
    if G == T: hashes[T] = {"hash": hdG["hash"], "stateRoot": hdG["stateRoot"], "receiptsRoot": hdG["receiptsRoot"]}
    tie["headersWalked"] = walked; tie["chainOk"] = okc; tie["targetHeaders"] = hashes
    tie["ok"] = bool(tie["outputRootEqualsRootClaim"] and okc and tie["l2HeaderHashRecomputed"] and tie["l1ProvidersAgree"])
    out["ties"].append(tie)
    print(T, "game", g["index"], P, "l2", G, "status", tie["status"], "rootClaim==recomputed", tie["outputRootEqualsRootClaim"], "walked", walked, "chain", okc, "mpProof", tie.get("equalsHeaderWithdrawalsRoot"), "ok", tie["ok"])
    json.dump(out, open(outp, "w"), indent=1)
json.dump(out, open(outp, "w"), indent=1)
