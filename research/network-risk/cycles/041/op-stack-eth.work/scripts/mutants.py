"""Measure the directed vector set on ruint itself: (1) an instrumented copy counts how often each rare arm of algorithms/div runs,
(2) copies with one planted fault each are built and run; a fault is caught when at least one vector differs from the Python reference.
Usage: mutants.py <ruint version> <vectors.txt> <ref.txt> <out.json>"""
import sys, os, re, shutil, subprocess, json
ver, vec, ref, outp = sys.argv[1:5]; W = os.getcwd()
SRC = f"{W}/dl/crates/src/ruint-{ver}"; ROOT = f"{W}/harness/mut-{ver}"; shutil.rmtree(ROOT, ignore_errors=True); os.makedirs(ROOT)
refw = open(ref).read().split()
def build(name, edits, cov=False):
    d = f"{ROOT}/{name}"; shutil.copytree(SRC, d + "/ruint"); applied = []
    for path, old, new, count, which in edits:
        p = f"{d}/ruint/src/{path}"; s = open(p).read(); n = s.count(old)
        if n == 0: return None, f"anchor not found in {path}: {old[:50]!r}"
        if which is None: s = s.replace(old, new)
        else:
            idx = -1
            for _ in range(which + 1): idx = s.index(old, idx + 1)
            s = s[:idx] + new + s[idx + len(old):]
        open(p, "w").write(s); applied.append(path)
    main = open(f"{W}/harness/h/src/main.rs").read()
    if cov: main = main.replace("fn main() {", "fn main() {\n    struct P; impl Drop for P { fn drop(&mut self) { let v: Vec<u64> = ruint::COV.iter().map(|c| c.load(core::sync::atomic::Ordering::Relaxed)).collect(); eprintln!(\"COV {:?}\", v); } }\n    let _p = P;")
    os.makedirs(d + "/h/src"); open(d + "/h/src/main.rs", "w").write(main)
    open(d + "/h/Cargo.toml", "w").write(f'[package]\nname = "h"\nversion = "0.0.0"\nedition = "2024"\n[dependencies]\nruint = {{ path = "../ruint", default-features = false }}\n[patch.crates-io]\nruint-macro = {{ path = "{W}/dl/crates/src/ruint-macro-1.2.1" }}\n[profile.release]\nopt-level = 3\n[workspace]\n')
    env = dict(os.environ, I256_RS=f"{W}/dl/crates/src/revm-interpreter-42.0.0/src/instructions/i256.rs", CARGO_HOME=f"{W}/harness/cargo-home", CARGO_TARGET_DIR=d + "/target")
    r = subprocess.run(["cargo", "build", "--release", "--offline"], cwd=d + "/h", env=env, capture_output=True, text=True)
    if r.returncode: return None, "build failed: " + r.stderr[-400:]
    return d + "/target/release/h", None
def run(binp):
    r = subprocess.run([binp], stdin=open(vec), capture_output=True, text=True, timeout=600)
    return r.stdout.split(), r.stderr, r.returncode
new = ver != "1.18.0"
HI = "DW::high(r) >= DW::low(q)" if new else "r.high() >= q.low()"
ARMS = ["nxm: q != 0", "nxm: subtract arm with shift == 0", "nxm: subtract arm with shift != 0", "nxm: add-back (any)", "nxm: add-back with shift == 0", "nxm: add-back with shift != 0",
        "nxm: overflow arm (top limbs equal the divisor)", "nxm: q == 0", "2x1: first correction (r > q0)", "2x1: second correction (r >= d)", "3x2: first correction", "3x2: second correction (r >= d)",
        "div: numerator < divisor early exit", "div: one limb divisor", "div: two limb divisor", "div: three or four limb divisor"]
