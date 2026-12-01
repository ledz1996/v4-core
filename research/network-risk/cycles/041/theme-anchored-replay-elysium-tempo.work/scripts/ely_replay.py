"""Elysium: rerun every user transaction of block N in a local anvil 1.5.1 (revm) forked at block N-1 from the public
endpoint, then fetch eth_getProof at N-1 for every account and slot revm loaded and at N for the PoolManager and every
slot revm wrote. Output is a capture file in the cycle 40 format (calls = revm's call tree) plus the extra material
that ely_check.py needs. Nothing is sent to the network; anvil is a local chain.
  ely_replay.py <block> [port]
"""
import json, os, subprocess, sys, time, signal
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from rpc import rpc, rpc1
U = "https://rpc.elysium.kinetiq.xyz"; PM = "0xe2e105d3f7209a9da11f83ccf3e7398a753823f1"; CID = 99901
ARBSYS_STUB = "0x600035" + "60e01c" + "63a3b1b31d" + "14" + "601357" + "600080fd" + "5b" + "43" + "600052" + "6020" + "6000f3"
ARB_TYPES = {0x64, 0x65, 0x66, 0x68, 0x69, 0x6a}
def run(n, port=8601):
    t0 = time.time()
    v0 = rpc(U, "web3_clientVersion", [])[0]
    blk = rpc(U, "eth_getBlockByNumber", [hex(n), True])[0]
    hpre = rpc(U, "eth_getBlockByNumber", [hex(n - 1), False])[0]
    rcs = rpc(U, "eth_getBlockReceipts", [hex(n)], 60)[0]
    L = "http://127.0.0.1:%d" % port
    log = open(os.path.join(HERE, "..", "out", f"anvil_{n}.log"), "w")
    FEES = os.environ.get("FEES") == "1"   # cycle 41 variant: the block's own base fee, the original fee fields, coinbase and prevrandao 1
    fee_args = ["--base-fee", str(int(blk["baseFeePerGas"], 16))] if FEES else ["--base-fee", "0", "--gas-price", "0"]
    p = subprocess.Popen(["anvil", "--fork-url", U, "--fork-block-number", str(n - 1), "--chain-id", str(CID), "--port", str(port),
                          "--no-storage-caching", *fee_args, "--no-mining", "--order", "fifo",
                          "--disable-block-gas-limit", "--hardfork", "prague", "--auto-impersonate", "--silent"] + (["--steps-tracing"] if os.environ.get("ENVOPS") == "1" else []), stdout=log, stderr=log)
    try:
        for i in range(100):
            try: rpc1(L, "eth_chainId", [], 2); break
            except Exception: time.sleep(0.3)
        sent = []; skipped = []
        if os.environ.get("FEES") == "1":
            # ArbSys (0x64) is a Nitro precompile that revm lacks. A stub answers arbBlockNumber() (0xa3b1b31d) with NUMBER,
            # which in revm is the L2 block number, the value ArbSys returns; every other selector reverts. Recorded.
            rpc1(L, "anvil_setCode", ["0x0000000000000000000000000000000000000064", ARBSYS_STUB])
        for i, tx in enumerate(blk["transactions"]):
            ty = int(tx["type"], 16)
            if ty in ARB_TYPES: skipped.append({"index": i, "type": tx["type"], "why": "ArbOS internal transaction, not runnable outside Nitro"}); continue
            q = {"from": tx["from"], "to": tx["to"], "data": tx["input"], "value": tx["value"], "gas": tx["gas"], "nonce": tx["nonce"], "gasPrice": "0x0"}
            if FEES:
                del q["gasPrice"]
                for k in ("gasPrice", "maxFeePerGas", "maxPriorityFeePerGas"):
                    if tx.get(k) and not (k == "gasPrice" and tx.get("maxFeePerGas")): q[k] = tx[k]
            if tx.get("accessList"): q["accessList"] = tx["accessList"]
            if tx.get("authorizationList"): q["authorizationList"] = tx["authorizationList"]   # EIP-7702 (type 4)
            h = rpc1(L, "eth_sendTransaction", [q], 300); sent.append((i, h))
        env = {}
        if FEES:
            for m_, prm in (("anvil_setCoinbase", [blk["miner"]]), ("anvil_setNextBlockPrevRandao", ["0x" + "0" * 63 + "1"])):
                try: rpc1(L, m_, prm); env[m_] = "ok"
                except Exception as e: env[m_] = str(e)[:120]
        rpc1(L, "evm_setNextBlockTimestamp", [int(blk["timestamp"], 16)])
        rpc1(L, "evm_mine", [], 900)
        lb = rpc1(L, "eth_getBlockByNumber", ["latest", False])
        out = {"chainId": CID, "pm": PM, "start": n - 1, "end": n, "capturedAt": t0, "anvilBlock": int(lb["number"], 16),
               "anvilTxCount": len(lb["transactions"]), "skipped": skipped, "local": [], "feesMode": FEES, "env": env}
        for i, h in sent:
            r = rpc1(L, "eth_getTransactionReceipt", [h])
            ct = rpc1(L, "debug_traceTransaction", [h, {"tracer": "callTracer"}], 120)
            pre = rpc1(L, "debug_traceTransaction", [h, {"tracer": "prestateTracer"}], 120)
            dif = rpc1(L, "debug_traceTransaction", [h, {"tracer": "prestateTracer", "tracerConfig": {"diffMode": True}}], 120)
            rec = {"index": i, "hash": h, "receipt": r, "calls": ct, "prestate": pre, "diff": dif}
            if os.environ.get("ENVOPS") == "1":   # which block-environment opcodes the transaction executed in revm
                sl = rpc1(L, "debug_traceTransaction", [h, {"disableStorage": True, "disableMemory": True, "disableStack": True}], 600)
                ENV = {"NUMBER", "TIMESTAMP", "COINBASE", "PREVRANDAO", "DIFFICULTY", "BLOCKHASH", "GASPRICE", "BASEFEE", "GAS", "GASLIMIT", "ORIGIN", "BALANCE", "SELFBALANCE", "CHAINID", "BLOBBASEFEE"}
                cnt = {}
                for st in sl.get("structLogs", []):
                    if st["op"] in ENV: cnt[st["op"]] = cnt.get(st["op"], 0) + 1
                rec["envOps"] = cnt
            out["local"].append(rec)
    finally:
        p.send_signal(signal.SIGINT)
        try: p.wait(10)
        except Exception: p.kill()
    # every (account, slot) revm loaded: the value before the first transaction that touched it is the N-1 value
    first = {}; accts = {}
    for x in out["local"]:
        for a, v in x["prestate"].items():
            a = a.lower(); accts.setdefault(a, {k: v.get(k) for k in ("balance", "nonce", "code")})
            for k, val in (v.get("storage") or {}).items(): first.setdefault((a, k), val)
    written = {}
    for x in out["local"]:
        for a, v in (x["diff"].get("post") or {}).items():
            for k, val in (v.get("storage") or {}).items(): written[(a.lower(), k)] = val
        for a, v in (x["diff"].get("pre") or {}).items():   # slots set back to zero appear only in pre
            for k in (v.get("storage") or {}):
                if k not in ((x["diff"].get("post") or {}).get(a, {}).get("storage") or {}): written[(a.lower(), k)] = "0x" + "0" * 64
    out["revmPre"] = {"accounts": accts, "slots": {f"{a}:{k}": v for (a, k), v in first.items()}}
    out["revmWrites"] = {f"{a}:{k}": v for (a, k), v in written.items()}
    proofs_pre = {}; proofs_post = {}
    for a in accts:
        ks = sorted({k for (b, k) in first if b == a})
        proofs_pre[a] = rpc(U, "eth_getProof", [a, ks, hex(n - 1)], 60)[0]
    for a in sorted({b for (b, k) in written} | {PM}):
        ks = sorted({k for (b, k) in written if b == a} | ({k for (b, k) in first if b == a} if a == PM else set()))
        proofs_post[a] = rpc(U, "eth_getProof", [a, ks, hex(n)], 60)[0]
    out["proofsPre"] = proofs_pre; out["proofsPost"] = proofs_post
    pmk = sorted({k for (b, k) in first if b == PM} | {k for (b, k) in written if b == PM})
    out["keys"] = pmk
    out["pre"] = {"block": n - 1, "rpc": U, "proof": rpc(U, "eth_getProof", [PM, pmk, hex(n - 1)], 60)[0], "header": hpre, "headerRpc": U}
    out["post"] = {"block": n, "rpc": U, "proof": rpc(U, "eth_getProof", [PM, pmk, hex(n)], 60)[0], "header": {k: v for k, v in blk.items() if k != "transactions"}, "headerRpc": U}
    calls = {str(x["index"]): x["calls"] for x in out["local"] if PM in json.dumps(x["calls"]).lower()}
    out["blocks"] = [{"number": n, "block": blk, "blockRpc": U, "receipts": rcs, "receiptsRpc": U, "calls": calls, "traceRpc": "local anvil 1.5.1 (revm), forked at N-1",
                      "prestateRpc": None, "prestateTxHashes": []}]
    out["code"] = rpc(U, "eth_getCode", [PM, hex(n)])[0]
    out["clients"] = {U: [v0, rpc(U, "web3_clientVersion", [])[0]], "local": subprocess.run(["anvil", "--version"], capture_output=True, text=True).stdout.split("\n")[0]}
    out["seconds"] = round(time.time() - t0, 1)
    path = os.path.join(HERE, "..", "raw", str(CID) + ("-fees" if FEES else "") + ("-envops" if os.environ.get("ENVOPS") == "1" else ""), f"{n}.json"); os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w"))
    return path, out
if __name__ == "__main__":
    path, out = run(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 8601)
    print(path, out["seconds"], "txs", len(out["local"]), "pmCalls", len(out["blocks"][0]["calls"]), "pmKeys", len(out["keys"]), "accounts", len(out["revmPre"]["accounts"]))
