"""Build the untouched baseline tree and the mutated private trees of cycle 43.
Each mutant changes exactly one place of src/PoolManager.sol. out/ and cache/ of the same mutant of cycle 42 are
copied in as a compile cache when present (forge recompiles whatever no longer matches).
Usage: python3 mk_mutants.py   (run from the work directory)"""
import os, shutil, subprocess, json
REPO = "/home/user/v4-core"
HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(REPO, "research/network-risk/cycles/042/core-code-plant-cells.work")
M = {
 "base": (None, "untouched copy", None, None),
 "m112": ("src/PoolManager.sol:112", "delete the CurrencyNotSettled check",
          "        if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();\n", "        // cycle043 mutant: line 112 removed\n"),
 "m112inv": ("src/PoolManager.sol:112", "invert the condition of the CurrencyNotSettled check (revert when the count is zero)",
          "        if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();\n", "        if (NonzeroDeltaCount.read() == 0) CurrencyNotSettled.selector.revertWith();\n"),
 "m113": ("src/PoolManager.sol:113", "delete Lock.lock()",
          "        Lock.lock();\n    }\n\n    /// @inheritdoc IPoolManager\n    function initialize", "        // cycle043 mutant: line 113 removed\n    }\n\n    /// @inheritdoc IPoolManager\n    function initialize"),
 "m361": ("src/PoolManager.sol:361", "delete resetCurrency() after an ERC-20 settle",
          "            paid = reservesNow - reservesBefore;\n            CurrencyReserves.resetCurrency();\n", "            paid = reservesNow - reservesBefore;\n            // cycle043 mutant: line 361 removed\n"),
 "m360u": ("src/PoolManager.sol:360", "make the subtraction unchecked",
          "            paid = reservesNow - reservesBefore;\n", "            unchecked { paid = reservesNow - reservesBefore; }\n"),
 "m360i": ("src/PoolManager.sol:360", "invert the subtraction",
          "            paid = reservesNow - reservesBefore;\n", "            paid = reservesBefore - reservesNow;\n"),
 "m358": ("src/PoolManager.sol:358", "reservesBefore is 0 instead of the synced reserves",
          "            uint256 reservesBefore = CurrencyReserves.getSyncedReserves();\n", "            uint256 reservesBefore = 0;\n"),
 "m359": ("src/PoolManager.sol:359", "reservesNow is the synced reserves instead of the balance",
          "            uint256 reservesNow = currency.balanceOfSelf();\n", "            uint256 reservesNow = CurrencyReserves.getSyncedReserves();\n"),
 "m285": ("src/PoolManager.sol:285-286", "sync stores 0 instead of the balance",
          "            uint256 balance = currency.balanceOfSelf();\n            CurrencyReserves.syncCurrencyAndReserves(currency, balance);\n",
          "            uint256 balance = 0;\n            CurrencyReserves.syncCurrencyAndReserves(currency, balance);\n"),
}
out = {}
for name, (line, what, old, new) in M.items():
    t = os.path.join(HERE, "tree-" + name)
    if os.path.exists(t): shutil.rmtree(t)
    os.makedirs(t)
    for d in ("src", "test"): shutil.copytree(os.path.join(REPO, d), os.path.join(t, d))
    for f in ("foundry.toml", "remappings.txt"): shutil.copy(os.path.join(REPO, f), t)
    os.symlink(os.path.join(REPO, "lib"), os.path.join(t, "lib"))
    p = os.path.join(t, "src/PoolManager.sol")
    if old is not None:
        s = open(p).read()
        assert s.count(old) == 1, (name, s.count(old))
        open(p, "w").write(s.replace(old, new))
    d = subprocess.run(["diff", "-r", os.path.join(REPO, "src"), os.path.join(t, "src")], capture_output=True, text=True).stdout
    dt = subprocess.run(["diff", "-rq", os.path.join(REPO, "test"), os.path.join(t, "test")], capture_output=True, text=True).stdout
    assert dt == "", dt
    seed = os.path.join(OLD, "tree-" + name)
    seeded = False
    if os.path.isdir(os.path.join(seed, "out")) and os.path.isdir(os.path.join(seed, "cache")):
        subprocess.run(["cp", "-a", os.path.join(seed, "out"), os.path.join(seed, "cache"), t], check=True); seeded = True
    out[name] = {"line": line, "mutation": what, "diffAgainstRepoSrc": d, "compileCacheSeededFromCycle42": seeded}
json.dump(out, open(os.path.join(HERE, "mutants.json"), "w"), indent=1)
for k, v in out.items(): print(k, v["line"], v["mutation"], v["compileCacheSeededFromCycle42"]); print(v["diffAgainstRepoSrc"])
