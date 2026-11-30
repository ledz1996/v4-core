"""R2 leg 3: the AssertionCreated log of latestConfirmed, hash recomputed from its parts, and the
L2 header it commits to, hashed here from RLP."""
import json, sys
from vk import keccak, rpc, h2b, header_rlp
calls = json.load(open("out/r2a_rollup_calls.json"))
PAR = {"42161": ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://public-eth.nownodes.io"],
       "4663": ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://public-eth.nownodes.io"],
       "99901": ["https://rpc.hypurrscan.io", "https://rpc.hyperliquid.xyz/evm", "https://hyperliquid.drpc.org"]}
L2 = {"42161": ["https://arbitrum-one-rpc.publicnode.com", "https://arb1.arbitrum.io/rpc", "https://arbitrum.drpc.org"],
      "4663": ["https://rpc.mainnet.chain.robinhood.com"], "99901": ["https://rpc.elysium.kinetiq.xyz"]}
out = {}
for cid in sys.argv[1:] or ["42161", "4663", "99901"]:
    addr = calls[cid]["rollup"]
    purl = PAR[cid]
    lc = None
    pb = json.load(open("out/r2b_parent_proofs.json"))["chains"].get(cid)
    if pb: lc = "0x%064x" % int(pb["want"]["latestConfirmed"], 16)
    for u in (purl if lc is None else []):
        try:
            lc = rpc(u, "eth_call", [{"to": addr, "data": "0x" + keccak(b"latestConfirmed()")[:4].hex()}, "latest"]); break
        except Exception as e: print("call fail", u, str(e)[:80])
    head = int(rpc(purl[0], "eth_blockNumber", []), 16)
    cp = int(calls[cid]["byProvider"][list(calls[cid]["byProvider"])[0]]["confirmPeriodBlocks()"], 16)
    log = None; used = None
    # search backwards from head - cp + small margin, in windows, on each provider in turn
    step = 5000 if cid != "99901" else 1000
    hi = head
    lo_limit = head - cp - 40000
    for u in purl:
        hi = head
        try:
            while hi > lo_limit and log is None:
                lo = hi - step + 1
                r = rpc(u, "eth_getLogs", [{"address": addr, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": [None, lc]}], tries=2)
                for l in r:
                    if len(l["topics"]) == 3: log = l
                hi = lo - 1
        except Exception as e:
            print("getLogs fail", u, str(e)[:160]); continue
        if log: used = u; break
    if not log:
        print(cid, "no AssertionCreated log found for", lc); continue
    d = h2b(log["data"]); w = [d[i:i + 32] for i in range(0, len(d), 32)]
    assert len(w) == 25, len(w)
    parent = h2b(log["topics"][2])
    after = b"".join(w[13:19])
    afterStateHash = keccak(after)
    inboxAcc = w[19]
    recomputed = keccak(parent + afterStateHash + inboxAcc)
    blockHash, sendRoot = w[13], w[14]
    batch, posInBatch = int.from_bytes(w[15], "big"), int.from_bytes(w[16], "big")
    rec = {"latestConfirmed": lc, "logProvider": used, "logBlock": int(log["blockNumber"], 16), "logTx": log["transactionHash"],
           "topic0": log["topics"][0], "parentAssertionHash": log["topics"][2], "recomputed": "0x" + recomputed.hex(),
           "hashMatches": "0x" + recomputed.hex() == lc, "l2BlockHash": "0x" + blockHash.hex(), "sendRoot": "0x" + sendRoot.hex(),
           "inboxBatch": batch, "posInBatch": posInBatch, "machineStatus": int.from_bytes(w[17], "big"),
           "wasmModuleRootInLog": "0x" + w[21].hex(), "configWasmModuleRootOfParent": "0x" + w[2].hex(),
           "requiredStake": int.from_bytes(w[22], "big"), "challengeManager": "0x" + w[23][12:].hex(), "confirmPeriodBlocks": int.from_bytes(w[24], "big"),
           "afterInboxBatchAcc": "0x" + inboxAcc.hex(), "l2": {}}
    # second provider must serve the same log
    for u in purl:
        if u == used: continue
        try:
            r = rpc(u, "eth_getLogs", [{"address": addr, "fromBlock": log["blockNumber"], "toBlock": log["blockNumber"], "topics": [None, lc]}], tries=2)
            rec.setdefault("logSecond", {})[u] = (len(r) == 1 and r[0]["data"] == log["data"] and r[0]["blockHash"] == log["blockHash"])
        except Exception as e:
            rec.setdefault("logSecond", {})[u] = "ERR " + str(e)[:80]
    for u in L2[cid]:
        try:
            h = rpc(u, "eth_getBlockByHash", ["0x" + blockHash.hex(), False])
            cv = rpc(u, "web3_clientVersion", [])
        except Exception as e:
            rec["l2"][u] = "ERR " + str(e)[:100]; continue
        if h is None: rec["l2"][u] = "not served"; continue
        my = "0x" + keccak(header_rlp(h)).hex()
        rec["l2"][u] = {"build": cv, "number": int(h["number"], 16), "rlpHashEqualsCommitted": my == "0x" + blockHash.hex(),
                        "extraDataEqualsSendRoot": h["extraData"] == "0x" + sendRoot.hex(), "stateRoot": h["stateRoot"],
                        "receiptsRoot": h["receiptsRoot"], "mixHash": h["mixHash"], "timestamp": int(h["timestamp"], 16),
                        "sendRootField": h.get("sendRoot"), "keys": sorted(h.keys())}
    out[cid] = rec
    print(cid, json.dumps(rec, indent=1))
    json.dump(rec, open(f"out/r2c_assertion_{cid}.json", "w"), indent=1)
