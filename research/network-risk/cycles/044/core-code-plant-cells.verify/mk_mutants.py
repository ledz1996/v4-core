"""Verifier mutants of cycle 44. Each mutant tree is a copy of tree/ with one edit in src/PoolManager.sol.
Usage: python3 -I mk_mutants.py   (run from the .verify directory)"""
import os, shutil, json
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "tree")
M = {
 "m112": ("src/PoolManager.sol:112 removed (the CurrencyNotSettled check)",
          "        if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();\n", ""),
 "m113": ("src/PoolManager.sol:113 removed (Lock.lock())",
          "        Lock.lock();\n    }\n\n    /// @inheritdoc IPoolManager\n    function initialize", "    }\n\n    /// @inheritdoc IPoolManager\n    function initialize"),
 "m361": ("src/PoolManager.sol:361 removed (CurrencyReserves.resetCurrency() after an ERC-20 settle)",
          "            paid = reservesNow - reservesBefore;\n            CurrencyReserves.resetCurrency();\n", "            paid = reservesNow - reservesBefore;\n"),
 "m360u": ("src/PoolManager.sol:360 subtraction made unchecked",
          "            paid = reservesNow - reservesBefore;\n", "            unchecked { paid = reservesNow - reservesBefore; }\n"),
 "m360i": ("src/PoolManager.sol:360 subtraction inverted (reservesBefore - reservesNow)",
          "            paid = reservesNow - reservesBefore;\n", "            paid = reservesBefore - reservesNow;\n"),
 "m360s": ("src/PoolManager.sol:360 a fallen balance pays zero instead of reverting",
          "            paid = reservesNow - reservesBefore;\n", "            paid = reservesNow > reservesBefore ? reservesNow - reservesBefore : 0;\n"),
 "m358": ("src/PoolManager.sol:358 synced reserves read as zero",
          "            uint256 reservesBefore = CurrencyReserves.getSyncedReserves();\n", "            uint256 reservesBefore = 0;\n"),
 "m286": ("src/PoolManager.sol:285-286 sync stores the currency with a zero balance",
          "            uint256 balance = currency.balanceOfSelf();\n", "            uint256 balance = 0;\n"),
 "m356": ("src/PoolManager.sol:356 removed (the NonzeroNativeValue guard; not a line of either cell, used to locate the protection)",
          "            if (msg.value > 0) NonzeroNativeValue.selector.revertWith();\n", ""),
}
out = {}
for name, (desc, old, new) in M.items():
    d = os.path.join(HERE, "mut", name)
    if os.path.exists(d): shutil.rmtree(d)
    os.makedirs(d)
    for sub in ("src", "test", "vtest"):
        shutil.copytree(os.path.join(BASE, sub), os.path.join(d, sub))
    for f in ("foundry.toml", "remappings.txt"):
        shutil.copy(os.path.join(BASE, f), os.path.join(d, f))
    os.symlink("/home/user/v4-core/lib", os.path.join(d, "lib"))
    p = os.path.join(d, "src/PoolManager.sol")
    s = open(p).read()
    assert s.count(old) == 1, (name, s.count(old))
    open(p, "w").write(s.replace(old, new))
    out[name] = desc
json.dump(out, open(os.path.join(HERE, "mutants.json"), "w"), indent=1)
print("\n".join(f"{k}: {v}" for k, v in out.items()))
