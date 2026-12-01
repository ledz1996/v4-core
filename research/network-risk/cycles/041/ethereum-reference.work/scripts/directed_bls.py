"""Directed operands for the three branches that the outside vectors did not reach (out/mutate_bls.json):
the public key subgroup check, the signature subgroup check, and the zero branch of sgn0.

  directed_bls.py <work dir> <jobs of a real run> <out json>

1. Public keys moved by a point of small order. T has order 3, 11 or 10177 on E(Fp) (the cofactor of G1 is
   3 * 11^2 * 10177^2 * 859267^2 * 52437899^2). pk + T pairs with H(m) exactly as pk does, because e(T, H) has
   order dividing gcd(ord T, r) = 1. So a verifier without the subgroup check accepts pk + T, and a correct one
   must refuse. Tested on the valid outside vectors and on a real mainnet job, in bls381.py and in gnark-crypto.
2. Signatures moved by a point of order 13 on the twist, outside G2.
3. sgn0 on operands with first coordinate zero, against the definition in RFC 9380 section 4.1.
"""
import sys, os, json, glob, random, subprocess, tempfile, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bls381 as B
work, jobsp, outp = sys.argv[1:4]
S = B.Suite(os.path.join(work, "dl/rfc/rfc9380.txt")); rnd = random.Random(4141)
H1 = (B.XABS + 1) ** 2 // 3                         # cofactor of G1: (x-1)^2/3 with x = -XABS
assert (B.XABS + 1) ** 2 % 3 == 0 and H1 == 0x396c8c005555e1568c00aaab0000aaab
def rand_g1_curve_point():
    while True:
        x = rnd.randrange(B.P); y = B.fp_sqrt((x ** 3 + 4) % B.P)
        if y is not None: return (x, y)
def of_order(F, rand_point, group_order, order):
    """A point of exact prime order `order`: clear everything else, then multiply by `order` until one step from
    infinity. (Dividing the group order by `order` once is not enough where the Sylow subgroup is not cyclic.)"""
    co = group_order
    while co % order == 0: co //= order
    while True:
        t = B.pmul(F, rand_point(), co)
        if t is None: continue
        while True:
            n = B.pmul(F, t, order)
            if n is None: return t
            t = n
def torsion_g1(order):
    assert H1 % order == 0
    return of_order(B.FP, rand_g1_curve_point, H1 * B.R, order)
# order of E'(Fp2): #E'(Fp2) = h2 * r. h2 from the curve family: (x^8 - 4x^7 + 5x^6 - 4x^4 + 6x^3 - 4x^2 - 4x + 13)/9
x = -B.XABS
H2 = (x**8 - 4 * x**7 + 5 * x**6 - 4 * x**4 + 6 * x**3 - 4 * x**2 - 4 * x + 13) // 9
assert (x**8 - 4 * x**7 + 5 * x**6 - 4 * x**4 + 6 * x**3 - 4 * x**2 - 4 * x + 13) % 9 == 0 and H2 % 13 == 0
def rand_twist_point():
    while True:
        xx = (rnd.randrange(B.P), rnd.randrange(B.P)); y = B.f2sqrt(B.f2add(B.f2mul(B.f2mul(xx, xx), xx), B.B2))
        if y is not None: return (xx, y)
q = rand_twist_point(); assert B.pmul(B.FP2, q, H2 * B.R) is None, "twist order formula"
def torsion_g2(order): return of_order(B.FP2, rand_twist_point, H2 * B.R, order)
def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)

cases = []          # (label, pubkeys bytes list, message, signature)
for f in sorted(glob.glob(os.path.join(work, "dl/cst-general/tests/general/phase0/bls/fast_aggregate_verify/bls/*valid*/data.yaml"))):
    t = open(f).read()
    cases.append((f.split("/")[-2], [hx(v) for v in re.findall(r"^\s+- '?(0x[0-9a-f]*)'?\s*$", t, re.M)], hx(re.search(r"message: '?(0x[0-9a-f]*)", t).group(1)),
                  hx(re.search(r"signature: '?(0x[0-9a-f]*)", t).group(1))))
for f in sorted(glob.glob(os.path.join(work, "dl/bls12381tests/verify/*valid*.json")))[:6]:
    d = json.load(open(f))
    if d["output"] is True: cases.append((os.path.basename(f), [hx(d["input"]["pubkey"])], hx(d["input"]["message"]), hx(d["input"]["signature"])))
real = [j for j in json.load(open(jobsp)) if j["note"] == "real"][0]
cases.append(("mainnet finality update, %d keys" % len(real["pubkeys"]), [hx(k) for k in real["pubkeys"]], hx(real["message"]), hx(real["signature"])))