covedits = [("lib.rs", "\npub mod algorithms;", "\npub static COV: [core::sync::atomic::AtomicU64; 16] = [const { core::sync::atomic::AtomicU64::new(0) }; 16];\n#[inline(never)] pub fn cov(i: usize) { COV[i].fetch_add(1, core::sync::atomic::Ordering::Relaxed); }\npub mod algorithms;", 1, 0),
    ("algorithms/div/knuth.rs", "            if q != 0 {\n", "            if q == 0 { crate::cov(7); }\n            if q != 0 {\n                crate::cov(0); crate::cov(if shift == 0 { 1 } else { 2 });\n", 1, None),
    ("algorithms/div/knuth.rs", "                if unlikely(borrow) {\n", "                if unlikely(borrow) {\n                    crate::cov(3); crate::cov(if shift == 0 { 4 } else { 5 });\n", 1, None),
    ("algorithms/div/knuth.rs", "            // Overflow case\n            let q = u64::MAX;\n", "            // Overflow case\n            crate::cov(6);\n            let q = u64::MAX;\n", 1, None),
    ("algorithms/div/small.rs", "    let (q1, r) = if r > q0 {\n", "    if r > q0 { crate::cov(8); }\n    let (q1, r) = if r > q0 {\n", 1, None),
    ("algorithms/div/small.rs", "    let (q1, r) = if unlikely(r >= d) {\n", "    if r >= d { crate::cov(9); }\n    let (q1, r) = if unlikely(r >= d) {\n", 1, None),
    ("algorithms/div/small.rs", f"    if {HI} {{\n", f"    if {HI} {{\n        crate::cov(10);\n", 1, None),
    ("algorithms/div/small.rs", "    if unlikely(r >= d) {\n        q1 = q1.wrapping_add(1);", "    if unlikely(r >= d) {\n        crate::cov(11);\n        q1 = q1.wrapping_add(1);", 1, None),
    ("algorithms/div/mod.rs", "    if super::lt(numerator, divisor) {\n" if new else "    if super::cmp(numerator, divisor).is_lt() {\n", ("    if super::lt(numerator, divisor) {\n" if new else "    if super::cmp(numerator, divisor).is_lt() {\n") + "        crate::cov(12);\n", 1, None),
    ("algorithms/div/mod.rs", "        [divisor] => {\n", "        [divisor] => {\n            crate::cov(13);\n", 1, None),
    ("algorithms/div/mod.rs", "        [d0, d1] => {\n", "        [d0, d1] => {\n            crate::cov(14);\n", 1, None),
    ("algorithms/div/mod.rs", "        _ => unsafe { div_nxm(numerator, divisor) },", "        _ => { crate::cov(15); unsafe { div_nxm(numerator, divisor) } }", 1, None)]
res = {"ruint": ver, "vectors": vec, "lines": len(refw)}
b, err = build("cov", covedits, cov=True)
if not b: res["coverage"] = err
else:
    o, e, rc = run(b); m = re.search(r"COV \[(.*?)\]", e); cnt = [int(x) for x in m.group(1).split(",")] if m else []
    res["coverage"] = {ARMS[i]: cnt[i] for i in range(len(cnt))}; res["coverageBuildMismatches"] = sum(1 for x, y in zip(o, refw) if x != y); res["armsNeverRun"] = [ARMS[i] for i in range(len(cnt)) if cnt[i] == 0]
