# Byte-regex scan of a binary for cargo registry paths and git checkout paths; compares with Cargo.lock.
import re, sys, json, collections
binp, lockp = sys.argv[1], sys.argv[2]
b = open(binp, 'rb').read()
t = open(lockp).read()
lock = collections.defaultdict(set)
for n, v, s in re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"(?:\nsource = "([^"]+)")?', t):
    lock[n].add(v)
reg = collections.Counter()
for m in re.finditer(rb'/(?:registry/src|index\.crates\.io)[^/\x00]*/([A-Za-z0-9_\-]+?)-(\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)/', b):
    reg[(m.group(1).decode(), m.group(2).decode())] += 1
git = collections.Counter()
for m in re.finditer(rb'/git/checkouts/([A-Za-z0-9_\-]+)/([0-9a-f]{7,40})/', b):
    git[(m.group(1).decode(), m.group(2).decode())] += 1
out = {"binary": binp, "registryPairs": len(reg), "mismatch": [], "focus": {}, "git": {f"{k[0]}@{k[1]}": c for k, c in git.items()}}
for (n, v), c in sorted(reg.items()):
    if v not in lock.get(n, set()):
        out["mismatch"].append([n, v, sorted(lock.get(n, []))])
    if n in ("ruint", "alloy-primitives") or n.startswith("revm"):
        out["focus"][f"{n}-{v}"] = c
# any other ruint version mentioned anywhere
out["ruintAny"] = sorted(set(x.decode() for x in re.findall(rb'ruint-(\d+\.\d+\.\d+)', b)))
out["evm2Any"] = sorted(set(x.decode() for x in re.findall(rb'evm2[-a-z]*/src', b)))[:20]
out["evm2Rev"] = sorted(set(x.decode() for x in re.findall(rb'evm2[^\x00]{0,40}?([0-9a-f]{7})/', b)))
out["tempoVersion"] = sorted(set(x.decode() for x in re.findall(rb'tempo/v\d+\.\d+\.\d+-[0-9a-f]{7}', b)))
print(json.dumps(out, indent=1))
