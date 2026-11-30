"""Comparison after the replications: the verifier's proof walker and source model run on the researcher's
saved captures (established-l1.work/raw). Their interpreter is not used. Read only; bytecode caching off.
usage: cross.py [chain]"""
import sys, os, json, glob, collections
sys.dont_write_bytecode = True
import replay, model as m
HERE = replay.HERE; W = os.path.join(HERE, "..", "established-l1.work")

def run_capture(path):
    cap = json.load(open(path)); chain = cap["chainId"]; pm = cap["pm"].lower()
    settled = replay.CFG[chain]["settled"]; norm = (lambda s: s & ~(1 << 248)) if settled else (lambda s: s)
    logs = []; traces = collections.OrderedDict()
    for b in cap["blocks"]:
        blk = b["block"]
        for i in sorted(int(x) for x in b["calls"]):
            tx = blk["transactions"][i]["hash"]; traces[tx] = b["calls"][str(i)]
        for r in b["receipts"]:
            logs += [l for l in r["logs"] if l["address"].lower() == pm]
    hdrs = {int(cap["pre"]["header"]["number"], 16): cap["pre"]["header"], int(cap["post"]["header"]["number"], 16): cap["post"]["header"]}
    kpre = {int(e["key"], 16): e for e in cap["pre"]["proof"]["storageProof"]}; kpost = {int(e["key"], 16): e for e in cap["post"]["proof"]["storageProof"]}
    def rpc(url, method, params, **kw):
        if method == "eth_getLogs": return logs
        if method == "debug_traceTransaction": return traces[params[0]]
        if method == "eth_getStorageAt": return kpre[norm(int(params[1], 16))]["value"]
        if method == "eth_getBlockByNumber": return hdrs.get(int(params[0], 16), {"settledHeight": "0x0"})
        if method == "eth_getProof":
            src, k = (cap["pre"]["proof"], kpre) if int(params[2], 16) == cap["start"] else (cap["post"]["proof"], kpost)
            return dict(accountProof=src["accountProof"], storageProof=[k[int(x, 16)] for x in params[1]])
        raise RuntimeError(method)
    old = replay.rpc; replay.rpc = rpc
    try:
        r = replay.Range(chain, cap["start"], cap["end"], "cross", "/nonexistent"); r.save = lambda n, o: None
        r.raw = None; r.txs_override = list(traces)
        try: rep = r.run()
        except KeyError as e: rep = dict(error="no witness in their capture for a slot the model reads: " + str(e)[:80])
        except Exception as e: rep = dict(error=type(e).__name__ + ": " + str(e)[:200])
    finally: replay.rpc = old
    return rep

if __name__ == "__main__":
    os.makedirs = lambda *a, **k: None  # the Range constructor would create a raw directory; nothing is written here
    chains = [int(sys.argv[1])] if len(sys.argv) > 1 else [137, 56, 43114]
    summary = {}
    for chain in chains:
        s = summary[str(chain)] = dict(captures=0, closedByModel=0, wordMismatch=0, logMismatch=0, nothingModelled=0, otherError=0, wordsCompared=0, wordsChanged=0, ops={}, skippedHooked=0, errors=[])
        for l in open(os.path.join(W, "out", f"verify_{chain}.jsonl")):
            d = json.loads(l)
            if not d.get("ok"): continue
            rep = run_capture(os.path.join(W, d["file"])); s["captures"] += 1
            if rep.get("ok"):
                s["closedByModel"] += 1; s["wordsCompared"] += rep["wordsWritten"]; s["wordsChanged"] += rep["wordsWrittenChanged"]; s["skippedHooked"] += rep["skippedHooked"]
                for k, v in rep["ops"].items(): s["ops"][k] = s["ops"].get(k, 0) + v
            elif rep.get("wordsMismatch"): s["wordMismatch"] += 1; s["errors"].append((d["file"], rep["wordsMismatch"][:2]))
            elif rep.get("swapLogMismatch"): s["logMismatch"] += 1; s["errors"].append((d["file"], str(rep["swapLogMismatch"])[:300]))
            elif "nothing modelled" in (rep.get("error") or ""): s["nothingModelled"] += 1
            else: s["otherError"] += 1; s["errors"].append((d["file"], rep.get("error")))
        print(chain, json.dumps({k: v for k, v in s.items() if k != "errors"}), flush=True)
        for e in s["errors"][:12]: print("   ", e)
    json.dump(summary, open(os.path.join(HERE, "out", "cross_on_researcher_captures.json"), "w"), indent=1)
