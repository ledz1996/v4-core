# Plant one fault of the verifier's choosing in the researcher's replay interpreter (in memory) and run their
# transition check (arcverify.verify) over every transition they marked ok. Nothing is written in their directory.
import sys, os, json, glob
W = sys.argv[1]; sys.path.insert(0, os.path.join(W, "scripts"))
sys.dont_write_bytecode = True
import arcfaults as AF   # imports sevm_f as sevm and arcverify; defines Model
AV = AF.AV; M = 1 << 256; H = 1 << 128
def s128(x):
    x &= H - 1
    return x - H if x >> 127 else x
def slt_low128(r, l):
    a, b = l; w = 1 if s128(a) < s128(b) else 0
    return w if w != r else None
dirs = sorted(d for d in glob.glob(os.path.join(W, "raw", "5042", "*")) if os.path.exists(os.path.join(d, "verdicts.jsonl")))
fl = [f for d in dirs for f in AF.ok_files(d)]
AV.V.STEP_LIMIT = 1_500_000
def sar_trunc(r, l):
    s, x = l
    if x >= 0 or s == 0 or s >= 256: return None
    w = -((-x) >> s)            # rounds toward zero instead of toward minus infinity
    return w % M if w % M != r else None
FAULTS = {"slt": ("SLT compares only the low 128 bits, read as signed 128 bit values", 0x12, slt_low128),
          "sar": ("SAR of a negative value rounds toward zero instead of toward minus infinity (shift 1 to 255)", 0x1d, sar_trunc)}
n, op, fn = FAULTS[sys.argv[2]]
mdl = AF.Model(n, op, fn)
row = {"fault": mdl.name, "transitions": len(fl), "baselineOk": 0, "exposed": 0, "caught": 0, "executionsChanged": 0, "missed": [], "caughtReasons": {}}
for f in fl:
    base = AV.verify(f); row["baselineOk"] += bool(base["ok"])
    mdl.hits = 0; r = AV.verify(f, fault=(op, mdl))
    if mdl.hits:
        row["exposed"] += 1; row["executionsChanged"] += mdl.hits
        if not r["ok"]:
            row["caught"] += 1; k = str(r.get("error", r.get("incomplete", "?")))[:80]; row["caughtReasons"][k] = row["caughtReasons"].get(k, 0) + 1
        else: row["missed"].append(os.path.basename(f))
print(json.dumps(row, indent=1))
