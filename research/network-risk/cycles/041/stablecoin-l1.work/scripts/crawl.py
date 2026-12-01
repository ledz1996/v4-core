"""Crawl the Rust module tree of chosen crates of tempoxyz/tempo at a tag through raw.githubusercontent.com (no clone, no
API): start at src/lib.rs or src/main.rs, follow `mod name;` declarations (also inside #[path] free code), save files.
usage: crawl.py <tag> <outdir> <crate dir> [...]"""
import os, re, sys, urllib.request, ssl, concurrent.futures as cf
ctx = ssl.create_default_context()
def get(tag, path):
    u = "https://raw.githubusercontent.com/tempoxyz/tempo/%s/%s" % (tag.replace("/", "%2F"), path)
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": "curl/8"}), timeout=40, context=ctx) as r: return r.read().decode("utf-8", "replace")
    except Exception as e: return None
MOD = re.compile(r"^\s*(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_][A-Za-z0-9_]*)\s*;", re.M)
def crawl(tag, out, crate):
    todo = []; seen = set(); n = 0
    for root in ("src/lib.rs", "src/main.rs"):
        t = get(tag, crate + "/" + root)
        if t is not None: todo.append((crate + "/" + root, t, crate + "/src"))
    while todo:
        path, text, moddir = todo.pop()
        if path in seen: continue
        seen.add(path); n += 1
        p = os.path.join(out, path); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(text)
        base = os.path.basename(path)
        d = moddir if base in ("lib.rs", "main.rs", "mod.rs") else os.path.join(os.path.dirname(path), base[:-3])
        for name in set(MOD.findall(text)):
            a = d + "/" + name + ".rs"; b = d + "/" + name + "/mod.rs"
            t = get(tag, a)
            if t is not None: todo.append((a, t, None)); continue
            t = get(tag, b)
            if t is not None: todo.append((b, t, d + "/" + name))
    return crate, n
if __name__ == "__main__":
    tag, out = sys.argv[1], sys.argv[2]
    with cf.ThreadPoolExecutor(8) as ex:
        for crate, n in ex.map(lambda c: crawl(tag, out, c), sys.argv[3:]): print(crate, n, flush=True)
