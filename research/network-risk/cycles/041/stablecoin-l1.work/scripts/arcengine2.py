"""Second method for the Arc transitions: replay every closed transition with tools/opdiff/pyevm.py through the cycle 40
adapter engine2.py (shares no code with sevm.py). usage: arcengine2.py <dir> [...] <out.jsonl>"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import arcverify as AV
out = open(sys.argv[-1], "w"); ok = n = 0
for d in sys.argv[1:-1]:
    for l in open(os.path.join(d, "verdicts.jsonl")):
        r = json.loads(l)
        if not r.get("ok"): continue
        v = AV.verify(os.path.join(d, r["file"]), engine="pyevm"); n += 1; ok += v["ok"]
        same = v.get("writtenWords") == r.get("writtenWords")
        out.write(json.dumps({"file": r["file"], "ok": v["ok"], "sameWrittenWordsAsSevm": same, "fail": v.get("fail"), "incomplete": v.get("incomplete"), "steps": v.get("steps")}) + "\n")
print(json.dumps({"transitions": n, "closedWithPyevm": ok}))
