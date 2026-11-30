"""Step 3: plant one fault in an in-memory copy of the researcher's taint routine and run the researcher's own check on it.
Nothing under hyperevm.work is written: taint.py is read, patched as a string, and executed as module 'taint'; analyze.py is executed
with an absolute output prefix inside the verifier's directory.
usage: step3_fault.py <control|mload64> """
import sys, os, types, json, runpy
sys.dont_write_bytecode = True   # the first run left a __pycache__ in the researcher's scripts folder; it was removed and this line prevents it
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.path.join(HERE, "..", "hyperevm.work")
mode = sys.argv[1]; out = os.path.join(HERE, "out", "step3-" + mode)
os.chdir(WORK); sys.path.insert(0, "scripts")
src = open("scripts/taint.py").read()
OLD = "st.append(Ul(mrange(f.mem, off, 32)) if off < (1 << 24) else 0); continue"
NEW = "st.append(Ul(mrange(f.mem, off, 64)) if off < (1 << 24) else 0); continue"
assert src.count(OLD) == 1
if mode == "mload64": src = src.replace(OLD, NEW)      # MLOAD takes the labels of 64 bytes instead of 32: a width fault that adds flows
mod = types.ModuleType("taint"); mod.__file__ = "scripts/taint.py"; exec(compile(src, "taint(in-memory)", "exec"), mod.__dict__); sys.modules["taint"] = mod
os.environ.pop("FAULT", None)
sys.argv = ["analyze.py", out]
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf): runpy.run_path("scripts/analyze.py", run_name="__main__")
# the researcher's check, imported unchanged (scripts/selftest.py: contradictions and the 'caught' rule u > baseline + 3)
sys.argv = ["selftest.py", os.path.join(HERE, "out")]
import selftest
base = selftest.contradictions("out/taint-versions.json"); u, o = selftest.contradictions(out + "-versions.json")
s = json.load(open(out + "-summary.json")); live = s["liveNonzero"]
res = {"mode": mode, "baseline": {"lostFlow": base[0], "extraFlow": base[1]}, "lostFlow": u, "extraFlow": o, "caughtByResearcherRule": u > base[0] + 3,
       "liveWordsClassLog": sum(c.get("log", 0) for c in live.values()), "breaks": s["breaks"], "bad": s["bad"], "totals": s["totals"]}
json.dump(res, open(os.path.join(HERE, "out", f"step3-{mode}-result.json"), "w"), indent=1); print(json.dumps(res))
