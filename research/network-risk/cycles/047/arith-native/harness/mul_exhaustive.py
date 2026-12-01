"""Branch-free multiplication kernels: exhaustive check over all limb patterns from a small extreme set, plus seeded
random operands, against python exact integers.
  monad math.S monad_vm_runtime_mul (no alias / result==left / result==right / all equal), monad_vm_runtime_mul_192
  monad intrinsics.hpp truncating_mul<4,4,4> and <8,4,4> (product fed to mulmod)
  ruint algorithms/mul.rs addmul_n_small (wrapping_mul), addmul (8-limb product of mul_mod), 1.21.1 Product::new
usage: python3 -I mul_exhaustive.py [random_cases] [seed] [--plant]"""
import sys, os, json, itertools, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monad_port as Mo
import ruint_port as R

PLANT = "--plant" in sys.argv
av = [a for a in sys.argv[1:] if not a.startswith("--")]
NR = int(av[0]) if len(av) > 0 else 20000
SEED = int(av[1]) if len(av) > 1 else 4747
S = [0, 1, 1 << 63, (1 << 64) - 1, 0xFFFFFFFF00000001]
W = (1 << 256) - 1
if PLANT:   # negative control: drop the carry of one adc in the hand-written multiplier
    i = Mo.MUL_ASM.index("    adc     r13, r10")
    Mo.MUL_ASM[i] = "    add     r13, r10"
bad = {}
n = 0
t0 = time.time()


def chk(name, got, want, a, b):
    if got != want:
        bad.setdefault(name, []).append((hex(a), hex(b)))


def one(a, b, full):
    al, bl = Mo.to_words(a), Mo.to_words(b)
    p = a * b
    chk("monad runtime_mul", Mo.runtime_mul(a, b), p & W, a, b)
    chk("monad runtime_mul result==left", Mo.runtime_mul(a, b, "left"), p & W, a, b)
    chk("monad runtime_mul result==right", Mo.runtime_mul(a, b, "right"), p & W, a, b)
    if a == b:
        chk("monad runtime_mul all aliased", Mo.runtime_mul(a, a, "both"), p & W, a, b)
    chk("monad runtime_mul_192", Mo.runtime_mul_192(a, b), p & ((1 << 192) - 1), a, b)
    if full:
        chk("monad truncating_mul<8,4,4>", Mo.from_words(Mo.truncating_mul(8, al, bl)), p, a, b)
        chk("monad truncating_mul<4,4,4>", Mo.from_words(Mo.truncating_mul(4, al, bl)), p & W, a, b)
        chk("ruint addmul_n_small", R.from_limbs(R.addmul_n_small(al, bl)), p & W, a, b)
        prod = [0] * 8
        R.addmul(prod, al, bl)
        chk("ruint addmul (8 limbs)", R.from_limbs(prod), p, a, b)
        prod = [0] * 9
        for j in range(4):
            prod[j + 4] = R.addmul_nx1(prod, j, 4, al, bl[j])
        chk("ruint 1.21.1 Product::new", R.from_limbs(prod), p, a, b)


for la in itertools.product(S, repeat=4):
    a = Mo.from_words(list(la))
    for lb in itertools.product(S, repeat=4):
        b = Mo.from_words(list(lb))
        one(a, b, True)
        n += 1
rng = random.Random(SEED)
for _ in range(NR):
    a, b = rng.getrandbits(256), rng.getrandbits(256)
    if rng.random() < 0.2:
        b = a
    one(a, b, True)
    n += 1
print("cases", n, "(exhaustive limb patterns %d + random %d, seed %d)" % (len(S) ** 8, NR, SEED), "plant" if PLANT else "",
      "mismatching kernels:", {k: len(v) for k, v in bad.items()}, "%.0fs" % (time.time() - t0))
json.dump({"cases": n, "limb_set": [hex(x) for x in S], "random": NR, "seed": SEED, "plant": PLANT,
           "mismatches": {k: {"count": len(v), "first": v[0]} for k, v in bad.items()}},
          open("../results/mul_exhaustive%s.json" % ("_plant" if PLANT else ""), "w"), indent=1)
