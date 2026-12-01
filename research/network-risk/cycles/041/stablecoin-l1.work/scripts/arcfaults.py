"""What can the Arc transition check see? Faults are planted in the replay interpreter (sevm_f.py, a copy of the cycle 40
sevm.py that also records the operands of ADD, MUL and SUB). A fault is exposed in a transition when it changed at least
one opcode result there, and caught when arcverify no longer closes the transition.
  arcfaults.py systematic <verdicts.jsonl dir> <out.json>
  arcfaults.py random <dir> <n> <seed> <out.json> [lsb]
"""
import json, os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); NR = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(NR, "cycles", "040", "established-l1.work"))
import sevm_f; sys.modules["sevm"] = sevm_f
import arcverify as AV
V = AV.V
import faults as F40   # fault models of cycle 40 (imported, not run)
M = 1 << 256; MASK = M - 1; B = 1 << 64
_cache = {}; _orig = V.check_side
def cached(cap, tag, cid):
    k = (cap["start"], cap["end"], tag)
    if k not in _cache: _cache[k] = _orig(cap, tag, cid)
    return _cache[k]
V.check_side = cached
_caps = {}
_load = json.load
def limbs(x, n=None):
    out = []
    while x: out.append(x & (B - 1)); x >>= 64
    while n and len(out) < n: out.append(0)
    return out or [0]
def knuth(u, v):
    """Knuth algorithm D on 64 bit limbs. Returns (quotient, remainder, add-back steps, steps whose two top numerator limbs
    equal the two top divisor limbs). Divisors of one limb take the short path and report zero for both counters."""
    vl = limbs(v)
    if len(vl) < 2 or u < v: return u // v, u % v, 0, 0
    s = 64 - vl[-1].bit_length(); vn = limbs(v << s); un = limbs(u << s); n = len(vn); un += [0] * (max(n + 1, len(un) + 1) - len(un)); m = len(un) - n - 1
    q = 0; addback = 0; eq = 0
    for j in range(m, -1, -1):
        num = un[j + n] * B + un[j + n - 1]
        if un[j + n] == vn[n - 1] and un[j + n - 1] == vn[n - 2]: eq += 1
        qh = min(num // vn[n - 1], B - 1); rh = num - qh * vn[n - 1]
        while rh < B and qh * vn[n - 2] > rh * B + un[j + n - 2]: qh -= 1; rh += vn[n - 1]
        # multiply and subtract
        t = sum(un[j + i] << (64 * i) for i in range(n + 1)) - qh * (v << s)
        if t < 0: qh -= 1; t += (v << s); addback += 1
        for i in range(n + 1): un[j + i] = (t >> (64 * i)) & (B - 1)
        q += qh << (64 * j)
    return q, (sum(x << (64 * i) for i, x in enumerate(un)) >> s), addback, eq
def selftest_knuth(n=20000, seed=41):
    rnd = random.Random(seed); ab = 0
    for _ in range(n):
        u = rnd.getrandbits(rnd.choice([256, 320, 384, 512])); v = rnd.getrandbits(rnd.choice([65, 128, 160, 192, 255, 256])) | 1 << 64
        q, r, a, e = knuth(u, v); assert (q, r) == divmod(u, v); ab += a
    # directed: operands that take the add-back arm (the add-back rows of the divmnu test table in Hacker's Delight, widened
    # to 64 bit limbs, least significant limb first) and the equal-top-limbs condition
    L = lambda *x: sum(v << (64 * i) for i, v in enumerate(x)); took = eqs = 0
    for u, v in ((L(3, 0, 1 << 63), L(1, 0, 1 << 61)), (L(3, 0, 1 << 47), L(1, 0, 1 << 45)), (L(0, 0, 1 << 47, (1 << 47) - 1), L(1, 0, 1 << 47)),
                 (L(0, (1 << 48) - 2, 0, 1 << 47), L((1 << 48) - 1, 0, 1 << 47)), (L(0, B - 2, 0, 1 << 63), L(B - 1, 0, 1 << 63))):
        q, r, a, e = knuth(u, v); assert (q, r) == divmod(u, v) and a == 1; took += a; eqs += e
    assert took == 5 and eqs == 2
    return {"randomAddBacks": ab, "directedAddBacks": took, "directedEqualTopLimbs": eqs}

class Model(F40.Model): pass
def mk(name, op, fn): return Model(name, op, fn)
def carry(k):
    w = 1 << (64 * (k + 1))
    return lambda r, l: r - w if k < 3 and ((l[0] % w) + (l[1] % w)) >> (64 * (k + 1)) else None
def borrow(k):
    w = 1 << (64 * (k + 1))
    return lambda r, l: r + w if (l[0] % w) < (l[1] % w) else None
def mulhi(i, j):
    def f(r, l):
        a = limbs(l[0], 4); b = limbs(l[1], 4); hi = (a[i] * b[j]) >> 64
        return r - (hi << (64 * (i + j + 1))) if hi and i + j + 1 < 4 else None
    return f
def mulmod_noreduce(r, l):
    a, b, c = l
    return r + c if c and a * b >= M and c != MASK and r + c < M else None
def mulmod_endaround(r, l):
    a, b, c = l; p = a * b
    return r - 1 if c == MASK and p >= M and (p & MASK) + (p >> 256) >= M else None
def div_addback(which):
    def f(r, l):
        if which == "mulmod":
            a, b, c = l
            if not c or a * b < M: return None
            q, rr, ab, eq = knuth(a * b, c); return r + c if ab else None
        a, b = l
        if not b: return None
        q, rr, ab, eq = knuth(a, b); return (r + 1 if which == "div" else r + b) if ab else None
    return f
def toplimbs_equal(which):
    def f(r, l):
        if which == "mulmod":
            a, b, c = l
            if not c or a * b < M: return None
            return r + c if knuth(a * b, c)[3] else None
        a, b = l
        if not b: return None
        return (r + 1 if which == "div" else r + b) if knuth(a, b)[3] else None
    return f
def models():
    out = [m for m in F40.models()]
    out += [mk("ADD drops the carry from limb %d into limb %d" % (k, k + 1), 0x01, carry(k)) for k in range(3)]
    out += [mk("SUB drops the borrow taken from limb %d" % (k + 1), 0x03, borrow(k)) for k in range(3)]
    out += [mk("MUL loses the high half of limb product a%d*b%d" % (i, j), 0x02, mulhi(i, j)) for i, j in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2))]
    out += [mk("MULMOD skips the last conditional subtraction (wide product, modulus below 2^256-1)", 0x09, mulmod_noreduce),
            mk("MULMOD with modulus 2^256-1 drops the end-around carry", 0x09, mulmod_endaround),
            mk("MULMOD omits the add-back step of the long division", 0x09, div_addback("mulmod")),
            mk("DIV omits the add-back step of the long division", 0x04, div_addback("div")),
            mk("MOD omits the add-back step of the long division", 0x06, div_addback("mod")),
            mk("MULMOD takes the top quotient limb as zero when the two top numerator limbs equal the divisor's (the ruint 1.21.0 condition)", 0x09, toplimbs_equal("mulmod")),
            mk("DIV takes the top quotient limb as zero when the two top numerator limbs equal the divisor's", 0x04, toplimbs_equal("div"))]
    return out
