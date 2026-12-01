import sys, collections
vec, exp, got = sys.argv[1:4]
bad = collections.Counter(); tot = collections.Counter(); ex = []
for v, e, g in zip(open(vec), open(exp), open(got)):
    tag = v.split()[4]; op = v.split()[0]; e = e.strip(); g = g.split()
    tot[op] += 1
    for name, w in zip(("r18", "r19", "r20"), g):
        if int(w, 16) != int(e, 16):
            bad[(name, op, tag)] += 1
            if len(ex) < 10: ex.append((name, v.strip(), e, w))
print("lines", sum(tot.values()), dict(tot)); print("mismatches", dict(bad)); [print(x) for x in ex]
