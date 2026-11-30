"""Second method for H1: replay every closed transition with tools/opdiff/pyevm.py (no code shared with sevm.py) and
compare the written words, the step count and the verdict with the sevm.py run recorded in out/verify_<chain>.jsonl."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify
res = {}
CP = os.path.join(HERE, "out", "crosscheck_cache.json")
cache = json.load(open(CP)) if os.path.exists(CP) else {}
for c in (137, 56, 43114):
    r = res[str(c)] = {"transitions": 0, "pyevmCloses": 0, "sameWrittenWords": 0, "sameStepCount": 0, "words": 0, "differ": []}
    for l in open(os.path.join(HERE, "out", f"verify_{c}.jsonl")):
        a = json.loads(l)
        if not a.get("ok"): continue
        if a["file"] not in cache:
            b = verify.verify(os.path.join(HERE, a["file"]), engine="pyevm")
            cache[a["file"]] = {"ok": b.get("ok"), "writtenWords": b.get("writtenWords"), "steps": b.get("steps"), "fail": b.get("fail"), "incomplete": b.get("incomplete")}
            json.dump(cache, open(CP, "w"))
        b = cache[a["file"]]; r["transitions"] += 1
        r["pyevmCloses"] += bool(b.get("ok")); same = a.get("writtenWords") == b.get("writtenWords")
        r["sameWrittenWords"] += same; r["sameStepCount"] += a.get("steps") == b.get("steps"); r["words"] += len(a.get("writtenWords", {}))
        if not (b.get("ok") and same): r["differ"].append({"file": a["file"], "pyevm": b.get("fail") or b.get("incomplete")})
    print(c, json.dumps({k: v for k, v in r.items()}), flush=True)
json.dump(res, open(os.path.join(HERE, "out", "crosscheck.json"), "w"), indent=1)
