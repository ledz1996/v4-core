"""H2 step 1: from the rollup's latestConfirmed (raw/rollup-<chain>.json, pinned parent block) to an L2 block header.
 - getAssertionCreationBlockForLogLookup(latestConfirmed), then the AssertionCreated log with topic1 = that hash
 - recompute afterStateHash = keccak(abi.encode(afterState)) and assertionHash = keccak(parent, afterStateHash, inboxAcc)
 - the AssertionConfirmed log of the same hash (blockHash, sendRoot)
 - the L2 block with that hash: keccak of its RLP header must equal the hash, extraData must equal the send root
Writes raw/assertion-<chain>.json."""
import sys; from lib import *
from rollup_state import R
L2 = {"42161": ["https://arb1.arbitrum.io/rpc", "https://arbitrum-one-rpc.publicnode.com"],
      "4663": ["https://rpc.mainnet.chain.robinhood.com"], "99901": ["https://rpc.elysium.kinetiq.xyz"]}
T_CONF = "0x" + keccak(b"AssertionConfirmed(bytes32,bytes32,bytes32)").hex()
T_CREATED = "0x" + keccak(b"AssertionCreated(bytes32,bytes32,((bytes32,bytes32,(bytes32,uint256,address,uint64,uint64)),((bytes32[2],uint64[2]),uint8,bytes32),((bytes32[2],uint64[2]),uint8,bytes32)),bytes32,uint256,bytes32,uint256,address,uint64)").hex()

def getlogs(url, addr, topics, lo, hi, step=40000):
    out = []
    a = lo
    while a <= hi:
        b = min(hi, a + step - 1)
        try:
            out += rpc(url, "eth_getLogs", [{"address": addr, "topics": topics, "fromBlock": hex(a), "toBlock": hex(b)}], tries=2)
            a = b + 1
        except Exception as e:
            if step <= 50: raise
            step //= 4
    return out

