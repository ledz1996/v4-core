"""Three-way differential: python exact (ref.py) vs local anvil vs eth_call with the SrcProbe runtime in a state
override on one public endpoint per in-scope network.

usage: python3 -I run_diff.py <target> [--negctl] [--limit N]
  target: anvil | all | <network name>...
Reads ../results/cases.json, z3_cases.json, extra_cases.json.  Writes ../raw/diff_<target>.json (one file per network).
--negctl corrupts ONE expected value on the python side (first 'ok' case, low bit flipped) to show the comparison
reports it.
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpc, ref

ANVIL = "http://127.0.0.1:18647"


FILES = ["cases.json", "z3_cases.json", "extra_cases.json"]
TAG = ""


def load_cases():
    cs = []
    for fn, key in [(f, "cases") for f in FILES]:
        p = os.path.join("..", "results", fn)
        if not os.path.exists(p):
            continue
        for c in json.load(open(p))[key]:
            cs.append({"src": fn, "site": c.get("site"), "sig": c["sig"], "args": [(a == "True") if a in ("True", "False") else int(a) for a in c["args"]],
                       "expect": c["expect"], "reachable": c.get("reachable_from_src", True)})
    # de-duplicate
    seen, out = set(), []
    for c in cs:
        k = (c["sig"], tuple(c["args"]))
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def same(exp, got):
    """exp: ['ok', hex] | ['revert', sel|None] ; got: ('ok',hex)|('revert',sel|None)|('error',msg)"""
    if got[0] == "error":
        return None
    if exp[0] != got[0]:
        return False
    if exp[0] == "ok":
        return exp[1].lower() == got[1].lower()
    # reverts: compare selector when the endpoint returns revert data; an endpoint that hides data only shows 'revert'
    return got[1] is None or exp[1] is None or exp[1] == got[1]


def run(name, url, cases, negctl=False, batch=8, pause=0.35):
    exps = [list(c["expect"]) for c in cases]
    if negctl:
        i = next(i for i, e in enumerate(exps) if e[0] == "ok")
        exps[i] = ["ok", "0x%064x" % (int(exps[i][1], 16) ^ 1)]
    t0 = time.time()
    res = rpc.run_cases(url, [(c["sig"], c["args"]) for c in cases], batch=batch, pause=pause)
    diffs, errors, agree = [], [], 0
    for c, e, g in zip(cases, exps, res):
        s = same(e, g)
        if s is None:
            errors.append({"sig": c["sig"], "args": [str(a) for a in c["args"]], "error": g[1]})
        elif s:
            agree += 1
        else:
            diffs.append({"site": c["site"], "sig": c["sig"], "args": [str(a) for a in c["args"]], "expected": e,
                          "observed": list(g), "reachable": c["reachable"]})
    rec = {"network": name, "url": url, "cases": len(cases), "agree": agree, "differences": diffs,
           "errors": len(errors), "error_samples": errors[:5], "negctl": negctl, "seconds": round(time.time() - t0, 1),
           "calls": [[rpc.calldata(c["sig"], c["args"]), list(g)] for c, g in zip(cases, res)],
           "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(rec, open(os.path.join("..", "raw", "diff_%s%s%s.json" % (name.replace(" ", "_"), TAG, "_negctl" if negctl else "")), "w"), indent=1)
    print("%-12s cases %d agree %d differ %d errors %d (%.0fs)%s" % (name, len(cases), agree, len(diffs), len(errors),
                                                                 rec["seconds"], "  [NEGCTL]" if negctl else ""), flush=True)
    for d in diffs[:3]:
        print("   DIFF", json.dumps(d)[:420], flush=True)
    for e in errors[:1]:
        print("   ERR ", json.dumps(e)[:300], flush=True)
    return rec


if __name__ == "__main__":
    if "--files" in sys.argv:
        i = sys.argv.index("--files")
        FILES[:] = sys.argv[i + 1].split(",")
        TAG = "_" + sys.argv[i + 2]
        del sys.argv[i:i + 3]
    if "--limit" in sys.argv:
        i = sys.argv.index("--limit")
        LIMIT = int(sys.argv[i + 1])
        del sys.argv[i:i + 2]
    else:
        LIMIT = None
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    negctl = "--negctl" in sys.argv
    cases = load_cases()
    if LIMIT:
        cases = cases[:LIMIT]
    targets = args or ["anvil"]
    if targets == ["all"]:
        targets = rpc.IN_SCOPE
    for t in targets:
        if t == "anvil":
            run("anvil", ANVIL, cases, negctl, batch=8, pause=0.0)
        else:
            run(t, rpc.NETS[t]["rpc"], cases, negctl)
