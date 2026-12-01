"""Aggregate the Arc transition verdicts, captures, second engine, witness and recheck results into out/arc_summary.json."""
import json, os, sys
from collections import Counter
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); os.chdir(W)
S = {"dirs": {}}; K = Counter(); ops = Counter(); cls = Counter(); provs = Counter()
tot = dict(ok=0, incomplete=0, fail=0, txs=0, blocks=0, wide=0, written=0, upd=0, ins=0, dele=0, same=0, steps=0, read=0, pmFrames=0, revertedFrames=0, failedTx=0, emitter=0)
lo = 10 ** 12; hi = 0; inc = Counter(); ex = []
for d in ("t1", "t2", "t3"):
    n = i = 0
    for l in open("raw/5042/%s/verdicts.jsonl" % d):
        r = json.loads(l)
        if r["ok"]:
            n += 1; tot["ok"] += 1; tot["txs"] += len(r["txs"]); tot["blocks"] += r["range"][1] - r["range"][0]; tot["wide"] += r["wideMulmod"]; tot["written"] += len(r["writtenWords"])
            sr = r["storageRoot"]; tot["upd"] += sr["updates"]; tot["ins"] += sr["inserts"]; tot["dele"] += sr["deletes"]; tot["same"] += sr["rewrittenSame"]; tot["steps"] += r["steps"]; tot["read"] += r["wordsRead"]
            tot["emitter"] += r["nativeBalance"]["emitterLogsNaming"]; lo = min(lo, r["range"][0]); hi = max(hi, r["range"][1])
            for t in r["txs"]:
                K.update(t["kinds"]); tot["pmFrames"] += t["pmFrames"]; tot["revertedFrames"] += t["revertedPmFrames"]; tot["failedTx"] += (t["status"] == 0)
            for o, c in r["ops"].items(): ops[o] += c
            for k, c in r["classes"].items(): cls[k] += c
            provs[r["preHeader"]["proofFrom"].split("/")[2] + " -> " + r["postHeader"]["proofFrom"].split("/")[2]] += 1
            rare = any(k in ("swap exact output", "addition", "fee collection (zero liquidity change)", "setProtocolFee", "ERC-6909 mint") for t in r["txs"] for k in t["kinds"])
            if len(ex) < 2 or rare:
                ex.append({"file": d + "/" + r["file"], "range": r["range"], "preHash": r["preHeader"]["hash"], "postHash": r["postHeader"]["hash"], "postStateRoot": r["postHeader"]["stateRoot"],
                           "kinds": sorted({k for t in r["txs"] for k in t["kinds"]}), "txs": [t["tx"] for t in r["txs"]]})
        elif "incomplete" in r: i += 1; tot["incomplete"] += 1; inc[r["incomplete"][-66:]] += 1
        else: tot["fail"] += 1
    S["dirs"][d] = {"ok": n, "incomplete": i}
S.update(total=tot, kinds=dict(K), ops=dict(ops), classes=dict(cls), proofProviderPairs=dict(provs), blockRange=[lo, hi], examples=ex, incompleteDistinctSlots=len(inc), incompleteTop=inc.most_common(3))
caps = {}
for d in ("live1", "live2", "live3"):
    H = json.load(open("raw/5042/%s/headers.json" % d)); n = sum(1 for _ in open("raw/5042/%s/answers.jsonl" % d)); ks = len(json.load(open("raw/5042/%s/keys.json" % d))["keys"])
    caps[d] = {"answers": n, "rootsMatchedToHeader": len(H["rootToBlock"]), "slotsAsked": ks, "blocks": [min(H["rootToBlock"].values()), max(H["rootToBlock"].values())]}
S["captures"] = caps
S["engine2"] = json.loads(open("out/engine2.log").read())
wl = [json.loads(l) for l in open("out/witness_logs.jsonl")]
S["witness"] = {"transactions": len(wl), "logsEqual": sum(1 for x in wl if x.get("logsEqual")), "treeEqual": sum(1 for x in wl if x.get("treeEqualsStored")), "logs": sum(x.get("logsReceipt", 0) for x in wl), "errors": sum(1 for x in wl if "error" in x)}
S["recheck"] = json.loads(open("out/recheck.log").read())
fs = json.load(open("out/faults_systematic.json"))
S["faults"] = {"transitions": fs["files"], "models": len(fs["models"]), "neverExposed": [m["fault"] for m in fs["models"] if m["exposed"] == 0], "caughtWhereverExposed": sum(1 for m in fs["models"] if m["exposed"] and m["caught"] == m["exposed"]),
               "partly": [[m["fault"], m["exposed"], m["caught"]] for m in fs["models"] if m["exposed"] and m["caught"] < m["exposed"]], "exposedNeverCaught": [m["fault"] for m in fs["models"] if m["exposed"] and m["caught"] == 0]}
for nm in ("anybit", "lsb"):
    p = "out/faults_random_%s_t2_seed41.json" % nm
    if os.path.exists(p): S["faults"]["random_" + nm] = json.load(open(p))["total"]
json.dump(S, open("out/arc_summary.json", "w"), indent=1)
print(json.dumps({k: S[k] for k in ("dirs", "total", "kinds", "captures", "engine2", "witness", "faults")})[:3000])
