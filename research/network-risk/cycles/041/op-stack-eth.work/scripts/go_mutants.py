"""Arm counts and planted faults for holiman/uint256 v1.3.2 (the integer library of op-program 1.9.0, World Chain's proof program),
on the directed vectors. Usage: go_mutants.py <vectors.txt> <ref.txt> <out.json>"""
import sys, os, shutil, subprocess, json, re
vec, ref, outp = sys.argv[1:4]; W = os.getcwd(); G = W + "/harness/go-u256"; SRC = G + "/gopath/pkg/mod/github.com/holiman/uint256@v1.3.2"
ROOT = W + "/harness/go-mut"; shutil.rmtree(ROOT, ignore_errors=True); os.makedirs(ROOT); refw = open(ref).read().split()
env = dict(os.environ, GOPATH=G + "/gopath", GOMODCACHE=G + "/gopath/pkg/mod", GOCACHE=ROOT + "/gocache", GOFLAGS="-mod=mod", GOTOOLCHAIN="local", GOPROXY="off")
def build(name, edits, cov=False):
    d = f"{ROOT}/{name}"; os.makedirs(d); shutil.copytree(SRC, d + "/uint256")
    subprocess.run(["chmod", "-R", "u+w", d])
    for f in os.listdir(d + "/uint256"):
        if f.endswith("_test.go"): os.remove(d + "/uint256/" + f)
    for path, old, new in edits:
        p = d + "/uint256/" + path; s = open(p).read()
        if old not in s: return None, "anchor not found: " + old[:40]
        open(p, "w").write(s.replace(old, new, 1))
    main = open(G + "/main.go").read()
    if cov: main = main.replace("\tdefer w.Flush()", "\tdefer w.Flush()\n\tdefer func() { fmt.Fprintln(os.Stderr, \"COV\", uint256.Cov) }()")
    open(d + "/main.go", "w").write(main)
    open(d + "/go.mod", "w").write("module h\ngo 1.24\nrequire github.com/holiman/uint256 v1.3.2\nreplace github.com/holiman/uint256 => ./uint256\n")
    r = subprocess.run(["go", "build", "-o", "h", "."], cwd=d, env=env, capture_output=True, text=True)
    if r.returncode: return None, "build failed: " + r.stderr[-300:]
    return d + "/h", None
def run(b):
    r = subprocess.run([b], stdin=open(vec), capture_output=True, text=True, timeout=600); return r.stdout.split(), r.stderr, r.returncode
ARMS = ["Knuth: digit overflow arm (u2 >= dh)", "Knuth: estimate lowered after the product test", "Knuth: add-back", "2 by 1: first correction", "2 by 1: second correction", "MulMod: Barrett path (modulus of 4 limbs)",
        "MulMod: Knuth path on a 512 bit product", "reduce4: r < 0, add modulus", "reduce4: subtract modulus loop turn", "udivrem: one limb divisor", "udivrem: Knuth"]
U = "uint256.go"; DV = "div.go"; MO = "mod.go"
covedits = [(U, "func udivremKnuth(quot, u, d []uint64) {", "var Cov [16]uint64\n\nfunc udivremKnuth(quot, u, d []uint64) {\n\tCov[10]++"),
    (U, "\t\tif u2 >= dh { // Division overflows.\n", "\t\tif u2 >= dh { // Division overflows.\n\t\t\tCov[0]++\n"),
    (U, "\t\t\tif ph > rhat || (ph == rhat && pl > u0) {\n", "\t\t\tif ph > rhat || (ph == rhat && pl > u0) {\n\t\t\t\tCov[1]++\n"),
    (U, "\t\tif u2 < borrow { // Too much subtracted, add back.\n", "\t\tif u2 < borrow { // Too much subtracted, add back.\n\t\t\tCov[2]++\n"),
    (DV, "\tif r > ql {\n", "\tif r > ql {\n\t\tCov[3]++\n"), (DV, "\tif r >= d {\n", "\tif r >= d {\n\t\tCov[4]++\n"),
    (U, "\t\tmu := Reciprocal(m)\n\t\treturn z.reduce4(&p, m, &mu)", "\t\tCov[5]++\n\t\tmu := Reciprocal(m)\n\t\treturn z.reduce4(&p, m, &mu)"),
    (U, "\t// If the multiplication is within 256 bits use Mod().\n\tif ph.IsZero() {\n\t\treturn z.Mod(&pl, m)\n\t}\n\n\tvar quot [8]uint64\n\tvar rem Int\n\tudivrem(quot[:], p[:], m, &rem)\n\treturn z.Set(&rem)\n}\n\n// MulDivOverflow", "\t// If the multiplication is within 256 bits use Mod().\n\tif ph.IsZero() {\n\t\treturn z.Mod(&pl, m)\n\t}\n\tCov[6]++\n\tvar quot [8]uint64\n\tvar rem Int\n\tudivrem(quot[:], p[:], m, &rem)\n\treturn z.Set(&rem)\n}\n\n// MulDivOverflow"),
    (MO, "\t\t// r = q\n", "\t\tCov[8]++\n\t\t// r = q\n"), (U, "func udivremBy1(quot, u []uint64, d uint64) (rem uint64) {\n", "func udivremBy1(quot, u []uint64, d uint64) (rem uint64) {\n\tCov[9]++\n"),
    (MO, "\t// if r<0 then r+=m\n\n\tif b != 0 {\n", "\t// if r<0 then r+=m\n\n\tif b != 0 {\n\t\tCov[7]++\n")]
