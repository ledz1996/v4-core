"""Anchor one L2 block of each chain to its rollup contract on the parent chain.
Steps: finalized parent header (hash recomputed, compared across endpoints); rollup chainId, wasmModuleRoot and
latestConfirmed by eth_call at that block; storage proof of slots 104 and 116 against the parent state root where an
endpoint serves eth_getProof; the AssertionCreated log of latestConfirmed, whose assertion hash is recomputed from the
log data; the L2 header whose hash the assertion's after state names, with its hash recomputed.
Output raw/anchor_<chainId>.json. Run: python3 -I scripts/anchor.py <chainId>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
ROLLUP = {42161: (1, "0x4dceb440657f21083db8add07665f8ddbe1dcfc0"), 4663: (1, "0x23a19d23e89166adedbdcb432518ab01e4272d94"),
          99901: (999, "0x508c173dfe5f737b3493195bf785d71fa76fd217")}
def sel(sig): return "0x" + keccak(sig.encode())[:4].hex()
EV = "AssertionCreated(bytes32,bytes32,((bytes32,bytes32,(bytes32,uint256,address,uint64,uint64)),((bytes32[2],uint64[2]),uint8,bytes32),((bytes32[2],uint64[2]),uint8,bytes32)),bytes32,uint256,bytes32,uint256,address,uint64)"
T0 = "0x" + keccak(EV.encode()).hex()
def main(cid):
    pc, rollup = ROLLUP[cid]; out = {"chainId": cid, "parentChainId": pc, "rollup": rollup, "notes": []}
    heads = []
    for u in EP[pc]:
        r = rpc_try(u, "eth_getBlockByNumber", ["finalized", False])
        if "ok" in r and r["ok"]: heads.append((u, r["ok"]))
        else: out["notes"].append(f"{u}: no finalized header: {str(r)[:160]}")
    n = min(int(h["number"], 16) for _, h in heads); tag = hex(n)
    hs = {}
    for u, _ in heads:
        h = rpc(u, "eth_getBlockByNumber", [tag, False]); assert header_hash(h) == h["hash"]; hs[u] = h
    assert len({h["hash"] for h in hs.values()}) == 1, "parent endpoints disagree"
    ph = next(iter(hs.values())); u0 = heads[0][0]
    out["parent"] = {"number": n, "hash": ph["hash"], "stateRoot": ph["stateRoot"], "endpointsAgreeing": list(hs), "hashRecomputed": True}
    def call(to, data, u=u0): return rpc(u, "eth_call", [{"to": to, "data": data}, tag])
    out["rollupChainId"] = int(call(rollup, sel("chainId()")), 16)
    out["wasmModuleRoot"] = call(rollup, sel("wasmModuleRoot()"))
    lc = call(rollup, sel("latestConfirmed()")); out["latestConfirmed"] = lc
    for name in ("bridge()", "inbox()", "sequencerInbox()", "validatorWhitelistDisabled()", "baseStake()", "confirmPeriodBlocks()"):
        r = rpc_try(u0, "eth_call", [{"to": rollup, "data": sel(name)}, tag]); out[name] = r.get("ok", r.get("err", "")[:120])
    if isinstance(out.get("bridge()"), str) and len(out["bridge()"]) == 66:
        br = "0x" + out["bridge()"][26:]
        r = rpc_try(u0, "eth_call", [{"to": br, "data": sel("nativeToken()")}, tag]); out["bridge.nativeToken()"] = r.get("ok", "reverted or absent: " + r.get("err", "")[:160])
        r = rpc_try(u0, "eth_call", [{"to": br, "data": sel("nativeTokenDecimals()")}, tag]); out["bridge.nativeTokenDecimals()"] = r.get("ok", "reverted or absent: " + r.get("err", "")[:160])
        out["bridge"] = br
    # storage proof of slots 104 and 116
    out["slotProof"] = None
    for u in EP[pc]:
        r = rpc_try(u, "eth_getProof", [rollup, [hex(104), hex(116)], tag])
        if "ok" not in r: out["notes"].append(f"{u}: eth_getProof refused: {r['err'][:160]}"); continue
        acc = verify_account(ph["stateRoot"], rollup, r["ok"])
        v104 = verify_storage(acc["storageRoot"], hex(104), r["ok"]["storageProof"][0])
        v116 = verify_storage(acc["storageRoot"], hex(116), r["ok"]["storageProof"][1])
        out["slotProof"] = {"endpoint": u, "codeHash": acc["codeHash"], "slot104": "0x%064x" % v104, "slot116": "0x%064x" % v116,
                            "slot104EqualsWasmModuleRoot": "0x%064x" % v104 == out["wasmModuleRoot"], "slot116EqualsLatestConfirmed": "0x%064x" % v116 == lc}
        break
    node = call(rollup, sel("getAssertion(bytes32)") + lc[2:])
    w = [node[2 + 64 * i: 66 + 64 * i] for i in range(len(node[2:]) // 64)]
    created = int(w[2], 16); out["assertionNode"] = {"firstChildBlock": int(w[0], 16), "secondChildBlock": int(w[1], 16), "createdAtBlock": created, "status": int(w[4], 16)}
    logs = None
    for u in EP[pc]:
        for lo, hi in ((created, created), (created - 5, created + 5)):
            r = rpc_try(u, "eth_getLogs", [{"address": rollup, "topics": [T0, lc], "fromBlock": hex(lo), "toBlock": hex(hi)}])
            if "ok" in r and r["ok"]: logs = r["ok"]; out["logEndpoint"] = u; break
            out["notes"].append(f"{u}: getLogs {lo}-{hi}: {str(r)[:160]}")
        if logs: break
    assert logs, "AssertionCreated log not found"
    lg = logs[0]; d = lg["data"][2:]; dw = [d[64 * i: 64 * i + 64] for i in range(len(d) // 64)]
    after = bytes.fromhex("".join(dw[13:19])); parent = hb(lg["topics"][2]); inbox_acc = bytes.fromhex(dw[19])
    recomputed = "0x" + keccak(parent + keccak(after) + inbox_acc).hex()
    out["assertion"] = {"logBlock": int(lg["blockNumber"], 16), "logTx": lg["transactionHash"], "l2BlockHash": "0x" + dw[13], "sendRoot": "0x" + dw[14],
                        "batch": int(dw[15], 16), "posInBatch": int(dw[16], 16), "machineStatus": int(dw[17], 16),
                        "wasmModuleRootInLog": "0x" + dw[21], "hashRecomputedFromLog": recomputed, "equalsLatestConfirmed": recomputed == lc}
    # the L2 header
    l2 = {}
    for u in EP[cid]:
        r = rpc_try(u, "eth_getBlockByHash", ["0x" + dw[13], False])
        if "ok" in r and r["ok"]:
            h = r["ok"]; assert header_hash(h) == "0x" + dw[13]; l2[u] = h
        else: out["notes"].append(f"{u}: L2 block by hash: {str(r)[:160]}")
    assert l2, "no endpoint serves the confirmed L2 block"
    h = next(iter(l2.values()))
    out["l2"] = {"number": int(h["number"], 16), "hash": h["hash"], "stateRoot": h["stateRoot"], "timestamp": int(h["timestamp"], 16),
                 "sendRootInHeader": h["extraData"], "sendRootEqualsAssertion": h["extraData"] == "0x" + dw[14],
                 "baseFeePerGas": int(h["baseFeePerGas"], 16), "mixHash": h["mixHash"], "endpoints": list(l2), "hashRecomputed": True}
    save(f"anchor_{cid}.json", out)
    print(json.dumps(out, indent=1))
main(int(sys.argv[1]))
