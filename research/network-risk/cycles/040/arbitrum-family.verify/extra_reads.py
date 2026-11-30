"""Read-only queries behind the two finding verdicts and the comparison with the researcher.
These were first run inline; this file holds the same code so that they can be run again.
usage: extra_reads.py validators | confirm | period | cm | histcall | compare | startlines <replay.wasm>"""
import json, sys, struct, subprocess, datetime, collections
from vk import keccak, rpc, h2b, header_rlp, rlp_enc, trie_root, qty

def sel(s): return "0x" + keccak(s.encode())[:4].hex()
ROLL = {"42161": "0x4DCeB440657f21083db8aDd07665f8ddBe1DCfc0", "4663": "0x23A19d23e89166adedbDcB432518AB01e4272D94", "99901": "0x508C173dFe5F737B3493195Bf785d71fA76fD217"}
ETH = ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io"]
HYP = ["https://rpc.hypurrscan.io", "https://rpc.hyperliquid.xyz/evm", "https://hyperliquid.drpc.org"]
T_CREATED = "0x901c3aee23cf4478825462caaab375c606ab83516060388344f0650340753630"
T_CONFIRMED = "0x" + keccak(b"AssertionConfirmed(bytes32,bytes32,bytes32)").hex()

def receipts_root(u, n):
    rc = rpc(u, "eth_getBlockReceipts", [hex(n)]); pairs = {}
    for i, r in enumerate(rc):
        logs = [[h2b(l["address"]), [h2b(t) for t in l["topics"]], h2b(l["data"])] for l in r["logs"]]
        body = rlp_enc([qty(r["status"]), qty(r["cumulativeGasUsed"]), h2b(r["logsBloom"]), logs]); ty = int(r.get("type", "0x0"), 16)
        pairs[rlp_enc(qty(hex(i)))] = body if ty == 0 else bytes([ty]) + body
    return "0x" + trie_root(pairs).hex(), len(rc)

def validators():
    out = {}
    for cid, urls in (("4663", ETH), ("99901", HYP[:2]), ("42161", ETH[:1])):
        addr = ROLL[cid]; u = urls[0]
        b = h2b(rpc(u, "eth_call", [{"to": addr, "data": sel("getValidators()")}, "latest"]))
        n = int.from_bytes(b[32:64], "big"); vals = ["0x" + b[64 + 32 * i + 12:96 + 32 * i].hex() for i in range(n)]
        info = []
        for v in vals:
            info.append({"validator": v, "codeLen": len(h2b(rpc(u, "eth_getCode", [v, "latest"]))), "nonce": int(rpc(u, "eth_getTransactionCount", [v, "latest"]), 16),
                         "isStaked": int(rpc(u, "eth_call", [{"to": addr, "data": sel("isStaked(address)") + v[2:].rjust(64, "0")}, "latest"]), 16)})
        o = {"validators": info}
        for s in ("validatorWhitelistDisabled()", "validatorAfkBlocks()", "confirmPeriodBlocks()", "owner()", "challengeManager()", "anyTrustFastConfirmer()", "stakerCount()", "baseStake()"):
            o[s] = [rpc(x, "eth_call", [{"to": addr, "data": sel(s)}, "latest"]) for x in urls]
        o["ownerCodeLen"] = len(h2b(rpc(u, "eth_getCode", ["0x" + o["owner()"][0][-40:], "latest"])))
        out[cid] = o
    for u in HYP:
        h = rpc(u, "eth_getBlockByNumber", ["latest", False])
        rec = {"number": int(h["number"], 16), "stateRoot": h["stateRoot"], "receiptsRoot": h["receiptsRoot"], "rlpHashEqualsHash": "0x" + keccak(header_rlp(h)).hex() == h["hash"]}
        try: rpc(u, "eth_getProof", [ROLL["99901"], ["0x68"], h["number"]], tries=1); rec["getProof"] = "answered"
        except Exception as e: rec["getProof"] = "ERR " + str(e)[-150:]
        out.setdefault("hyperevmHeader", {})[u] = rec
    json.dump(out, open("out/f1_validators.json", "w"), indent=1); print(json.dumps(out, indent=1)[:3000])

def confirm():
    u = HYP[0]; R = ROLL["99901"]; a = json.load(open("out/r2c_assertion_99901.json"))
    h = rpc(u, "eth_getBlockByNumber", ["latest", False]); n = int(h["number"], 16)
    h2 = rpc(u, "eth_getBlockByNumber", [hex(n - 86400), False])
    log = None; hi = n
    while log is None and hi > n - 30000:
        r = rpc(u, "eth_getLogs", [{"address": R, "fromBlock": hex(hi - 999), "toBlock": hex(hi), "topics": [T_CONFIRMED, a["latestConfirmed"]]}])
        if r: log = r[0]
        hi -= 1000
    cb = int(log["blockNumber"], 16)
    assert log["data"][2:66] == a["l2BlockHash"][2:] and log["data"][66:130] == a["sendRoot"][2:]
    hb = rpc(u, "eth_getBlockByNumber", [hex(cb), False]); assert "0x" + keccak(header_rlp(hb)).hex() == hb["hash"]
    root, cnt = receipts_root(u, cb); tx = rpc(u, "eth_getTransactionByHash", [log["transactionHash"]])
    out = {"confirmPeriodSeconds": int(h["timestamp"], 16) - int(h2["timestamp"], 16), "assertionConfirmedLog": log, "confirmBlock": cb, "createdBlock": a["logBlock"],
           "receipts": cnt, "receiptsRecomputed": root, "headerReceiptsRoot": hb["receiptsRoot"], "confirmTxFrom": tx["from"]}
    json.dump(out, open("out/f1_elysium_confirm.json", "w"), indent=1); print(out)

