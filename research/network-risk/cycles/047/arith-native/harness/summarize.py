"""Collect the result files into a compact summary (printed, and used for RESULT.json)."""
import sys, os, json, glob
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
out = {"differential": {}}
for tagname in ("mainraw", "main", "extra"):
    for f in sorted(glob.glob(os.path.join(R, "raw", "diff_*_%s.json" % tagname))):
        d = json.load(open(f))
        net = d["network"]
        cur = out["differential"].setdefault(net, {})
        if tagname == "main" and "main" in cur:
            continue                      # the rerun with recorded raw calls supersedes the first main run
        cur["main" if tagname in ("main", "mainraw") else "extra"] = {
            "cases": d["cases"], "agree": d["agree"], "differ": len(d["differences"]), "errors": d["errors"],
            "utc": d["utc"], "file": os.path.relpath(f, R), "url": d["url"]}
print("%-11s %-24s %-24s" % ("network", "main (cases/agree/differ/err)", "extra (cases/agree/differ/err)"))
for net, v in out["differential"].items():
    f = lambda k: "%d/%d/%d/%d" % (v[k]["cases"], v[k]["agree"], v[k]["differ"], v[k]["errors"]) if k in v else "-"
    print("%-11s %-24s %-24s" % (net, f("main"), f("extra")))
json.dump(out, open(os.path.join(R, "results", "differential_summary.json"), "w"), indent=1)
