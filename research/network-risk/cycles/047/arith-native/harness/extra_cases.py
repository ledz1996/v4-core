"""Constructed and seeded-search operands for branches that in-domain sampling does not reach, plus boundary
operands.  Each record says whether src/ can reach it.  Writes ../results/extra_cases.json
usage: python3 -I extra_cases.py [seed]"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref, kernels
import ruint_port as R
import monad_port as Mo
from gen import word, limb, W

SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 470047
rng = random.Random(SEED)
B = kernels.Ruint("1.21.1", "evm2", True)
Bn = kernels.Ruint("1.21.1", "evm2", False)
A = kernels.Ruint("1.20.0", "revm")
Mk = kernels.Monad()
MD = "mulDiv(uint256,uint256,uint256)"
MDU = "mulDivRoundingUp(uint256,uint256,uint256)"
out = []


def tags_of(kern, sig, args):
    R.TRACE.clear(); Mo.TRACE.clear()
    ref.KERN = kern
    try:
        res = ref.expect(sig, args)
    except AssertionError as e:
        res = ("port-assert", str(e))
    finally:
        ref.KERN = ref.Exact
    return res, set(R.TRACE) | set(Mo.TRACE)


def add(name, site, sig, args, reachable, how, kern=None, want=None):
    exp = ref.expect(sig, args)
    rec = {"name": name, "site": site, "sig": sig, "args": [str(a) for a in args], "expect": list(exp),
           "reachable_from_src": reachable, "how": how}
    preds = {}
    for k in (A, B, Bn, Mk):
        res, tg = tags_of(k, sig, args)
        preds[k.name] = (res == exp)
        if k is kern:
            rec["tag_hit"] = want in tg
            rec["want_tag"] = want
    rec["ports_equal_exact"] = preds
    out.append(rec)


# 1. ruint 1.21.1 mul_mod -> rem_nxm_spare_limb (a, b, modulus all >= 2^192): not reachable from src/ (z3 UNSAT per
#    caller in z3_operands.py); exercised through the probe's mulDiv directly, seeded search for each sub-branch.
want = ["rem_spare:shift", "rem_spare:noshift", "rem_spare:skip", "rem_spare:noskip", "nxm_norm:add_back",
        "nxm_norm:overflow_q_max"]
found = {}
tries = 0
while len(found) < len(want) and tries < 60000:
    tries += 1
    a, b, d = word(rng, 4), word(rng, 4), word(rng, 4)
    if rng.random() < 0.5:      # divisor with small middle limbs: quotient estimate too large -> add back
        top = (rng.getrandbits(64) | (1 << 63)) if rng.random() < 0.5 else (rng.getrandbits(40) | 1)
        d = (top << 192) | (limb(rng) << 128 if rng.random() < 0.3 else 0) | limb(rng) << 64 | limb(rng)
    if rng.random() < 0.3:      # numerator top two limbs equal to divisor top two limbs -> q = MAX
        d = (word(rng, 2) << 128) | (1 << 255) | limb(rng)
        k = (d >> 128)
        a = (1 << 255) | rng.getrandbits(200)
        b = (((k << 384) + rng.getrandbits(380)) // a) & W
    if (a >> 192) == 0 or (b >> 192) == 0 or (d >> 192) == 0:
        continue
    if (a * b) >> 256 >= d:
        continue
    res, tg = tags_of(B, MD, [a, b, d])
    for t in want:
        if t in tg and found.get(t, 0) < 2:
            found[t] = found.get(t, 0) + 1
            add("ruint-1.21.1 mul_mod spare-limb path: " + t, "S-FM-04", MD, [a, b, d], False,
                "seeded search (seed %d) with the instrumented port" % SEED, B, t)
print("spare-limb tags found:", found, "tries", tries)

# 2. ruint 1.21.1 modulus == 2^256-1: lo + hi == 2^256-1 must reduce to 0 (S-FM-01).  Constructed: a*b = k*(2^256-1)
#    with 2^256-1 = (2^128-1)(2^128+1); b = 2^128-1 is the largest uint128 liquidity, a is a fee-growth difference.
for k in (1, 3, 0xFFFF, (1 << 127) - 1):
    add("mulmod(a,b,2^256-1) == 0 with a*b = %d*(2^256-1): fee-growth operands" % k, "S-FM-01", MD,
        [k * ((1 << 128) + 1), (1 << 128) - 1, 1 << 128], True, "constructed", B, "mulmod:B_modulus_max")
# lo + hi carries past 2^256: a*b = (H+1)*2^256 - 1 - r with r < H, b in (H+1, 4H) so that a < 2^256
n_carry = 0
while n_carry < 6:
    H = 1 << rng.randrange(8, 126)
    b = rng.randrange(H + 2, 4 * H)
    a = (((H + 1) << 256) - 1) // b
    p = a * b
    if a > W or (p & W) + (p >> 256) <= W:
        continue
    n_carry += 1
    add("mulmod(a,b,2^256-1) with lo+hi carry: fee-growth operands", "S-FM-01", MD, [a, b, 1 << 128], True,
        "constructed", B, "mulmod:B_modulus_max")
add("mulmod(2^256-1, b, 2^256-1): lo+hi == 2^256-1 (fee growth delta all ones)", "S-FM-01", MD, [W, (1 << 128) - 1, 1 << 128],
    True, "constructed", B, "mulmod:B_modulus_max")

# 3. correction loops of ruint 1.21.1 div_nxn / div_n1xn and the reference knuth add-back with q = MAX, searched over
#    the S-FM-03 shape (prod1 == 0: mulDiv(a, 1, d))
want = ["nxn:corrections_1", "nxn:corrections_2", "n1xn:corrections_1", "n1xn:corrections_2", "nxm:overflow_q_max",
        "nxm:add_back", "knuth:add_back", "knuth:pre_adjust", "knuth:q_hat_max", "div_nx1:B_skip_top"]
found = {}
tries = 0
while tries < 25000:
    tries += 1
    k = rng.randrange(2, 5)
    top = (1 << rng.randrange(0, 64)) | rng.getrandbits(rng.randrange(1, 64))
    top &= (1 << 64) - 1
    d = (top << (64 * (k - 1))) | (limb(rng) << (64 * (k - 2))) | (limb(rng) if k > 2 else 0)
    q = rng.choice([1, 2, 3, (1 << 64) - 1, (1 << 64) - 2, rng.getrandbits(rng.randrange(1, 64 * (5 - k) + 1)) | 1])
    a = ((q + 1) * (d >> (64 * (k - 2)) << (64 * (k - 2))) - rng.randrange(1, 1 << rng.randrange(1, 64))) & W
    if d == 0 or a == 0:
        continue
    for kern in (B, Bn, A, Mk):
        res, tg = tags_of(kern, MD, [a, 1, d])
        for t in want:
            if t in tg and found.get((kern.name, t), 0) < 1:
                found[(kern.name, t)] = 1
                add("%s %s at FullMath L35 shape" % (kern.name, t), "S-FM-03", MD, [a, 1, d], True,
                    "seeded search (seed %d) with the instrumented port; b = 1 is fee = 999999" % SEED, kern, t)
    if tries % 5000 == 0 and len(found) >= 22:
        break
print("correction tags found:", sorted(found), "tries", tries)

# 4. boundaries of the tick math (S-TM-01..08): every single-bit tick, both signs, extremes; price boundaries
for i in range(20):
    for sgn in (1, -1):
        t = sgn * (1 << i)
        if abs(t) <= 887272:
            add("getSqrtPriceAtTick single multiplier bit %d sign %d" % (i, sgn), "S-TM-02", "getSqrtPriceAtTick(int24)", [t], True, "boundary")
for t in (887272, -887272, 887271, -887271, 887273, -887273, 0, 524287, -524288, 0x7FFFFF, -0x800000):
    add("getSqrtPriceAtTick boundary %d" % t, "S-TM-01", "getSqrtPriceAtTick(int24)", [t], True, "boundary")
for p in (4295128739, 4295128738, 4295128740, 1461446703485210103287273052203988822378723970342,
          1461446703485210103287273052203988822378723970341, 1 << 96, (1 << 96) - 1, (1 << 96) + 1, (1 << 160) - 1, 0, 1):
    add("getTickAtSqrtPrice boundary", "S-TM-05", "getTickAtSqrtPrice(uint160)", [p], True, "boundary")
for t, s in ((-887272, 1), (-887272, 32767), (887272, 32767), (-1, 2), (-1, 1), (-60, 60), (-61, 60), (0, 1), (-8388608, 1), (8388607, 32767), (-8388608, 32767), (5, 0), (-5, 0)):
    add("compress boundary", "S-TB-01", "compress(int24,int24)", [t, s], abs(t) <= 887272 and s > 0, "boundary")
for s in (1, 2, 3, 32767, 32766, 16384, 887272 % 32768):
    add("tickSpacingToMaxLiquidityPerTick", "S-POOL-11", "tickSpacingToMaxLiquidityPerTick(int24)", [s], True, "boundary")
json.dump({"seed": SEED, "cases": out}, open("../results/extra_cases.json", "w"), indent=1)
bad = [c for c in out if not all(c["ports_equal_exact"].values())]
print("extra cases", len(out), "| port != exact:", len(bad), "| wanted tag not hit:", sum(1 for c in out if c.get("tag_hit") is False))
for c in bad[:5]:
    print("  PORT DIVERGENCE", json.dumps(c)[:500])
