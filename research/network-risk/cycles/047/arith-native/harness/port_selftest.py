"""Check the python ports of the integer kernels against python exact integers on structured operands and list
which implementation branches (tags) were exercised.  Not a statement about src/: this validates the ports and
finds branch representatives.   usage: python3 -I port_selftest.py [N] [seed]"""
import sys, os, random, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ruint_port as R
import monad_port as Mo
from gen import word, limb, W

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 4747
rng = random.Random(SEED)
bad = []
tags = {}


def note(kern, before):
    pass


def chk(name, got, want, args):
    if got != want:
        bad.append((name, [hex(a) for a in args], hex(got), hex(want)))


for it in range(N):
    a, b, m = word(rng), word(rng), word(rng)
    if rng.random() < 0.3:      # near-equal numerators and divisors, same limb count
        k = rng.randrange(1, 5)
        b = word(rng, k) or 1
        a = (b * rng.randrange(1, 1 << rng.randrange(1, 70)) + rng.randrange(0, b)) & W
    if rng.random() < 0.2:      # quotient-estimate stress: divisor with tiny middle limbs
        k = rng.randrange(3, 5)
        top = (1 << rng.randrange(1, 64)) | rng.getrandbits(8)
        b = (top << (64 * (k - 1))) | limb(rng)
        q = rng.getrandbits(rng.randrange(1, 64 * (5 - k) + 1)) or 1
        a = ((q + 1) * (top << (64 * (k - 1))) + rng.randrange(0, max(1, limb(rng)))) & W
    for ver, gen in (("1.20.0", "A"), ("1.21.1", "B")):
        for x86 in ((True, False) if gen == "B" else (True,)):
            R.TRACE.clear()
            if b:
                q, r = R.div_rem(a, b, gen, x86)
                chk("ruint %s x86=%s div_rem" % (ver, x86), (q << 256) | r, ((a // b) << 256) | (a % b), (a, b))
            tags.setdefault(("ruint", gen, x86, "div"), set()).update(R.TRACE)
            R.TRACE.clear()
            chk("ruint %s x86=%s mul_mod" % (ver, x86), R.mul_mod(a, b, m, gen, x86), (a * b) % m if m else 0, (a, b, m))
            tags.setdefault(("ruint", gen, x86, "mulmod"), set()).update(R.TRACE)
    chk("ruint wrapping_mul", R.from_limbs(R.wrapping_mul(R.to_limbs(a), R.to_limbs(b))), (a * b) & W, (a, b))
    Mo.TRACE.clear()
    if b:
        chk("monad udiv", Mo.udiv(a, b), a // b, (a, b))
        chk("monad umod", Mo.umod(a, b), a % b, (a, b))
    tags.setdefault(("monad", "div"), set()).update(Mo.TRACE)
    Mo.TRACE.clear()
    chk("monad mulmod", Mo.mulmod(a, b, m), (a * b) % m if m else 0, (a, b, m))
    tags.setdefault(("monad", "mulmod"), set()).update(Mo.TRACE)
    chk("monad truncating_mul<4,4,4>", Mo.from_words(Mo.truncating_mul(4, Mo.to_words(a), Mo.to_words(b))), (a * b) & W, (a, b))
    chk("monad truncating_mul<8,4,4>", Mo.from_words(Mo.truncating_mul(8, Mo.to_words(a), Mo.to_words(b))), a * b, (a, b))
    chk("monad runtime_mul asm", Mo.runtime_mul(a, b), (a * b) & W, (a, b))
    chk("monad runtime_mul_192 asm", Mo.runtime_mul_192(a, b), (a * b) & ((1 << 192) - 1), (a, b))

print("cases", N, "seed", SEED, "mismatches", len(bad))
for x in bad[:10]:
    print("  MISMATCH", x)
for k in sorted(tags, key=str):
    print(k, sorted(tags[k]))
json.dump({"cases": N, "seed": SEED, "mismatches": bad[:50], "tags": {str(k): sorted(v) for k, v in tags.items()}},
          open("../results/port_selftest.json", "w"), indent=1)
