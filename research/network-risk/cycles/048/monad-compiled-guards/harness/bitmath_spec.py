"""BitMath.mostSignificantBit / leastSignificantBit of this checkout (src/libraries/BitMath.sol:15-22, :34-47) evaluated
with EVM semantics in exact arithmetic against the functions' own NatSpec (index of the most / least significant set
bit).  These two functions hold the only non-literal BYTE sites and four of the six literal-value non-literal shift
sites of the PoolManager runtime, so the tables must be right for the emitter proofs to mean anything.

usage: python3 -I bitmath_spec.py [--negctl]      (--negctl flips one used byte of each table: mismatches expected)
"""
import sys, random, re, os

NEG = "--negctl" in sys.argv
W = (1 << 256) - 1
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "..", "src", "libraries", "BitMath.sol")).read()
consts = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]{20,}", src)]
K = next(c for c in consts if c == 0x8421084210842108cc6318c6db6d54be)
T, M, A, B = [c for c in consts if c != K and c != 0xffffffffffffffffffffffffffffffff]
if NEG:
    T ^= 0x01 << (8 * (31 - 13))          # byte 13 of the msb table (used by 16 <= y <= 31)
    B ^= 0x01 << (8 * (31 - 5))           # byte 5 of the lsb table


def byte(i, x):
    return (x >> (8 * (31 - i))) & 0xff if i < 32 else 0


def msb(x):
    r = int(0xffffffffffffffffffffffffffffffff < x) << 7
    r |= int(0xffffffffffffffff < (x >> r)) << 6
    r |= int(0xffffffff < (x >> r)) << 5
    r |= int(0xffff < (x >> r)) << 4
    r |= int(0xff < (x >> r)) << 3
    s = x >> r
    return r | byte(((K >> s) if s < 256 else 0) & 0x1f, T)


def lsb(x):
    x &= (0 - x) & W
    sh = (((x * M) & W) >> 250) << 2
    r = ((((A << sh) & W) if sh < 256 else 0) >> 252) << 5
    d = x >> r
    return r | byte((0xd76453e0 // d if d else 0) & 0x1f, B)


rnd = random.Random(48)
bad_m = bad_l = n = 0
for b in range(256):
    xs = [1 << b, (1 << (b + 1)) - 1] + [(1 << b) | rnd.getrandbits(b) for _ in range(200) if b]
    for x in xs:
        n += 1
        bad_m += msb(x) != b
    ys = [1 << b] + [((rnd.getrandbits(256) << (b + 1)) | (1 << b)) & W for _ in range(200)]
    for y in ys:
        n += 1
        bad_l += lsb(y) != b
print({"negctl": NEG, "cases": n, "msb_mismatches": bad_m, "lsb_mismatches": bad_l})
