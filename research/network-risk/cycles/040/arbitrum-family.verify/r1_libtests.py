"""The integer library's own test operands (holiman/uint256 v1.3.2 shared_test.go: unTestCases,
binTestCases, ternTestCases) run through the shipped handlers. Expected words come from the same
Python reference as r1_vec.py. usage: r1_libtests.py <shared_test.go> <vectors> <expected>"""
import re, sys, importlib.util, itertools
src = open(sys.argv[1]).read()
def block(name):
    i = src.index(name + " = "); j = src.index("\n\t}\n", i)
    return src[i:j]
def val(s):
    s = s.strip().strip('"')
    return int(s, 16) if s.lower().startswith("0x") else int(s)
un = [val(x) for x in re.findall(r'"([^"]+)"', block("unTestCases"))]
bi = [tuple(val(x) for x in m) for m in re.findall(r'\{\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\}', block("binTestCases"))]
te = [tuple(val(x) for x in m) for m in re.findall(r'\{\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\}', block("ternTestCases"))]
W = 1 << 256
# reference: reuse the definitions of r1_vec.py without running its generator
code = open("r1_vec.py").read().split("L64 = (1 << 64) - 1")[0].replace("seed = int(sys.argv[1]); R = random.Random(seed)", "")
ns = {}; exec(code, ns); ref = ns["ref"]
out = []
BIN = ["ADD", "SUB", "MUL", "DIV", "SDIV", "MOD", "SMOD", "EXP", "SIGNEXTEND", "BYTE", "LT", "GT", "SLT", "SGT", "EQ", "AND", "OR", "XOR", "SHL", "SHR", "SAR"]
for a, b in bi:
    for x, y in ((a, b), (b, a)):
        for op in BIN: out.append(("O", op, (x % W, y % W)))
for a, b, c in te:
    for x, y, z in set(itertools.permutations((a % W, b % W, c % W))):
        out.append(("O", "MULMOD", (x, y, z))); out.append(("O", "ADDMOD", (x, y, z))); out.append(("L", "MULMODD", (x, y, z)))
for a in un:
    out.append(("O", "ISZERO", (a % W,))); out.append(("O", "NOT", (a % W,)))
    for b in un[:12]:
        for c in un:
            out.append(("O", "MULMOD", (a % W, b % W, c % W)))
with open(sys.argv[2], "w") as fv, open(sys.argv[3], "w") as fe:
    for mode, op, ops in out:
        fv.write(mode + " " + op + " " + " ".join("%x" % o for o in ops) + "\n"); fe.write("%x\n" % ref(op, *ops))
print(len(un), "unary,", len(bi), "binary,", len(te), "ternary operand sets;", len(out), "vectors")
