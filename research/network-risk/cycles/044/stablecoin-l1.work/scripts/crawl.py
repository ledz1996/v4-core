#!/usr/bin/env python3
# Crawl Rust module trees of arc-node crates from raw.githubusercontent.com at a pinned commit.
# usage: crawl.py COMMIT OUTDIR crate1 crate2 ...
import sys, os, re, subprocess
commit, out = sys.argv[1], sys.argv[2]
base = f"https://raw.githubusercontent.com/circlefin/arc-node/{commit}/"
def fetch(path):
    dst = os.path.join(out, path)
    if os.path.exists(dst): return open(dst, errors='replace').read()
    r = subprocess.run(["curl","-sS","-m","60","-w","%{http_code}","-o",dst+".tmp","--create-dirs",base+path],capture_output=True,text=True)
    if r.stdout.strip()!="200":
        if os.path.exists(dst+".tmp"): os.remove(dst+".tmp")
        return None
    os.rename(dst+".tmp", dst)
    return open(dst, errors='replace').read()
modre = re.compile(r'^\s*(?:pub(?:\([a-z]+\))?\s+)?mod\s+([A-Za-z0-9_]+)\s*;', re.M)
def walk(path, moddir):
    src = fetch(path)
    if src is None: return False
    print("ok", path)
    for m in modre.findall(src):
        if not walk(f"{moddir}/{m}.rs", f"{moddir}/{m}"):
            if not walk(f"{moddir}/{m}/mod.rs", f"{moddir}/{m}"):
                print("MISSING", moddir, m)
    return True
for c in sys.argv[3:]:
    fetch(f"{c}/Cargo.toml")
    for root in ("lib.rs","main.rs"):
        walk(f"{c}/src/{root}", f"{c}/src")
