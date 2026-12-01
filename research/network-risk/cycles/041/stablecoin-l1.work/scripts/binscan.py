"""Method A. Crate versions named inside a Tempo release binary (never executed) against Cargo.lock at the tag.
Reads the whole file as bytes, finds cargo registry source paths (.../index.crates.io-<hash>/<name>-<version>/...) and
git checkout paths (.../git/checkouts/<repo>-<hash>/<short rev>/...), and compares the (name, version) and (repo, rev)
sets with the lockfile. Also extracts the build identity strings.
usage: binscan.py <binary> <Cargo.lock> <out.json>"""
import json, re, sys, hashlib
def lock_packages(text):
    out = []
    for blk in text.split("[[package]]")[1:]:
        g = lambda k: (re.search(r'^%s = "([^"]*)"' % k, blk, re.M) or [None, None])[1]
        out.append({"name": g("name"), "version": g("version"), "source": g("source"), "checksum": g("checksum")})
    return out
def scan(data):
    reg = {}; git = {}
    for m in re.finditer(rb"index\.crates\.io-([0-9a-f]{16})/([A-Za-z0-9_\-]+?)-(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.\-+]+)?)/([\x21-\x7e]{1,160}?\.rs)", data):
        k = (m.group(2).decode(), m.group(3).decode()); reg.setdefault(k, set()).add(m.group(4).decode())
    for m in re.finditer(rb"git/checkouts/([A-Za-z0-9_\-]+?)-([0-9a-f]{16})/([0-9a-f]{7})/([\x21-\x7e]{1,160}?\.rs)", data):
        k = (m.group(1).decode(), m.group(3).decode()); git.setdefault(k, set()).add(m.group(4).decode())
    return reg, git
def compare(reg, git, pkgs):
    lock_reg = {(p["name"], p["version"]) for p in pkgs if (p["source"] or "").startswith("registry+")}
    lock_git = {}
    for p in pkgs:
        s = p["source"] or ""
        if s.startswith("git+"):
            repo = s.split("?")[0].split("#")[0].rstrip("/").split("/")[-1].removesuffix(".git"); rev = s.split("#")[-1]
            lock_git.setdefault((repo, rev[:7]), set()).add(p["name"])
    names = {}
    for n, v in lock_reg: names.setdefault(n, set()).add(v)
    res = {"registryCratesInBinary": len(reg), "registryInLock": len(lock_reg), "gitCheckoutsInBinary": sorted("%s@%s" % k for k in git), "gitInLock": sorted("%s@%s" % k for k in lock_git)}
    res["inBinaryNotInLock"] = sorted("%s-%s" % k for k in reg if k not in lock_reg)
    res["gitInBinaryNotInLock"] = sorted("%s@%s" % k for k in git if k not in lock_git)
    seen_names = {}
    for n, v in reg: seen_names.setdefault(n, set()).add(v)
    res["binaryVersionsPerCrateAboveLock"] = sorted(n for n, vs in seen_names.items() if len(vs) > len(names.get(n, ())))
    res["multiVersionInBinary"] = {n: sorted(vs) for n, vs in seen_names.items() if len(vs) > 1}
    res["lockRegistryNotNamedInBinary"] = len(lock_reg - set(reg))
    return res
def main(binp, lockp, outp):
    data = open(binp, "rb").read(); lock = open(lockp).read(); pkgs = lock_packages(lock)
    reg, git = scan(data); res = compare(reg, git, pkgs)
    res["binary"] = binp; res["binarySha256"] = hashlib.sha256(data).hexdigest(); res["lockSha256"] = hashlib.sha256(lock.encode()).hexdigest(); res["lockPackages"] = len(pkgs)
    focus = {}
    for n in ("ruint", "ruint-macro", "alloy-primitives", "keccak-asm", "sha3", "sha3-asm", "tiny-keccak", "alloy-evm", "alloy-rlp", "alloy-trie", "revm", "revm-interpreter"):
        focus[n] = {"binary": sorted(v for (m, v) in reg if m == n), "lock": sorted(p["version"] for p in pkgs if p["name"] == n), "files": sorted(set().union(*[f for (m, v), f in reg.items() if m == n] or [set()]))[:40]}
    res["focus"] = focus
    res["gitFiles"] = {"%s@%s" % k: sorted(v) for k, v in git.items() if k[0] in ("evm2",)}
    res["gitFileCounts"] = {"%s@%s" % k: len(v) for k, v in git.items()}
    ids = set()
    for m in re.finditer(rb"tempo/v\d+\.\d+\.\d+[\x21-\x7e]{0,60}|rustc version [\x20-\x7e]{0,60}|rustc \d+\.\d+\.\d+[\x20-\x7e]{0,40}|c0c9372[0-9a-f]{0,33}|VERGEN_[A-Z_]+|\d+\.\d+\.\d+-c0c9372[\x21-\x7e]{0,30}", data): ids.add(m.group(0).decode(errors="replace"))
    res["identityStrings"] = sorted(ids)[:60]
    res["registryPairs"] = sorted("%s-%s" % k for k in reg)
    json.dump(res, open(outp, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("registryPairs", "gitFiles", "focus")}, indent=1)[:3500]); print(json.dumps(focus)[:1500])
if __name__ == "__main__": main(*sys.argv[1:4])