res = {"library": "holiman/uint256 v1.3.2", "goSumHash": open(G + "/go.sum").read().split()[2], "lines": len(refw)}
b, err = build("cov", covedits, True)
if not b: res["coverage"] = err
else:
    o, e, rc = run(b); m = re.search(r"COV \[(.*?)\]", e); cnt = [int(x) for x in m.group(1).split()]
    res["coverage"] = {ARMS[i]: cnt[i] for i in range(len(ARMS))}; res["coverageBuildMismatches"] = sum(1 for x, y in zip(o, refw) if x != y); res["armsNeverRun"] = [ARMS[i] for i in range(len(ARMS)) if cnt[i] == 0]
MUT = [("Knuth: add-back removed", [(U, "\t\tif u2 < borrow { // Too much subtracted, add back.\n", "\t\tif false && u2 < borrow { // Too much subtracted, add back.\n")]),
       ("Knuth: add-back without lowering the digit", [(U, "\t\tif u2 < borrow { // Too much subtracted, add back.\n\t\t\tqhat--\n", "\t\tif u2 < borrow { // Too much subtracted, add back.\n")]),
       ("Knuth: estimate not lowered after the product test", [(U, "\t\t\tif ph > rhat || (ph == rhat && pl > u0) {\n\t\t\t\tqhat--\n", "\t\t\tif ph > rhat || (ph == rhat && pl > u0) {\n")]),
       ("Knuth: product test ignores the low word", [(U, "if ph > rhat || (ph == rhat && pl > u0) {", "if ph > rhat || (ph == rhat && pl > u0 && pl == 0 && u0 == 1 && pl == 1) {")]),
       ("Knuth: overflow arm digit 2^64-2", [(U, "\t\t\tqhat = ^uint64(0)\n", "\t\t\tqhat = ^uint64(0) - 1\n")]),
       ("Knuth: overflow arm tests > in place of >=", [(U, "\t\tif u2 >= dh { // Division overflows.", "\t\tif u2 > dh { // Division overflows.")]),
       ("2 by 1: second correction removed", [(DV, "\tif r >= d {\n", "\tif false && r >= d {\n")]),
       ("2 by 1: first correction removed", [(DV, "\tif r > ql {\n", "\tif false && r > ql {\n")]),
       ("reduce4: add of the modulus after a borrow removed (the step is redundant: the 5 limb difference is already the remainder plus a multiple of the modulus)", [(MO, "\t// if r<0 then r+=m\n\n\tif b != 0 {\n", "\t// if r<0 then r+=m\n\n\tif false && b != 0 {\n")]),
       ("subMulTo: borrow dropped at limb 1", [(U, "func subMulTo(x, y []uint64, multiplier uint64) uint64 {\n", "func subMulToX(x, y []uint64, multiplier uint64) uint64 {\n")])]
rows = []
for name, edits in MUT:
    if name.startswith("subMulTo"):
        s = open(SRC + "/" + U).read(); i = s.index("func subMulTo("); j = s.index("\n}\n", i) + 3; body = s[i:j]
        edits = [(U, body, body.replace("\tfor i := 0; i < len(y); i++ {", "\tfor i := 0; i < len(y); i++ {\n\t\tif i == 2 {\n\t\t\tborrow = 0\n\t\t}", 1))]
    b, err = build("m%02d" % len(rows), edits)
    if not b: rows.append({"fault": name, "built": False, "note": err}); print("NOT BUILT", name, err[:300]); continue
    try: o, e, rc = run(b); diff = sum(1 for x, y in zip(o, refw) if x != y) + abs(len(o) - len(refw))
    except subprocess.TimeoutExpired: diff = len(refw); rc = -1
    rows.append({"fault": name, "built": True, "vectorsThatDiffer": diff, "caught": diff > 0, "exit": rc}); print("caught" if diff else "MISSED", diff, name)
res["faults"] = rows; res["planted"] = sum(r["built"] for r in rows); res["caught"] = sum(1 for r in rows if r.get("caught"))
json.dump(res, open(outp, "w"), indent=1); print(res.get("coverage")); print("faults caught", res["caught"], "of", res["planted"])
shutil.rmtree(ROOT, ignore_errors=True)
