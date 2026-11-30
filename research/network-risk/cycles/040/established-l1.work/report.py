"""Aggregate out/verify_<chain>.jsonl into out/report.json: coverage by kind with example transactions, operand classes
that the anchored transactions executed, isolated transitions, endpoints and builds seen in the captures."""
import json, os, glob, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WANT = ["swap exact input", "swap exact output", "swap across an initialised tick", "addition", "removal with fees owed", "native settle", "token settle",
        "native take", "token take", "ERC-6909 mint", "ERC-6909 burn"]
rep = {}
for c in (137, 56, 43114):
    rows = [json.loads(l) for l in open(os.path.join(HERE, "out", f"verify_{c}.jsonl"))]
    ok = [r for r in rows if r.get("ok")]
    kinds = {}; cls = {}; txs = 0; chg = 0; iso = 0; words_pre = 0; written = 0; steps = 0; ins = upd = dele = 0; reverted_frames = 0; failed_txs = 0
    for r in ok:
        ch = [t for t in r["txs"] if t["changed"]]
        if len(ch) == 1: iso += 1
        for t in r["txs"]:
            txs += 1; chg += bool(t["changed"]); reverted_frames += t.get("revertedPmFrames", 0); failed_txs += t["status"] == 0
            for k in t["kinds"]:
                e = kinds.setdefault(k, {"count": 0, "examples": []}); e["count"] += 1
                if len(e["examples"]) < 3: e["examples"].append({"tx": t["tx"], "block": t["block"], "rootBlock": r["postHeader"]["number"], "stateRoot": r["postHeader"]["stateRoot"]})
        for k, v in r.get("classes", {}).items(): cls[k] = cls.get(k, 0) + v
        words_pre += r["wordsProvenPre"]; written += len(r.get("writtenWords", {})); steps += r["steps"]
        ins += r["storageRoot"]["inserts"]; upd += r["storageRoot"]["updates"]; dele += r["storageRoot"]["deletes"]
    clients = {}
    for f in glob.glob(os.path.join(HERE, "raw", str(c), "*.json"))[:400]:
        try:
            cap = json.load(open(f))
            for u, v in cap.get("clients", {}).items():
                if not v.startswith("unavailable"): clients.setdefault(u, set()).add(v)
        except Exception: pass
    rep[str(c)] = {"transitions": len(rows), "closed": len(ok), "notClosed": [{"file": r["file"], "why": r.get("fail") or r.get("incomplete") or r.get("crash")} for r in rows if not r.get("ok")],
                   "pmTransactions": txs, "storageChangingTransactions": chg, "failedTransactionsReplayed": failed_txs, "revertedPmFramesReplayed": reverted_frames,
                   "transitionsWithExactlyOneStorageChangingTx": iso,
                   "receiptsRootRecomputed": sum(1 for r in ok if r.get("receiptsRootOk")), "headerHashRecomputed": sum(1 for r in ok if all(r["headerHashRecomputed"])),
                   "slotProofsVerifiedPerSide": words_pre, "wordsChanged": written, "trieInserts": ins, "trieUpdates": upd, "trieDeletes": dele, "opcodeSteps": steps,
                   "blockRange": [min(r["range"][0] for r in ok), max(r["range"][1] for r in ok)] if ok else None,
                   "kinds": dict(sorted(kinds.items())), "missingKinds": [k for k in WANT if k not in kinds], "operandClasses": dict(sorted(cls.items())),
                   "clients": {u: sorted(v) for u, v in clients.items()}}
json.dump(rep, open(os.path.join(HERE, "out", "report.json"), "w"), indent=1)
for c, r in rep.items():
    print(c, {k: r[k] for k in ("transitions", "closed", "pmTransactions", "storageChangingTransactions", "transitionsWithExactlyOneStorageChangingTx", "slotProofsVerifiedPerSide", "wordsChanged", "trieInserts", "trieUpdates", "trieDeletes", "missingKinds")})
    if "-v" in sys.argv: print("  ", json.dumps(r["operandClasses"]))
