"""For every planted fault that survived (out/localrun2-mutation-seed42.json), replace the same opcode by `unreachable`
and run again. If the output still equals the expected file, the vectors never executed that instruction. If the module
traps or the output differs, the instruction was executed and the planted change was not observable."""
import sys, os, json, subprocess, tempfile, collections
HERE = os.path.dirname(os.path.abspath(__file__))
mod, vec, exp, mutp, outp = sys.argv[1:6]
b = open(mod, "rb").read(); expected = open(exp, "rb").read(); mut = json.load(open(mutp)); tmp = tempfile.mkdtemp()
rows = []
for m in mut["missed"]:
    nb = bytearray(b); assert nb[m["offset"]] == int(m["from"], 16); nb[m["offset"]] = 0x00
    mp = os.path.join(tmp, "m.wasm"); gp = os.path.join(tmp, "got.bin"); open(mp, "wb").write(nb)
    if os.path.exists(gp): os.remove(gp)
    try:
        subprocess.run(["node", "--no-warnings", os.path.join(HERE, "run_wasi.js"), mp, vec, gp], capture_output=True, timeout=30)
        got = open(gp, "rb").read() if os.path.exists(gp) else b""; reached = got != expected
    except subprocess.TimeoutExpired: reached = True
    rows.append({**m, "executedByVectors": reached})
c = collections.Counter(r["executedByVectors"] for r in rows)
byf = collections.Counter((r["function"].split(".")[-1], r["from"], r["executedByVectors"]) for r in rows)
res = {"survivors": len(rows), "neverExecuted": c[False], "executedButUnobserved": c[True], "rows": rows}
json.dump(res, open(outp, "w"), indent=1)
print({k: res[k] for k in ("survivors", "neverExecuted", "executedButUnobserved")})
print("executed but unobserved:", sorted((k[0], k[1]) for k, v in byf.items() if k[2]))