def run(cid):
    c = R[cid]; st = json.load(open(os.path.join(RAW, f"rollup-{cid}.json"))); P = int(st["header"]["number"], 16)
    lc = st["views"]["latestConfirmed()"]; out = {"chainId": cid, "parentBlock": P, "parentHash": st["header"]["hash"], "latestConfirmed": lc}
    PP = [c["parent"], c["second"]] + c.get("more", [])
    r_, u_ = rpc_any(PP, "eth_call", [{"to": c["rollup"], "data": sel("getAssertionCreationBlockForLogLookup(bytes32)") + lc[2:]}, hex(P)]); cb = int(r_, 16)
    out["answeredBy"] = {"creationBlock": u_}
    out["creationBlock"] = cb
    logs, u_ = rpc_any(PP, "eth_getLogs", [{"address": c["rollup"], "topics": [None, lc], "fromBlock": hex(cb), "toBlock": hex(cb)}]); out["answeredBy"]["createdLog"] = u_
    cr = [l for l in logs if l["topics"][0] == T_CREATED]
    out["createdLog"] = cr[0] if cr else None; out["createdTopicMatches"] = bool(cr)
    assert cr, ("no AssertionCreated log", [l["topics"][0] for l in logs], T_CREATED)
    lg = cr[0]; d = hx(lg["data"]); w = [d[i:i + 32] for i in range(0, len(d), 32)]
    assert len(w) == 25, len(w)
    parent = hx(lg["topics"][2]); before = w[7:13]; after = w[13:19]; inboxAcc = w[19]
    after_hash = keccak(b"".join(after)); ah = keccak(parent + after_hash + inboxAcc)
    before_hash = keccak(b"".join(before)); pah = keccak(w[0] + before_hash + w[1])
    out["decoded"] = {"parentAssertionHash": "0x" + parent.hex(), "prevPrevAssertionHash": "0x" + w[0].hex(),
        "after": {"blockHash": "0x" + after[0].hex(), "sendRoot": "0x" + after[1].hex(), "inboxPosition": int.from_bytes(after[2], "big"),
                  "positionInMessage": int.from_bytes(after[3], "big"), "machineStatus": int.from_bytes(after[4], "big"), "endHistoryRoot": "0x" + after[5].hex()},
        "before": {"blockHash": "0x" + before[0].hex(), "sendRoot": "0x" + before[1].hex(), "inboxPosition": int.from_bytes(before[2], "big"),
                   "positionInMessage": int.from_bytes(before[3], "big")},
        "afterInboxBatchAcc": "0x" + inboxAcc.hex(), "inboxMaxCount": int.from_bytes(w[20], "big"), "wasmModuleRoot": "0x" + w[21].hex(),
        "requiredStake": int.from_bytes(w[22], "big"), "challengeManager": "0x" + w[23][12:].hex(), "confirmPeriodBlocks": int.from_bytes(w[24], "big"),
        "configWasmModuleRootOfParent": "0x" + w[2].hex()}
    out["recomputedAssertionHash"] = "0x" + ah.hex(); out["assertionHashMatches"] = ("0x" + ah.hex()) == lc.lower()
    out["recomputedParentHash"] = "0x" + pah.hex(); out["parentHashMatches"] = pah == parent
    # planted fault: one bit of the block hash changed must change the assertion hash
    bad = bytearray(b"".join(after)); bad[31] ^= 1
    out["plantedBlockHashBitCaught"] = keccak(parent + keccak(bytes(bad)) + inboxAcc) != ah
    # the creating transaction and its sender
    tx, _ = rpc_any(PP, "eth_getTransactionByHash", [lg["transactionHash"]]); out["createdBy"] = {"from": tx["from"], "to": tx["to"], "tx": tx["hash"], "block": int(tx["blockNumber"], 16)}
    # confirmation log
    try:
        lo = cb + out["decoded"]["confirmPeriodBlocks"] - 5; cl = None
        for u_ in PP:
            try: cl = getlogs(u_, c["rollup"], [T_CONF, lc], lo, P, step=2000); out["answeredBy"]["confirmedLog"] = u_; break
            except Exception as e: out.setdefault("confirmedLogTries", []).append(u_ + ": " + str(e)[:120]); time.sleep(2)
        if cl is None: raise RuntimeError("no provider served the confirmation log search")
        out["confirmedLog"] = cl[0] if cl else None
        if cl:
            dd = hx(cl[0]["data"]); out["confirmed"] = {"blockHash": "0x" + dd[:32].hex(), "sendRoot": "0x" + dd[32:64].hex(), "parentBlock": int(cl[0]["blockNumber"], 16), "tx": cl[0]["transactionHash"]}
            out["confirmedMatchesCreated"] = out["confirmed"]["blockHash"] == out["decoded"]["after"]["blockHash"] and out["confirmed"]["sendRoot"] == out["decoded"]["after"]["sendRoot"]
            ctx, _ = rpc_any(PP, "eth_getTransactionByHash", [cl[0]["transactionHash"]]); out["confirmedBy"] = {"from": ctx["from"], "to": ctx["to"]}
    except Exception as e: out["confirmedLogError"] = str(e)[:300]
    # L2 header
    bh = out["decoded"]["after"]["blockHash"]; out["l2"] = []
    for u in L2[cid]:
        try:
            h = rpc(u, "eth_getBlockByHash", [bh, False])
            row = {"rpc": u, "client": rpc(u, "web3_clientVersion", []), "found": bool(h)}
            if h:
                row.update(number=int(h["number"], 16), hashRecomputed=header_hash(h), hashOK=header_hash(h) == bh, extraData=h["extraData"],
                           sendRootOK=h["extraData"] == out["decoded"]["after"]["sendRoot"], mixHash=h["mixHash"], stateRoot=h["stateRoot"],
                           receiptsRoot=h["receiptsRoot"], timestamp=int(h["timestamp"], 16), header=h)
            out["l2"].append(row)
        except Exception as e: out["l2"].append({"rpc": u, "error": str(e)[:200]})
    save(f"assertion-{cid}.json", out)
    brief = {k: v for k, v in out.items() if k not in ("createdLog", "confirmedLog", "l2")}
    print(json.dumps(brief, indent=1))
    for r in out["l2"]: print({k: v for k, v in r.items() if k != "header"})

if __name__ == "__main__":
    for cid in sys.argv[1:]: run(cid)
