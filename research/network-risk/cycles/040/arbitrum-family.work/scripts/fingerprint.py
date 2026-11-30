"""Source fingerprint: every Go function of the given path prefix in out/<tag>.gofuncs.tsv has a start line recorded by
the compiler. Check that the source file fetched at a candidate commit has, on exactly that line, the declaration of a
function with that name (or a func literal for closures). Usage: fingerprint.py <gofuncs.tsv> <path prefix in binary> <local dir> <out.json>"""
import sys, os, re, json, hashlib
tsv, prefix, local, outp = sys.argv[1:5]
rows = [l.rstrip("\n").split("\t") for l in open(tsv)]
res = {"prefix": prefix, "local": local, "files": {}, "checked": 0, "match": 0, "mismatch": [], "missingFile": []}
src = {}
for idx, pc, sl, fn, name in rows:
    if not fn.startswith(prefix): continue
    rel = fn[len(prefix):]; p = os.path.join(local, rel)
    if rel not in src:
        if not os.path.exists(p): res["missingFile"].append(rel); src[rel] = None
        else:
            b = open(p, "rb").read(); src[rel] = b.decode("utf8", "replace").split("\n"); res["files"][rel] = hashlib.sha256(b).hexdigest()
    if src[rel] is None: continue
    line = src[rel][int(sl) - 1] if 0 < int(sl) <= len(src[rel]) else ""
    short = name.split(".")[-1]
    short = re.sub(r"\[.*\]$", "", short)
    if re.fullmatch(r"(func\d+|\d+|gowrap\d+|deferwrap\d+)", short) or "-fm" in short or "func" in short and re.search(r"func\d", short): ok = "func" in line or "go " in line or "defer " in line
    else: ok = bool(re.match(r"\s*func\b", line)) and re.search(r"\b" + re.escape(short) + r"\s*[\(\[]", line) is not None
    res["checked"] += 1
    if ok: res["match"] += 1
    else: res["mismatch"].append({"function": name, "file": rel, "startLine": int(sl), "sourceLine": line.strip()[:120]})
json.dump(res, open(outp, "w"), indent=1)
print({k: (v if not isinstance(v, (list, dict)) else len(v)) for k, v in res.items()})
for m in res["mismatch"][:6]: print("  ", m)
