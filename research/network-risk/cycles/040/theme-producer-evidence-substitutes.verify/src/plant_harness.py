"""Step 3: faults planted by the verifier in in-memory copies; the researcher's files are not modified.
Harness under test: scripts/classify.py of the unit (two static analysers must agree, and the operand values the
validator census recorded must equal the static literal).
 control : classify.py as is, output to the verifier's directory, totals must equal the unit's.
 plant A : routine fault in method 1: JUMPDEST no longer clears the abstract stack (wrong block boundary).
 plant B : input fault seen by both methods: the code of the modulus 10^6 site is altered in memory, PUSH3 0x0f4240
           at pc 21186 becomes PUSH3 0x0f4241. Both analysers then agree on a wrong literal.
usage: plant_harness.py <unit work dir> <verify dir>"""
import sys, os, json, runpy, types, io, contextlib, subprocess, shutil, hashlib
W, V = sys.argv[1], sys.argv[2]
S = os.path.join(W, "scripts")
src = open(os.path.join(S, "litsites.py")).read()
def module(text):
    m = types.ModuleType("litsites"); m.__file__ = os.path.join(S, "litsites.py"); exec(compile(text, "litsites.py", "exec"), m.__dict__); return m
def run(mod, js, outname):
    sys.modules["litsites"] = mod
    argv = sys.argv
    sys.argv = ["classify.py", "4326", os.path.join(W, "out", "mega-sites.json"), js, os.path.join(V, "out", outname)]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf): runpy.run_path(os.path.join(S, "classify.py"), run_name="__main__")
    finally: sys.argv = argv
    d = json.load(open(os.path.join(V, "out", outname)))
    return d
def summary(d):
    t = d["totals"]; b = d["byLiteral"]
    g = lambda k: b.get(k, {}).get("exec", 0)
    return {"totals": t, "modulus 10^6 strict": g("modulus|10^6|strict"), "modulus 2^96 strict": g("modulus|2^96|strict"), "modulus 2^256-1 strict": g("modulus|2^256-1|strict"),
            "multiplicand 2^128 strict": g("multiplicand|2^128|strict")}
out = {}
JS = os.path.join(W, "out", "mega-js.jsonl")
ctl = run(module(src), JS, "plant-control.json"); out["control"] = summary(ctl)
unit = json.load(open(os.path.join(W, "out", "mega-classified.json")))
out["controlEqualsUnitOutput"] = ctl["totals"] == unit["totals"] and {k: v["exec"] for k, v in ctl["byLiteral"].items()} == {k: v["exec"] for k, v in unit["byLiteral"].items()}
# plant A
assert "if op == 0x5b: st = []" in src
a = run(module(src.replace("if op == 0x5b: st = []", "if op == 0x5b: pass")), JS, "plant-A.json"); out["plantA"] = summary(a)
out["plantA"]["caughtBy"] = "methodsDisagree" if a["totals"]["methodsDisagree"] else ("valueMismatch" if a["totals"]["valueMismatch"] else None)
# plant B
AD = "0xd3d097cce997624caa7d705abb18471707180908"
code = bytes.fromhex(open(os.path.join(W, "raw", "code-4326", AD + ".hex")).read().strip().removeprefix("0x"))
assert code[21186] == 0x62 and code[21187:21190] == bytes.fromhex("0f4240") and code[21191] == 0x09, (code[21186:21192].hex())
bad = code[:21189] + b"\x41" + code[21190:]
tmp = os.path.join(V, "out", "plantB-code"); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
open(os.path.join(tmp, AD + ".hex"), "w").write(bad.hex())
subprocess.check_call(["node", os.path.join(S, "litsites2.js"), "--dir", tmp, os.path.join(V, "out", "plantB-js-one.jsonl")], stdout=subprocess.DEVNULL)
one = open(os.path.join(V, "out", "plantB-js-one.jsonl")).read().strip()
js2 = os.path.join(V, "out", "plantB-js.jsonl")
with open(js2, "w") as f:
    for ln in open(JS):
        f.write((one + "\n") if json.loads(ln)["file"].startswith(AD) else ln)
srcB = src + "\n_load = load\ndef load(path):\n    return BAD if '%s' in path else _load(path)\n" % AD
mB = module(srcB); mB.BAD = bad
b = run(mB, js2, "plant-B.json"); out["plantB"] = summary(b)
out["plantB"]["bothMethodsAgreeOnWrongLiteral"] = b["totals"]["methodsDisagree"] == 0
out["plantB"]["caughtBy"] = "valueMismatch" if b["totals"]["valueMismatch"] else ("methodsDisagree" if b["totals"]["methodsDisagree"] else None)
row = [r for r in b["rows"] if r["site"] == AD + ":21191"]
out["plantB"]["siteRow"] = row[0] if row else None
out["sha256"] = {"litsites.py": hashlib.sha256(src.encode()).hexdigest(), "mega-sites.json": hashlib.sha256(open(os.path.join(W, "out", "mega-sites.json"), "rb").read()).hexdigest()}
json.dump(out, open(os.path.join(V, "out", "plant-harness.json"), "w"), indent=1)
print(json.dumps(out, indent=1)[:3500])
