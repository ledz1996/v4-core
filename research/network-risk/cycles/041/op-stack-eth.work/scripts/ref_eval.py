"""Expected words for a vector file, with Python integers (EVM semantics from the Yellow Paper / execution specification). Usage: ref_eval.py <vectors.txt> <out.txt>"""
import sys
W = 1 << 256; M = W - 1
def sg(x): return x - W if x >> 255 else x
def ev(op, a, b=0, c=0):
    if op == "ADD": return (a + b) % W
    if op == "MUL": return a * b % W
    if op == "SUB": return (a - b) % W
    if op == "DIV": return a // b if b else 0
    if op == "MOD": return a % b if b else 0
    if op == "SDIV":
        if b == 0: return 0
        x, y = sg(a), sg(b); q = abs(x) // abs(y); return (q if (x < 0) == (y < 0) else -q) % W
    if op == "SMOD":
        if b == 0: return 0
        x, y = sg(a), sg(b); r = abs(x) % abs(y); return (r if x >= 0 else -r) % W
    if op == "ADDMOD": return (a + b) % c if c else 0
    if op == "MULMOD": return (a * b) % c if c else 0
    if op == "EXP": return pow(a, b, W)
    if op == "SIGNEXTEND":
        if a >= 31: return b
        t = 8 * a + 7; m = (1 << t) - 1; return (b | (M ^ m)) if (b >> t) & 1 else b & m
    if op == "LT": return int(a < b)
    if op == "GT": return int(a > b)
    if op == "SLT": return int(sg(a) < sg(b))
    if op == "SGT": return int(sg(a) > sg(b))
    if op == "EQ": return int(a == b)
    if op == "ISZERO": return int(a == 0)
    if op == "BYTE": return (b >> (8 * (31 - a))) & 0xff if a < 32 else 0
    if op == "SHL": return (b << a) % W if a < 256 else 0
    if op == "SHR": return b >> a if a < 256 else 0
    if op == "SAR": return (sg(b) >> a) % W if a < 256 else (M if b >> 255 else 0)
    raise ValueError(op)
if __name__ == "__main__":
    with open(sys.argv[2], "w") as o:
        for line in open(sys.argv[1]):
            f = line.split()
            if f: o.write(format(ev(f[0], *[int(x, 16) for x in f[1:]]), "064x") + "\n")