rows, gjobs = [], []
def agg_points(pts):
    a = None
    for p in pts: a = B.padd(B.FP, a, p)
    return a
for label, pks, msg, sig in cases:
    pts = [B.g1_decompress(k) for k in pks]
    base = B.fast_aggregate_verify(S, pks, msg, sig)
    for order in (3, 11, 10177):
        T = torsion_g1(order); i = rnd.randrange(len(pts)); moved = list(pts); moved[i] = B.padd(B.FP, pts[i], T)
        assert B.on_g1(moved[i]) and not B.in_g1(moved[i])
        mk = list(pks); mk[i] = B.g1_compress(moved[i])
        correct = B.fast_aggregate_verify(S, mk, msg, sig)                         # must be False
        unchecked = B.core_verify_points(S, agg_points(moved), msg, sig)           # the verifier without the key check: True
        rows.append({"kind": "public key + point of order %d" % order, "case": label, "unmoved": base, "bls381": correct, "withoutSubgroupCheck": unchecked})
        gjobs.append({"pubkeys": ["0x" + k.hex() for k in mk], "message": "0x" + msg.hex(), "signature": "0x" + sig.hex()})
    T2 = torsion_g2(13); s = B.g2_decompress(sig); ms = B.padd(B.FP2, s, T2)
    assert B.on_g2(ms) and not B.in_g2(ms)
    msb = B.g2_compress(ms)
    correct = B.fast_aggregate_verify(S, pks, msg, msb)
    unchecked = B.pairing_product_is_one([(agg_points(pts), S.hash_to_g2(msg, B.DST_POP)), (B.pneg(B.FP, B.G1), ms)])
    rows.append({"kind": "signature + point of order 13 on the twist", "case": label, "unmoved": base, "bls381": correct, "withoutSubgroupCheck": unchecked})
    gjobs.append({"pubkeys": ["0x" + k.hex() for k in pks], "message": "0x" + msg.hex(), "signature": "0x" + msb.hex()})
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, dir=os.path.join(work, "build")) as f: json.dump(gjobs, f); p = f.name
g = json.loads(subprocess.run([os.path.join(work, "build/bin/gnarkverify"), p], capture_output=True, text=True, check=True).stdout)
for r, gg in zip(rows, g): r["gnark"] = gg
json.dump(gjobs, open(os.path.join(work, "out/directed-blsjobs.json"), "w"))
# sgn0, RFC 9380 section 4.1 (sgn0_m_eq_2): sign_0 = x_0 mod 2; zero_0 = x_0 == 0; sign_1 = x_1 mod 2; return sign_0 OR (zero_0 AND sign_1)
sg = [((0, 1), 1), ((0, 2), 0), ((0, B.P - 1), 0), ((0, B.P - 2), 1), ((1, 0), 1), ((2, 1), 0), ((0, 0), 0), ((B.P - 1, 1), 0), ((B.P - 2, 0), 1)]
sgn_ok = sum(1 for a, w in sg if B.sgn0(a) == w)
res = {"seed": 4141, "cases": len(cases), "rows": rows,
       "publicKeyMoves": {"n": sum(1 for r in rows if r["kind"].startswith("public")), "refusedByBls381": sum(1 for r in rows if r["kind"].startswith("public") and r["bls381"] is False),
                          "refusedByGnark": sum(1 for r in rows if r["kind"].startswith("public") and r["gnark"] is False),
                          "acceptedWithoutSubgroupCheck": sum(1 for r in rows if r["kind"].startswith("public") and r["withoutSubgroupCheck"] is True)},
       "signatureMoves": {"n": sum(1 for r in rows if r["kind"].startswith("signature")), "refusedByBls381": sum(1 for r in rows if r["kind"].startswith("signature") and r["bls381"] is False),
                          "refusedByGnark": sum(1 for r in rows if r["kind"].startswith("signature") and r["gnark"] is False),
                          "acceptedWithoutSubgroupCheck": sum(1 for r in rows if r["kind"].startswith("signature") and r["withoutSubgroupCheck"] is True)},
       "sgn0Directed": {"n": len(sg), "equalToRfcDefinition": sgn_ok}, "allUnmovedValid": all(r["unmoved"] for r in rows)}
res["ok"] = (res["allUnmovedValid"] and res["publicKeyMoves"]["refusedByBls381"] == res["publicKeyMoves"]["n"] == res["publicKeyMoves"]["refusedByGnark"]
             and res["signatureMoves"]["refusedByBls381"] == res["signatureMoves"]["n"] == res["signatureMoves"]["refusedByGnark"] and sgn_ok == len(sg))
json.dump(res, open(outp, "w"), indent=1); print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1)); sys.exit(0 if res["ok"] else 1)
