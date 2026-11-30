"""Drive the planted-fault runs: one node process per mutant with a time limit, so a mutant that
loops forever is recorded as caught by timeout. usage: r1_mutdrive.py <W> <vec> <exp> <out> [indices]"""
import json, subprocess, sys, os
from concurrent.futures import ThreadPoolExecutor
W, vec, exp, outf = sys.argv[1:5]
import os
MF = os.environ.get("MUTFILE", "out/r1_mutants.json")
muts = json.load(open(MF))
idx = [int(x) for x in sys.argv[5].split(",")] if len(sys.argv) > 5 else list(range(len(muts)))
def one(k):
    o = f"{W}/r1/m_{k}.json"
    try:
        subprocess.run(["node", "--max-old-space-size=2500", "r1_mutrun.js", f"{W}/r1/replay_exports.wasm", "out/r1_map.json", vec, exp, MF, o, str(k), str(len(muts) + 1)],
                       capture_output=True, timeout=150)
        r = json.load(open(o))[0]
    except subprocess.TimeoutExpired:
        r = dict(muts[k], k=k, caught="timeout")
    except Exception as e:
        r = dict(muts[k], k=k, caught="error", msg=str(e)[:80])
    return r
with ThreadPoolExecutor(3) as ex: res = list(ex.map(one, idx))
json.dump(res, open(outf, "w"), indent=0)
from collections import Counter
print(Counter(str(r.get("caught")) for r in res))
