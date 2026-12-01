"""z3-generated operands: branch predicate of an engine kernel AND the reachability constraint of the src/ site.
Each solved instance is replayed through the instrumented port to confirm that the intended branch is taken.
Writes ../results/z3_cases.json.   usage: python3 -I z3_operands.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import ref, kernels
import ruint_port as R
import monad_port as Mo

MIN_SQRT, MAX_SQRT = 4295128739, 1461446703485210103287273052203988822378723970342
W256 = (1 << 256) - 1
out = []
unsat_notes = []


def L(x, i):
    return Extract(64 * i + 63, 64 * i, x)


def nlimbs(x, n):
    """x has exactly n significant 64-bit limbs"""
    c = []
    if n > 0:
        c.append(L(x, n - 1) != 0)
    for i in range(n, 4):
        c.append(L(x, i) == 0)
    return And(c) if c else BoolVal(True)


def lz_is(limb, k):
    """leading zeros of a 64-bit term == k"""
    if k == 64:
        return limb == 0
    return And(Extract(63, 63 - k, limb) == BitVecVal(1, k + 1))


def run_tags(kern, sig, args):
    R.TRACE.clear()
    Mo.TRACE.clear()
    ref.KERN = kern
    try:
        res = ref.expect(sig, args)
    finally:
        ref.KERN = ref.Exact
    return res, sorted(set(R.TRACE) | set(Mo.TRACE))


def solve(name, site, kern, want_tag, sig, vars_, cons, to_args, timeout=60000, reachable=True):
    s = Solver()
    s.set("timeout", timeout)
    s.add(cons)
    r = s.check()
    if r == unsat:
        unsat_notes.append({"name": name, "site": site, "kernel": kern.name if kern else None, "tag": want_tag, "result": "unsat"})
        print("UNSAT   ", name)
        return
    if r != sat:
        unsat_notes.append({"name": name, "site": site, "tag": want_tag, "result": "unknown(timeout)"})
        print("UNKNOWN ", name)
        return
    m = s.model()
    vals = {str(v): m.eval(v, model_completion=True).as_long() for v in vars_}
    args = to_args(vals)
    exp = ref.expect(sig, args)
    res, tags = run_tags(kern, sig, args)
    hit = want_tag in tags
    print("SAT     ", name, "| branch hit:", hit, "| port==exact:", res == exp)
    out.append({"name": name, "site": site, "sig": sig, "args": [str(a) for a in args], "expect": list(exp),
                "kernel": kern.name, "want_tag": want_tag, "tag_hit": hit, "port_equals_exact": res == exp,
                "reachable_from_src": reachable, "tags": tags})


A = kernels.Ruint("1.20.0", "revm")
B = kernels.Ruint("1.21.1", "evm2", True)
Bn = kernels.Ruint("1.21.1", "evm2", False)
Mk = kernels.Monad()
MD = "mulDiv(uint256,uint256,uint256)"
MDU = "mulDivRoundingUp(uint256,uint256,uint256)"

a, b, d = BitVecs("a b d", 256)
# ---- site S-FM-03 (FullMath.sol:35 div(prod0, denominator), prod1 == 0): shapes of the DIV dispatcher.
# reachability: denominator > 0 and a*b < 2^256; b is the 1e6-fee factor of SwapMath L65 (1 <= b <= 1e6).
# b == 1 is inside that bound (fee = 999999) and makes prod0 == a, prod1 == 0 without a 512-bit product term.
reach_fee = And(b == 1, d != 0, a != 0, ULE(a, 1 << 255))
p0 = a
shapes = [
    ("S-FM-03 DIV nx1 (numerator 4 limbs, divisor 1 limb, top limb < divisor)", A, "div_nx1:shift",
     [nlimbs(p0, 4), nlimbs(d, 1), ULT(L(p0, 3), L(d, 0))]),
    ("S-FM-03 DIV nx1 x86 top>=divisor", B, "div_nx1:x86_top_ge", [nlimbs(p0, 3), nlimbs(d, 1), UGE(L(p0, 2), L(d, 0))]),
    ("S-FM-03 DIV nx1 normalised divisor", A, "div_nx1:normalized", [nlimbs(p0, 2), nlimbs(d, 1), Extract(63, 63, L(d, 0)) == 1]),
    ("S-FM-03 DIV nx2 shift", A, "div_nx2:shift", [nlimbs(p0, 4), nlimbs(d, 2), Extract(127, 127, d) == 0]),
    ("S-FM-03 DIV nx2 normalised", A, "div_nx2:normalized", [nlimbs(p0, 4), nlimbs(d, 2), Extract(127, 127, d) == 1]),
    ("S-FM-03 DIV nxm implicit shift (4 by 3)", A, "nxm:shift", [nlimbs(p0, 4), nlimbs(d, 3), Extract(191, 191, d) == 0]),
    ("S-FM-03 DIV nxm no shift (4 by 3)", A, "nxm:noshift", [nlimbs(p0, 4), nlimbs(d, 3), Extract(191, 191, d) == 1]),
    ("S-FM-03 DIV nxm 4 by 4 equal top limbs (q_max path candidates)", A, "nxm:noshift",
     [nlimbs(p0, 4), nlimbs(d, 4), Extract(255, 255, d) == 1, UGE(p0, d)]),
    ("S-FM-03 DIV 1.21.1 n1xn (4 by 3)", B, "n1xn:corrections_0", [nlimbs(p0, 4), nlimbs(d, 3)]),
    ("S-FM-03 DIV 1.21.1 nxn u128 estimate (3 by 3)", B, "nxn:u128_estimate",
     [nlimbs(p0, 3), nlimbs(d, 3), UGE(p0, d), Extract(63, 31, L(d, 2)) != 0]),
    ("S-FM-03 DIV 1.21.1 nxn 3x2 estimate (4 by 4, lz gap >= 32)", B, "nxn:3x2_estimate",
     [nlimbs(p0, 4), nlimbs(d, 4), Extract(62, 62, L(p0, 3)) == 1, Extract(63, 63, L(p0, 3)) == 0, Extract(63, 30, L(d, 3)) == 0]),
    ("S-FM-03 DIV 1.21.1 nxn len 2 falls through to nx2", B, "nxn:len2_fallthrough",
     [nlimbs(p0, 2), nlimbs(d, 2), Extract(63, 63, L(p0, 1)) == 1, Extract(63, 31, L(d, 1)) == 0, UGE(p0, d)]),
    ("S-FM-03 DIV 1.21.1 power-of-two divisor, multi-limb numerator", B, "divrem:B_pow2",
     [nlimbs(p0, 3), d & (d - 1) == 0, UGE(p0, d), UGT(d, 1)]),
    ("S-FM-03 DIV 1.21.1 single-limb numerator", B, "divrem:B_single_limb", [nlimbs(p0, 1), UGE(p0, d)]),
    ("S-FM-03 DIV monad long_div (3 by 1)", Mk, "udivrem:long_div", [nlimbs(p0, 3), nlimbs(d, 1)]),
    ("S-FM-03 DIV monad knuth, divisor top bit set (shift 0)", Mk, "udivrem:knuth_shift0",
     [nlimbs(p0, 4), nlimbs(d, 3), Extract(191, 191, d) == 1]),
    ("S-FM-03 DIV monad knuth q_hat = MAX (u[top] == v[top] after normalisation)", Mk, "knuth:q_hat_max",
     [nlimbs(p0, 4), nlimbs(d, 3), Extract(191, 191, d) == 1, L(p0, 3) == L(d, 2), ULT(L(p0, 2), L(d, 1))]),
]
for name, kern, tagname, cons in shapes:
    if kern is B and tagname not in ("divrem:B_pow2", "divrem:B_single_limb"):
        # ruint 1.21.1 div.rs div_rem_inlined intercepts power-of-two divisors before the dispatcher
        cons = cons + [d & (d - 1) != 0, UGE(p0, d)]
    solve(name, "S-FM-03", kern, tagname, MD, [a, b, d], [reach_fee] + cons, lambda v: [v["a"], v["b"], v["d"]])

# ---- site S-FM-01/04 (FullMath.sol:24/48) MULMOD: ruint 1.21.1 fast paths against each caller's bounds
Lq, A_, B_, amt, sp = BitVecs("Lq A_ B_ amt sp", 256)
spare = And(L(a, 3) != 0, L(b, 3) != 0, L(d, 3) != 0)
callers = {
    "SwapMath L65 (b <= 1e6)": [ULE(b, 10 ** 6)],
    "SwapMath L69/L91 fee (b = feePips <= 1e6)": [ULE(b, 10 ** 6)],
    "SqrtPriceMath getAmount0Delta (a = L<<96 < 2^224, b = B-A < 2^160, d = B < 2^160)": [ULT(a, 1 << 224), ULT(b, 1 << 160), ULT(d, 1 << 160)],
    "SqrtPriceMath getAmount1Delta (a = L < 2^128, b < 2^160, d = 2^96)": [ULT(a, 1 << 128), ULT(b, 1 << 160), d == 1 << 96],
    "SqrtPriceMath nextSqrtPrice amount0 (a = L<<96, b = sqrtP < 2^160)": [ULT(a, 1 << 224), ULT(b, 1 << 160)],
    "SqrtPriceMath nextSqrtPrice amount1 (b = 2^96, d = L < 2^128)": [b == 1 << 96, ULT(d, 1 << 128)],
    "Position fees (b = liquidity < 2^128, d = 2^128)": [ULT(b, 1 << 128), d == 1 << 128],
}
for cname, cons in callers.items():
    solve("S-FM-04 ruint-1.21.1 rem_nxm_spare_limb reachable from " + cname, "S-FM-04", B, "mulmod:B_rem_nxm_spare_limb",
          MD, [a, b, d], [spare] + cons, lambda v: [v["a"], v["b"], v["d"]])
# ---- S-TM-03 (TickMath.sol:104) div(not(0), price): numerator all ones (4 limbs), price in (2^64, 2^128): 2-limb divisor
pr = BitVec("pr", 256)
solve("S-TM-03 shape check: div(2^256-1, price) is a 4-by-2 division for every positive tick", "S-TM-03", A, "div_nx2:shift",
      "divRoundingUp(uint256,uint256)", [pr], [UGT(pr, 1 << 64), ULT(pr, 1 << 128), Extract(127, 127, pr) == 0],
      lambda v: [W256, v["pr"]])

json.dump({"cases": out, "unsat_or_unknown": unsat_notes}, open("../results/z3_cases.json", "w"), indent=1)
print("z3 cases:", len(out), "| tag hit:", sum(1 for c in out if c["tag_hit"]), "| port==exact:",
      sum(1 for c in out if c["port_equals_exact"]), "| unsat/unknown:", len(unsat_notes))