K = "algorithms/div/knuth.rs"; S = "algorithms/div/small.rs"; D = "algorithms/div/mod.rs"; MU = "algorithms/mul.rs"; AD = "algorithms/add.rs"
SUBM = "DW::split(DW::muladd(a[i], b, carry))" if new else "u128::muladd(a[i], b, carry).split()"
MUT = [("Knuth loop: add-back arm never taken", [(K, "                if unlikely(borrow) {\n", "                if unlikely(borrow) && false {\n", 1, None)]),
       ("Knuth loop: add-back without decrementing the digit", [(K, "                    q = q.wrapping_sub(1);\n                    let carry = carrying_add_n", "                    let carry = carrying_add_n", 1, None)]),
       ("Knuth loop: add-back adds the divisor but drops the carry between limbs 1 and 2", [(AD, "        (lhs[i], carry) = carrying_add(lhs[i], rhs[i], carry);", "        (lhs[i], carry) = carrying_add(lhs[i], rhs[i], carry && i != 2);", 1, 0)]),
       ("Knuth loop: overflow arm digit 2^64-2 in place of 2^64-1", [(K, "            // Overflow case\n            let q = u64::MAX;", "            // Overflow case\n            let q = u64::MAX - 1;", 1, None)]),
       ("Knuth loop: borrow test of the shifted arm always false", [(K, "                    borrow != n2\n", "                    false && borrow != n2\n", 1, None)]),
       ("Knuth loop: borrow of the low limbs not subtracted from the remainder (shift == 0 arm)", [(K, "                    let (r, borrow) = r.overflowing_sub(u128::from(borrow));", "                    let (r, borrow) = r.overflowing_sub(u128::from(borrow) & 0);", 1, None)]),
       ("Knuth loop: low bits of the third numerator limb dropped from the estimate (shifted arm)", [(K, "(n0 << shift) | (numerator[j + n - 3] >> (64 - shift)),", "(n0 << shift),", 1, None)]),
       ("Knuth loop: third divisor limb dropped from the normalised divisor word", [(K, "(d << shift) | u128::from(divisor[n - 3] >> (64 - shift))", "(d << shift)", 1, 0)]),
       ("3 by 2: second correction removed", [(S, "    if unlikely(r >= d) {\n        q1 = q1.wrapping_add(1);", "    if false {\n        q1 = q1.wrapping_add(1);", 1, None)]),
       ("3 by 2: first correction tests > in place of >=", [(S, f"    if {HI} {{\n", f"    if {HI.replace('>=', '>')} {{\n", 1, None)]),
       ("2 by 1: second correction removed", [(S, "    let (q1, r) = if unlikely(r >= d) {\n", "    let (q1, r) = if false {\n", 1, None)]),
       ("2 by 1: first correction tests >= in place of >", [(S, "    let (q1, r) = if r > q0 {\n", "    let (q1, r) = if r >= q0 {\n", 1, None)]),
       ("submul: borrow between limbs dropped at limb 1", [(MU, "        (lhs[i], borrow) = borrowing_sub(lhs[i], limb, borrow);", "        (lhs[i], borrow) = borrowing_sub(lhs[i], limb, borrow && i != 1);", 1, None)]),
       ("submul: product carry between limbs dropped at limb 2", [(MU, f"        (limb, carry) = {SUBM};", f"        (limb, carry) = {SUBM.replace('carry))', 'if i == 2 { 0 } else { carry }))').replace('carry).split()', 'if i == 2 { 0 } else { carry }).split()')};", 1, None)]),
       ("div: early exit taken when numerator equals divisor", [(D, "    if super::lt(numerator, divisor) {" if new else "    if super::cmp(numerator, divisor).is_lt() {", "    if super::le(numerator, divisor) {" if new else "    if super::cmp(numerator, divisor).is_le() {", 1, None)])]
rows = []
for name, edits in MUT:
    b, err = build("m%02d" % len(rows), edits)
    if not b: rows.append({"fault": name, "built": False, "note": err}); print("NOT BUILT", name, err[:200]); continue
    try:
        o, e, rc = run(b); diff = sum(1 for x, y in zip(o, refw) if x != y) + abs(len(o) - len(refw)); note = "" if rc == 0 else "harness exited %d (%s)" % (rc, e.strip().splitlines()[0][:80] if e.strip() else "")
    except subprocess.TimeoutExpired: diff = len(refw); note = "timeout"
    first = next((i for i, (x, y) in enumerate(zip(o, refw)) if x != y), None)
    rows.append({"fault": name, "built": True, "vectorsThatDiffer": diff, "caught": diff > 0, "firstDifferingLine": first, "note": note}); print("caught" if diff else "MISSED", diff, name, note)
res["faults"] = rows; res["planted"] = sum(r["built"] for r in rows); res["caught"] = sum(1 for r in rows if r.get("caught"))
json.dump(res, open(outp, "w"), indent=1); print(ver, "coverage", res.get("coverage")); print(ver, "never run:", res.get("armsNeverRun"), "| faults caught", res["caught"], "of", res["planted"])
