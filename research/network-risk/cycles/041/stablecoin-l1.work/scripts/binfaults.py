"""Planted faults for the binary against lockfile comparison. Each fault edits a copy of the lockfile or of the binary's
read-only data and both methods (binscan.py in Python, binscan_b.sh in shell tools) must report it.
usage: binfaults.py <binary> <Cargo.lock> <workdir> <out.json>"""
import json, os, re, subprocess, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import binscan
def run_a(binp, lockp):
    data = open(binp, "rb").read(); pk = binscan.lock_packages(open(lockp).read()); reg, git = binscan.scan(data); r = binscan.compare(reg, git, pk)
    return bool(r["inBinaryNotInLock"] or r["gitInBinaryNotInLock"] or r["binaryVersionsPerCrateAboveLock"]), r["inBinaryNotInLock"][:3] + r["gitInBinaryNotInLock"][:3] + r["binaryVersionsPerCrateAboveLock"][:3]
def run_b(binp, lockp, wd):
    out = subprocess.run(["sh", os.path.join(HERE, "binscan_b.sh"), binp, lockp, wd], capture_output=True, text=True).stdout
    a = re.search(r"in the file, not in lock: (.*)", out).group(1).strip(); g = re.search(r"; not in lock: (.*)", out).group(1).strip()
    return bool(a or g), (a + " " + g).strip()[:120]
def main(binp, lockp, wd, outp):
    os.makedirs(wd, exist_ok=True); lock = open(lockp).read(); res = []
    def lock_fault(name, fn):
        p = os.path.join(wd, "Cargo.lock.fault"); t = fn(lock); assert t != lock; open(p, "w").write(t)
        a = run_a(binp, p); b = run_b(binp, p, os.path.join(wd, "b")); res.append({"fault": name, "methodA": a[0], "methodB": b[0], "reportedA": a[1], "reportedB": b[1]})
    lock_fault("lockfile pins ruint 1.21.2 in place of 1.21.1", lambda t: t.replace('name = "ruint"\nversion = "1.21.1"', 'name = "ruint"\nversion = "1.21.2"'))
    lock_fault("lockfile pins ruint 1.21.0 (the withdrawn release)", lambda t: t.replace('name = "ruint"\nversion = "1.21.1"', 'name = "ruint"\nversion = "1.21.0"'))
    lock_fault("lockfile has no alloy-primitives package", lambda t: re.sub(r'\[\[package\]\]\nname = "alloy-primitives"\n.*?\n\n', "", t, flags=re.S))
    lock_fault("lockfile pins evm2 at another revision", lambda t: t.replace("7c9f3b6deb23005fc84596ba1b13a6492d942014", "8d0a4c7deb23005fc84596ba1b13a6492d942014"))
    lock_fault("lockfile pins reth at another revision", lambda t: t.replace("5537d6927c14d0be2d3b1505fd305097014233d0", "6648e7038d25e1cf3e4c2616fe416108125344e1"))
    lock_fault("lockfile takes keccak-asm from another registry (source renamed)", lambda t: t.replace('name = "keccak-asm"\nversion = "0.1.9"\nsource = "registry+https://github.com/rust-lang/crates.io-index"', 'name = "keccak-asm"\nversion = "0.1.9"\nsource = "sparse+https://mirror.example/index"'))
    lock_fault("lockfile checksum of ruint swapped for another value", lambda t: t.replace("a0de3fa9b4dac39cc2bd65679bacf9f531899d933605e2963b40c2129cdb55f2", "b0de3fa9b4dac39cc2bd65679bacf9f531899d933605e2963b40c2129cdb55f2"))
    # binary faults: a copy of the binary in which one path string names another version
    data = open(binp, "rb").read()
    def bin_fault(name, old, new):
        assert len(old) == len(new) and old in data; p = os.path.join(wd, "binary.fault"); open(p, "wb").write(data.replace(old, new, 1))
        a = run_a(p, lockp); b = run_b(p, lockp, os.path.join(wd, "b")); os.remove(p); res.append({"fault": name, "methodA": a[0], "methodB": b[0], "reportedA": a[1], "reportedB": b[1]})
    bin_fault("one ruint panic path in the binary names 1.21.0", b"ruint-1.21.1/src/div.rs", b"ruint-1.21.0/src/div.rs")
    bin_fault("one evm2 panic path in the binary names another checkout", b"7c9f3b6/crates/evm2/src/interpreter/memory.rs", b"1a2b3c4/crates/evm2/src/interpreter/memory.rs")
    bin_fault("one alloy-primitives path names 1.7.4", b"alloy-primitives-1.7.3/", b"alloy-primitives-1.7.4/")
    caught = sum(1 for r in res if r["methodA"] and r["methodB"])
    json.dump({"planted": len(res), "caughtByBoth": caught, "rows": res}, open(outp, "w"), indent=1)
    for r in res: print(r["methodA"], r["methodB"], r["fault"], "|", r["reportedA"], "|", r["reportedB"])
    print("planted", len(res), "caught by both", caught)
if __name__ == "__main__": main(*sys.argv[1:5])
