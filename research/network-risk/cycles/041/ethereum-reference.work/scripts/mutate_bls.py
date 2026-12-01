"""Measure the outside vector suite: plant one fault at a time in a copy of bls381.py and run test_bls.py on it.

  mutate_bls.py <work dir> <out json> [<parallel>]

A mutant counts as caught when test_bls.py exits non-zero (a vector fails, an assertion at import fails, or it
crashes). Mutants live in build/mut/<n>/.
"""
import sys, os, json, subprocess, shutil
from concurrent.futures import ThreadPoolExecutor
work, outp = sys.argv[1], sys.argv[2]; par = int(sys.argv[3]) if len(sys.argv) > 3 else 4
src = open(os.path.join(work, "scripts/bls381.py")).read()
M = [
 ("Fp2 multiplication sign", "return ((a[0] * b[0] - a[1] * b[1]) % P,", "return ((a[0] * b[0] + a[1] * b[1]) % P,"),
 ("Fp6 multiplication: xi dropped on a2*b2", "c1 = f2add(f2add(f2mul(a0, b1), f2mul(a1, b0)), f2mulxi(f2mul(a2, b2)))", "c1 = f2add(f2add(f2mul(a0, b1), f2mul(a1, b0)), f2mul(a2, b2))"),
 ("Fp12 multiplication: v dropped", "return (f6add(f6mul(a0, b0), f6mulv(f6mul(a1, b1))), f6add(f6mul(a0, b1), f6mul(a1, b0)))", "return (f6add(f6mul(a0, b0), f6mul(a1, b1)), f6add(f6mul(a0, b1), f6mul(a1, b0)))"),
 ("Fp6 inverse term", "t1 = f2sub(f2mulxi(f2mul(a2, a2)), f2mul(a0, a1))", "t1 = f2sub(f2mul(a2, a2), f2mul(a0, a1))"),
 ("tangent slope 3x^2 -> 2x^2", "return F.mul(F.add(F.add(x1s, x1s), x1s), F.inv(F.add(y1, y1)))", "return F.mul(F.add(x1s, x1s), F.inv(F.add(y1, y1)))"),
 ("Miller loop: addition step skipped", '        if bit == "1":\n            f = f12mul(f, line(T, Q)); T = padd(FP12, T, Q)', '        if False:\n            f = f12mul(f, line(T, Q)); T = padd(FP12, T, Q)'),
 ("Miller loop: one iteration short", 'for bit in bin(XABS)[3:]:\n        f = f12mul(f12mul(f, f), line(T, T))', 'for bit in bin(XABS)[4:]:\n        f = f12mul(f12mul(f, f), line(T, T))'),
 ("Miller loop: no inversion for negative x (equivalent for a product check)", "    return f12inv(f)\n\ndef final_exp", "    return f\n\ndef final_exp"),
 ("final exponentiation: easy part dropped", "    f = f12mul(f12conj(f), f12inv(f))            # f^(p^6 - 1)\n", ""),
 ("final exponentiation: exponent (p^6+1)/r -> (p^6+1)", "return f12pow(f, (P**6 + 1) // R)", "return f12pow(f, (P**6 + 1))"),
 ("pairing check always true", "    return final_exp(f) == F12O", "    return True"),
 ("curve parameter one bit off", "XABS = 0xd201000000010000", "XABS = 0xd201000000010001"),
 ("sgn0 ignores the second coordinate", "return (a[0] & 1) | ((a[0] == 0) & (a[1] & 1))", "return (a[0] & 1)"),
 ("SSWU constant Z", "SSWU_Z = (0, 240), (1012, 1012), (-2 % P, -1 % P)", "SSWU_Z = (0, 240), (1012, 1012), (-2 % P, 1)"),
 ("SSWU: sign of y not fixed", "    if sgn0(u) != sgn0(y): y = f2neg(y)\n", ""),
 ("isogeny: two constants swapped", "xn = poly([k[1, 3], k[1, 2], k[1, 1], k[1, 0]])", "xn = poly([k[1, 3], k[1, 1], k[1, 2], k[1, 0]])"),
 ("cofactor clearing: h_eff + 1", "return pmul(FP2, padd(FP2, q0, q1), self.h_eff)", "return pmul(FP2, padd(FP2, q0, q1), self.h_eff + 1)"),
 ("cofactor clearing skipped", "return pmul(FP2, padd(FP2, q0, q1), self.h_eff)", "return padd(FP2, q0, q1)"),
 ("expand_message_xmd: Z_pad 32 bytes", "b0 = hashlib.sha256(bytes(64) + msg", "b0 = hashlib.sha256(bytes(32) + msg"),
 ("expand_message_xmd: no xor with b0", "bytes(x ^ y for x, y in zip(b0, b[-1]))", "b[-1]"),
 ("hash_to_field: little endian", 'int.from_bytes(u[L * (j + 2 * i):L * (j + 2 * i) + L], "big")', 'int.from_bytes(u[L * (j + 2 * i):L * (j + 2 * i) + L], "little")'),
 ("domain separation tag", 'DST_POP = b"BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_"', 'DST_POP = b"BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_"'),
 ("public key subgroup check dropped", "    if p is None or not in_g1(p): return None", "    if p is None: return None"),
 ("public key at infinity accepted", "    if p is None or not in_g1(p): return None", "    if p is not None and not in_g1(p): return None"),
 ("signature subgroup check dropped", "    if not in_g2(s): return False\n", ""),
 ("empty key list accepted", "    if len(pks) == 0: return False\n", ""),
 ("G1 sign flag inverted", "if (y > (P - 1) // 2) != bool(sgn): y = P - y", "if (y > (P - 1) // 2) == bool(sgn): y = P - y"),
 ("G2 sign compares c0 before c1", "return (y[1], y[0]) > (n[1], n[0])", "return (y[0], y[1]) > (n[0], n[1])"),
 ("G1 x not range checked", '    if x >= P: raise DecodeError("G1 x not reduced")\n', ""),
 ("verification uses +G1 in place of -G1", "return pairing_product_is_one([(pk_point, h), (pneg(FP, G1), s)])", "return pairing_product_is_one([(pk_point, h), (G1, s)])"),
 ("aggregation drops the last key", "        agg = padd(FP, agg, p)\n    return core_verify_points", "        prev, agg = agg, padd(FP, agg, p)\n    agg = prev if len(pks) > 1 else agg\n    return core_verify_points"),
]
def run(i):
    name, a, b = M[i]
    if src.count(a) != 1: return {"mutant": name, "error": f"pattern occurs {src.count(a)} times"}
    d = os.path.join(work, "build/mut", str(i)); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "bls381.py"), "w").write(src.replace(a, b)); shutil.copy(os.path.join(work, "scripts/test_bls.py"), d)
    try:
        r = subprocess.run([sys.executable, os.path.join(d, "test_bls.py"), os.path.join(work, "dl/rfc/rfc9380.txt"), os.path.join(work, "dl/cst-general"),
                            os.path.join(work, "dl/bls12381tests"), os.path.join(d, "res.json")], capture_output=True, text=True, timeout=1500)
        code = r.returncode
    except subprocess.TimeoutExpired: code = "timeout"
    how = ""
    try:
        j = json.load(open(os.path.join(d, "res.json"))); how = sorted({f["test"] for f in j["failures"]}) if code else ""
    except Exception: how = (r.stderr.strip().split("\n")[-1][:160] if code != "timeout" else "timeout")
    return {"mutant": name, "caught": code != 0, "exit": code, "failedTests": how}
with ThreadPoolExecutor(par) as ex: rows = list(ex.map(run, range(len(M))))
res = {"planted": len(M), "caught": sum(1 for r in rows if r.get("caught")), "notCaught": [r["mutant"] for r in rows if not r.get("caught")], "mutants": rows}
json.dump(res, open(outp, "w"), indent=1); print(json.dumps({k: v for k, v in res.items() if k != "mutants"}, indent=1))
for r in rows: print(r)