def ok_files(d): return [os.path.join(d, json.loads(l)["file"]) for l in open(os.path.join(d, "verdicts.jsonl")) if json.loads(l).get("ok")]
def systematic(dirs, outp):
    fl = [f for d in dirs for f in ok_files(d)]; V.STEP_LIMIT = 1_500_000; res = []
    for mdl in models():
        row = {"fault": mdl if isinstance(mdl, str) else mdl.name, "transitions": len(fl), "exposed": 0, "caught": 0, "executionsChanged": 0, "missed": []}
        for f in fl:
            if isinstance(mdl, str):
                orig = sevm_f.Machine.__init__
                def init(self, *a, _o=orig, **k): _o(self, *a, **k); self.flags = {mdl}
                sevm_f.Machine.__init__ = init
                try: r = AV.verify(f)
                finally: sevm_f.Machine.__init__ = orig
                if not r["ok"]: row["exposed"] += 1; row["caught"] += 1
            else:
                mdl.hits = 0; r = AV.verify(f, fault=(mdl.op, mdl))
                if mdl.hits:
                    row["exposed"] += 1; row["executionsChanged"] += mdl.hits
                    if not r["ok"]: row["caught"] += 1
                    elif len(row["missed"]) < 5: row["missed"].append(os.path.basename(f))
        res.append(row); print(json.dumps(row), flush=True)
    json.dump({"knuthSelftestAddBacks": selftest_knuth(), "files": len(fl), "models": res}, open(outp, "w"), indent=1)
OPS = dict(F40.OPS)
def rand(dirs, n, seed, outp, mode="anybit"):
    rnd = random.Random(seed); fl = [f for d in dirs for f in ok_files(d)]; res = {}; V.STEP_LIMIT = 1_500_000
    for _ in range(n):
        p = rnd.choice(fl); op = rnd.choice(sorted(OPS)); cnt = {"n": 0}
        def count(res_, m): cnt["n"] += 1; return res_
        AV.verify(p, fault=(op, count))
        if cnt["n"] == 0: continue
        k = rnd.randrange(cnt["n"]); bit = rnd.randrange(256) if mode == "anybit" else 0; st = {"i": 0}
        def flip(res_, m):
            st["i"] += 1
            return res_ ^ (1 << bit) if st["i"] - 1 == k else res_
        r = AV.verify(p, fault=(op, flip)); row = res.setdefault(OPS[op], {"planted": 0, "caught": 0, "missed": []})
        row["planted"] += 1
        if not r["ok"]: row["caught"] += 1
        elif len(row["missed"]) < 4: row["missed"].append({"file": os.path.basename(p), "occurrence": k, "of": cnt["n"], "bit": bit})
    tot = {"planted": sum(r["planted"] for r in res.values()), "caught": sum(r["caught"] for r in res.values())}
    json.dump({"seed": seed, "mode": mode, "total": tot, "byOpcode": res}, open(outp, "w"), indent=1); print(json.dumps(tot)); print(json.dumps({k: (v["planted"], v["caught"]) for k, v in sorted(res.items())}))
if __name__ == "__main__":
    if sys.argv[1] == "selftest": print("knuth selftest add-back steps taken:", selftest_knuth())
    elif sys.argv[1] == "systematic": systematic(sys.argv[2:-1], sys.argv[-1])
    else: rand([sys.argv[2]], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6] if len(sys.argv) > 6 else "anybit")
