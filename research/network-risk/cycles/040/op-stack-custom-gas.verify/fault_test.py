"""Step 3: plant one fault of the verifier's choosing into an in-memory copy of the researcher's saved input and run
the researcher's own checks on it. Nothing is written into the researcher's directory (run with python3 -B).

Fault: a second debit charged to the PoolManager inside the main call. One log Transfer(PoolManager -> debit sink, x)
in the fee token is inserted between two main call logs of a type 0x7b receipt. The researcher's battery planted a
credit paid to the PoolManager and a moved credit log, but no debit taken from it.
Usage: python3 -B fault_test.py <out.json>   (cwd is switched to the researcher's work directory for reading)"""
import sys, os, json, copy, hashlib
OUT = os.path.abspath(sys.argv[1])
WORK = "/home/user/v4-core/research/network-risk/cycles/040/op-stack-custom-gas.work"
os.chdir(WORK); sys.path.insert(0, "scripts")
from lib import *            # researcher's helpers (their keccak, rlp, trie writer, header hash)
import segment as S          # researcher's segmenter
PM = S.PM
res = {"cases": []}
for N, TX in ((83295215, "0xad7afdd8b84077747b0f85d2910e2697e48a9724beafdbe69e7e4c7dcf78c185"),
              (83195653, "0x50e07d1014d805130a41e56d0ff292851a7e19cf1c32cb8a890d1fb1d9758d49")):
    path = f"raw/receipts/block-{N}.json"
    blk = json.load(open(path)); hd, rc0 = blk["header"], blk["receipts"]
    row = next(r for r in json.load(open("out/cip64-pm-txs.json")) if r["tx"] == TX)
    rec = json.load(open(f"raw/recon/reconcile-{TX[:10]}.json"))
    txj = {"feeCurrency": row["feeCurrency"], "from": row["sender"], "gas": hex(rec["gasLimit"])}
    def root_ok(rc): return h(index_trie_root([S.enc_receipt(r) for r in rc])) == hd["receiptsRoot"]
    def seg_res(rc):
        me = next(r for r in rc if r["transactionHash"] == TX); return S.seg(txj, me, hd["miner"])
    def lognet(rc, tok, who):
        net = 0
        for r in rc:
            for l in r["logs"]:
                t = S.tr(l) if l["address"].lower() == tok else None
                if t: net += (t[2] if t[1] == who else 0) - (t[2] if t[0] == who else 0)
        return net
    base = seg_res(rc0)
    assert root_ok(rc0) and hash_ok(hd) if "hash_ok" in globals() else root_ok(rc0)
    assert h(header_hash(hd)) == hd["hash"] and base["ok"], "baseline not clean"
    ftok, sink = base["feeToken"], base["sink"]
    rc = copy.deepcopy(rc0); me = next(r for r in rc if r["transactionHash"] == TX); L = me["logs"]
    pos = 3
    x = 12345
    planted = {"address": ftok, "topics": [S.TR, "0x" + "0" * 24 + PM[2:], "0x" + "0" * 24 + sink[2:]], "data": "0x" + "%064x" % x,
               "blockNumber": L[0]["blockNumber"], "transactionHash": TX, "transactionIndex": L[0]["transactionIndex"],
               "blockHash": L[0]["blockHash"], "logIndex": hex(int(L[pos]["logIndex"], 16)), "removed": False}
    L.insert(pos, planted)
    for i, l in enumerate(L): l["logIndex"] = hex(int(L[0]["logIndex"], 16) + i)
    # bloom of the altered receipt left as served: a node that forged the log would also forge the bloom, so test both
    s = seg_res(rc)
    failed = [k for k, v in s["checks"].items() if not v["pass"]]
    pm_tok = rec["tokens"].get(ftok, {}).get("accounts", {}).get(PM)
    case = {"block": N, "tx": TX, "feeToken": ftok, "sink": sink, "shape": "sink" if sink != S.ZERO else "burn and mint",
            "inputFile": path, "inputSha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
            "plantedLog": {"from": PM, "to": sink, "amount": x, "position": pos},
            "caughtByReceiptsRoot": not root_ok(rc),
            "caughtBySegmenterAlone": not s.get("ok", False), "segmenterChecksFailed": failed,
            "provenBalanceAvailable": bool(pm_tok)}
    if pm_tok:
        case["caughtByProvenBalanceVsLogSum"] = pm_tok["provenDelta"] != lognet(rc, ftok, PM)
        case["provenDelta"] = pm_tok["provenDelta"]; case["logSumWithFault"] = lognet(rc, ftok, PM)
    else:
        case["caughtByProvenBalanceVsLogSum"] = None
        case["note"] = "the researcher proved no PoolManager balance in this fee token for this transaction, because the PoolManager did not move it"
    res["cases"].append(case)
res["faultCaughtByPipeline"] = all(c["caughtByReceiptsRoot"] for c in res["cases"])
res["faultCaughtBySegmenterAlone"] = any(c["caughtBySegmenterAlone"] for c in res["cases"])
json.dump(res, open(OUT, "w"), indent=1); print(json.dumps(res, indent=1))