def period():
    u, u2 = HYP[0], HYP[1]; R = ROLL["99901"]
    def logs(lo, hi, topics=None):
        f = {"address": R, "fromBlock": hex(lo), "toBlock": hex(hi)}
        if topics: f["topics"] = topics
        try: return rpc(u, "eth_getLogs", [f], tries=3)
        except Exception: return rpc(u2, "eth_getLogs", [f], tries=3)
    def first_created(start):
        lo = start
        while lo < start + 60000:
            r = logs(lo, lo + 999, [T_CREATED])
            if r:
                d = h2b(r[0]["data"]); return int(r[0]["blockNumber"], 16), int.from_bytes(d[24 * 32:25 * 32], "big")
            lo += 1000
        return None, None
    hist = []
    for start in (48955713, 49800000, 50700000, 50800000, 51300000, 51800000, 52200000, 52500000):
        n, cp = first_created(start)
        ts = int(rpc(u, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)
        hist.append((n, datetime.datetime.fromtimestamp(ts, datetime.UTC).isoformat(), cp))
    json.dump(hist, open("out/f1_elysium_confirm_period_history.json", "w"))
    a, b = 50823682, 51303188
    while b - a > 8000:
        m = (a + b) // 2; n, cp = first_created(m)
        if n is None or n >= b: b = m; continue
        if cp == 483840: a = n
        else: b = n
    names = {"0x" + keccak(s.encode()).hex(): s for s in ("ConfirmPeriodBlocksSet(uint64)", "OwnerFunctionCalled(uint256)", "AssertionConfirmed(bytes32,bytes32,bytes32)")}
    names[T_CREATED] = "AssertionCreated"
    c = collections.Counter(); res = []
    for lo in range(a, b + 1, 1000):
        for l in logs(lo, min(lo + 999, b)):
            nm = names.get(l["topics"][0], l["topics"][0]); c[nm] += 1
            if nm not in ("AssertionCreated", "AssertionConfirmed(bytes32,bytes32,bytes32)"):
                blk = int(l["blockNumber"], 16); hd = rpc(u, "eth_getBlockByNumber", [hex(blk), False]); tx = rpc(u, "eth_getTransactionByHash", [l["transactionHash"]])
                res.append({"block": blk, "time": datetime.datetime.fromtimestamp(int(hd["timestamp"], 16), datetime.UTC).isoformat(), "event": nm, "data": l["data"][:130],
                            "tx": l["transactionHash"], "from": tx["from"], "to": tx["to"], "selector": tx["input"][:10]})
    json.dump({"bracket": [a, b], "eventCounts": dict(c), "adminEvents": res}, open("out/f1_elysium_confirm_period_change.json", "w"), indent=1); print(hist, res)
    S = "0xc030cee9e03a6dfbda0a817c8bdb4ba44d6d61d0"; out = {}
    for x in HYP[:2]:
        ow = h2b(rpc(x, "eth_call", [{"to": S, "data": sel("getOwners()")}, "latest"])); n = int.from_bytes(ow[32:64], "big")
        out[x] = {"safe": S, "threshold": int(rpc(x, "eth_call", [{"to": S, "data": sel("getThreshold()")}, "latest"]), 16), "owners": ["0x" + ow[64 + 32 * i + 12:96 + 32 * i].hex() for i in range(n)]}
    json.dump(out, open("out/f1_elysium_owner_safe.json", "w"), indent=1)

def raw_call(u, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": params})
    p = subprocess.run(["curl", "-s", "-m", "40", "-X", "POST", "-H", "content-type: application/json", "--data-binary", "@-", u], input=body.encode(), capture_output=True)
    try: d = json.loads(p.stdout)
    except Exception: return "bad answer"
    return {"revertData": d["error"].get("data"), "message": d["error"].get("message")} if "error" in d else {"result": d.get("result")}

def cm():
    w = lambda v: v.to_bytes(32, "big").hex()
    data = sel("createLayerZeroEdge((uint8,bytes32,uint256,bytes32,bytes,bytes))") + w(0x20) + w(0) + w(1) + w(1 << 26) + w(2) + w(0xc0) + w(0xe0) + w(0) + w(0)
    stranger = "0x00000000000000000000000000000000000a11ce"
    T = {"99901": ("0xe9e62b91917b4a1930c2f638cb67c19387ac57c8", HYP[:2], "0x8e87f7c65750c25c6708de33823124cf457676b2"),
         "4663": ("0x6f38fc91105fc9a43931dca33450ab3315e3d4fa", ETH, "0xa0a1d8cd6f867a583a39232a477ff231afd8ec4c"),
         "42161": ("0xa5565d266c3c3ee90b16be8a5b13d587ef559fb0", ETH, None)}
    out = {}
    for cid, (c, urls, val) in T.items():
        out[cid] = {"challengeManager": c}
        for u in urls:
            out[cid][u] = {"fromStranger": raw_call(u, [{"from": stranger, "to": c, "data": data}, "latest"]),
                           "fromValidator": raw_call(u, [{"from": val, "to": c, "data": data}, "latest"]) if val else None}
    json.dump({"calldata": data, "notValidatorSelector": sel("NotValidator(address)"), "emptyEdgeSpecificProofSelector": sel("EmptyEdgeSpecificProof()"), "stranger": stranger, "results": out},
              open("out/f1_challenge_manager_calls.json", "w"), indent=1); print(json.dumps(out, indent=1))

def histcall():
    d = sel("confirmPeriodBlocks()"); out = {}
    for u in (HYP[1], HYP[0], HYP[2]):
        for n in (48957737, 50823682, 51303188):
            out[f"{u} {n}"] = raw_call(u, [{"to": ROLL["99901"], "data": d}, hex(n)])
    json.dump({"note": "logs show 483840 until block 50992113 and 86400 from block 50992114", "answers": out}, open("out/hyperevm_historical_call.json", "w"), indent=1); print(out)

def compare():
    Wd = "../arbitrum-family.work/raw/"; out = {}
    PAR = {"42161": ETH, "4663": ETH, "99901": [HYP[0], HYP[2]]}
    L2 = {"42161": "https://arbitrum-one-rpc.publicnode.com", "4663": "https://rpc.mainnet.chain.robinhood.com", "99901": "https://rpc.elysium.kinetiq.xyz"}
    for cid in ROLL:
        th = json.load(open(Wd + f"assertion-{cid}.json"))["latestConfirmed"]
        head = int(rpc(PAR[cid][0], "eth_blockNumber", []), 16); log = None; step = 5000 if cid != "99901" else 1000; hi = head; res = {"theirHash": th}
        while log is None and hi > head - (12000 if cid != "99901" else 40000):
            for u in PAR[cid]:
                try: r = rpc(u, "eth_getLogs", [{"address": ROLL[cid], "fromBlock": hex(hi - step + 1), "toBlock": hex(hi), "topics": [T_CONFIRMED, th]}], tries=2); break
                except Exception: r = []
            if r: log = r[0]; res["provider"] = u
            hi -= step
        if log:
            res.update({"confirmedInParentBlock": int(log["blockNumber"], 16), "l2BlockHash": "0x" + log["data"][2:66], "sendRoot": "0x" + log["data"][66:130]})
            h = rpc(L2[cid], "eth_getBlockByHash", [res["l2BlockHash"], False])
            res["l2Number"] = int(h["number"], 16); res["rlpHashOk"] = "0x" + keccak(header_rlp(h)).hex() == res["l2BlockHash"]; res["sendRootInExtra"] = h["extraData"] == res["sendRoot"]
        out[cid] = res
    json.dump(out, open("out/compare_researcher_assertions.json", "w"), indent=1); print(out)

def startlines(path):
    from wasmp import Mod
    from gobin import image, pclntab
    m = Mod(open(path, "rb").read()); mem = image(m); i = pclntab(mem)["offset"]
    nfunc, nfiles, textStart, fnOff, cuOff, ftOff, pctOff, plnOff = struct.unpack_from("<8Q", mem, i + 8); ft = i + plnOff
    want = {"opAdd": 33, "opSdiv": 57, "opExp": 75, "opSignExtend": 81, "opByte": 171, "opAddmod": 177, "opMulmod": 183, "opSAR": 220}; got = {}
    for k in range(nfunc):
        eo, fo = struct.unpack_from("<II", mem, ft + 8 * k); f = ft + fo
        n0 = i + fnOff + struct.unpack_from("<i", mem, f + 4)[0]; name = bytes(mem[n0:mem.index(b"\0", n0)]).decode()
        if name.startswith("github.com/ethereum/go-ethereum/core/vm.op") and name.split(".")[-1] in want: got[name.split(".")[-1]] = struct.unpack_from("<i", mem, f + 36)[0]
    json.dump({"startLinesInReplayWasm": got, "startLinesInForkSourceAtF1c5f02": want, "equal": got == want}, open("out/f0_startlines.json", "w")); print(got, got == want)

if __name__ == "__main__":
    {"validators": validators, "confirm": confirm, "period": period, "cm": cm, "histcall": histcall, "compare": compare}.get(sys.argv[1], lambda: startlines(sys.argv[2]))()
