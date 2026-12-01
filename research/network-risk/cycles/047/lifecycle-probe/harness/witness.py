#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe: reads a forge -vvvv trace written by test_G_traceWitness and prints, for each
PoolManager frame named on the command line, the results of its direct external calls and its own result.
Usage: python3 -I witness.py <trace.txt> <PoolManager function name>"""
import re, sys
L = open(sys.argv[1], errors="replace").read().split("\n")
fn = sys.argv[2]

def depth(l):
    return len(re.match(r"^[ │├└─]*", l).group(0))

def txt(l):
    return l.strip(" │├└─")

for i, l in enumerate(L):
    if ("PoolManager::%s(" % fn) not in l or "attempt" in l:
        continue
    d = depth(l)
    kids, res, cur = [], None, None
    for j in range(i + 1, len(L)):
        dj = depth(L[j])
        t = txt(L[j])
        if dj == d + 4 and t.startswith("←"):
            res = t[:40]
            break
        if dj == d + 4 and t.startswith("["):
            cur = re.sub(r"\(.*", "", t)[:60]
        if dj == d + 8 and t.startswith("←") and cur:
            kids.append("%s -> %s" % (cur, t[2:28].strip()))
            cur = None
        if dj <= d and not t.startswith("←"):
            break
    print("%-34s calls: %-90s frame: %s" % (re.sub(r"\(.*", "", txt(l))[:34], "; ".join(kids)[:90], res))
