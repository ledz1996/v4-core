"""Collect the numbers the research file reports from this unit's outputs. Writes ../out/summary.json."""
import json, os, glob, collections
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
def jl(p): return [json.loads(l) for l in open(os.path.join(W, p)) if l.strip()]
S = {}
for net, rows, key in (("elysium", jl("out/ely_check_final.jsonl"), "block"), ("tempo", jl("out/verify_4217.jsonl"), None)):
    K = collections.Counter(); r = dict(blocks=0, closed=0, txsWithPmFrames=0, stateChangingTxs=0, revertedPmFrames=0, txsWithRevertedPmFrames=0,
                                       coldPmReads=0, wideMulmod=collections.Counter(), pc22639Txs=[], exactOutputTxs=[], failedTxs=0, wordsWritten=0)
    for d in rows:
        r["blocks"] += 1; r["closed"] += bool(d["ok"])
        for t in d.get("txs") or []:
            r["txsWithPmFrames"] += 1; r["stateChangingTxs"] += bool(t["changed"])
            for k in t["kinds"]: K[k] += 1
            r["revertedPmFrames"] += t["revertedPmFrames"]; r["txsWithRevertedPmFrames"] += t["revertedPmFrames"] > 0
            r["coldPmReads"] += t["coldPmReads"] or 0
            for p, c in t["wideMulmodPcs"].items(): r["wideMulmod"][p] += c
            if "22639" in t["wideMulmodPcs"]: r["pc22639Txs"].append(t["tx"])
            if "swap exact output" in t["kinds"]: r["exactOutputTxs"].append(t["tx"])
            r["failedTxs"] += t["status"] == 0
        sv = d.get("sevm", d)
        r["wordsWritten"] += sv.get("wordsWritten") or 0
    r["kinds"] = dict(K.most_common()); r["wideMulmod"] = dict(r["wideMulmod"]); S[net] = r
e = jl("out/ely_check_final.jsonl")
S["elysium"]["provenPreAccounts"] = sum(d["provenPre"]["accounts"] for d in e); S["elysium"]["provenPreSlots"] = sum(d["provenPre"]["slots"] for d in e)
S["elysium"]["revmWritesProven"] = sum(d["provenPost"]["slotsWritten"] for d in e)
S["elysium"]["numberOpcodeWords"] = sum(len(d["provenPost"]["numberOpcodeWords"]) for d in e)
S["elysium"]["nonPmWordDifferences"] = [(d["block"], x) for d in e for x in d["provenPost"]["nonPmWordDifferences"]]
S["elysium"]["nonPmLogDifferences"] = [(d["block"], x) for d in e for x in d["receipts"]["nonPmLogDifferences"]]
S["elysium"]["userOpGasWord"] = [(d["block"], x) for d in e for x in d["receipts"]["userOpGasWordDiffers"]]
S["elysium"]["skippedArbInternalTxs"] = sum(len(json.load(open(os.path.join(W, "raw/99901-fees", f"{d['block']}.json")))["skipped"]) for d in e)
S["elysium"]["pyevm"] = [json.loads(l)["ok"] for l in open(os.path.join(W, "out/ely_pyevm.jsonl"))].count(True)
S["tempo"]["pyevm"] = [json.loads(l)["ok"] for l in open(os.path.join(W, "out/verify_4217_pyevm.jsonl"))].count(True)
S["tempo"]["headerHashBoth"] = sum(all(d["headerHashRecomputed"]) for d in jl("out/verify_4217.jsonl"))
S["tempo"]["receiptsRootOk"] = sum(bool(d.get("receiptsRootOk")) for d in jl("out/verify_4217.jsonl"))
S["elysium"]["receiptsRootOk"] = sum(bool(d["sevm"].get("receiptsRootOk")) for d in e)
tip = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(W, "raw/4217/tip20_*.json")))]
S["tempo"]["tip20"] = {"blocks": len(tip), "words": sum(len(t["tokens"]) for t in tip), "equal": sum(1 for t in tip for v in t["tokens"].values() if v.get("equal"))}
mdl = json.load(open(os.path.join(W, "out/model/4217-c41.json")))
S["tempo"]["model"] = {"runs": len(mdl), "ok": sum(1 for m in mdl if m.get("ok")), "blocks": sorted({m["post"] for m in mdl if m.get("ok")})}
json.dump(S, open(os.path.join(W, "out/summary.json"), "w"), indent=1)
print(json.dumps(S, indent=1)[:5000])
