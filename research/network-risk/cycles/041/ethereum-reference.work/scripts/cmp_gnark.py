"""Run build/gnark/gnarkverify on (a) the outside FastAggregateVerify vectors and (b) the jobs run_lc.py wrote, and
compare with the expected outputs and with bls381.py's verdicts.
  cmp_gnark.py <gnarkverify> <cst general dir> <bls12-381-tests dir> <jobs json> <out json>"""
import sys, json, glob, os, re, subprocess, tempfile
exe, cst, b12, jobsp, outp = sys.argv[1:6]
def run(jobs):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, dir=os.path.dirname(outp)) as f: json.dump(jobs, f); p = f.name
    r = json.loads(subprocess.run([exe, p], capture_output=True, text=True, check=True).stdout); os.unlink(p); return r
vec, want = [], []
for f in sorted(glob.glob(os.path.join(b12, "fast_aggregate_verify", "*.json"))):
    d = json.load(open(f)); i = d["input"]; vec.append({"pubkeys": i["pubkeys"], "message": i["message"], "signature": i["signature"]}); want.append(d["output"])
for f in sorted(glob.glob(os.path.join(b12, "verify", "*.json"))):
    d = json.load(open(f)); i = d["input"]; vec.append({"pubkeys": [i["pubkey"]], "message": i["message"], "signature": i["signature"]}); want.append(d["output"])
for f in sorted(glob.glob(os.path.join(cst, "tests/general/phase0/bls/fast_aggregate_verify/bls/*/data.yaml"))):
    t = open(f).read()
    vec.append({"pubkeys": re.findall(r"^\s+- '?(0x[0-9a-f]*)'?\s*$", t, re.M), "message": re.search(r"message: '?(0x[0-9a-f]*)", t).group(1),
                "signature": re.search(r"signature: '?(0x[0-9a-f]*)", t).group(1)}); want.append(re.search(r"^output: (\w+)", t, re.M).group(1) == "true")
got = run(vec)
jobs = json.load(open(jobsp)); gj = run(jobs)
res = {"outsideVectors": len(vec), "outsideVectorsExpectedTrue": sum(want), "outsideVectorsEqual": sum(1 for a, b in zip(got, want) if a == b),
       "jobs": len(jobs), "jobsEqualToPython": sum(1 for j, g in zip(jobs, gj) if j["python"] == g),
       "jobsTrue": sum(gj), "perJob": [{"note": j["note"], "keys": len(j["pubkeys"]), "python": j["python"], "gnark": g} for j, g in zip(jobs, gj)]}
res["ok"] = res["outsideVectorsEqual"] == len(vec) and res["jobsEqualToPython"] == len(jobs)
json.dump(res, open(outp, "w"), indent=1); print(json.dumps({k: v for k, v in res.items() if k != "perJob"})); print([ (p["note"][:40], p["gnark"]) for p in res["perJob"] if p["gnark"]])
sys.exit(0 if res["ok"] else 1)
