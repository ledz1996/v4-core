#!/usr/bin/env python3
"""Plant one fault at a time in the mutant tree (tree_mut), rebuild, run the campaign, record which invariant fires.
Usage: python3 -I mutants.py <work_dir> [mutant ids...]"""
import os, re, shutil, subprocess, sys, json, time

WORK = sys.argv[1]
ONLY = sys.argv[2:]
ORIG = "/home/user/v4-core/src"
MT = os.path.join(WORK, "tree_mut")

MUTANTS = {
    "M01_no_currency_not_settled": ("PoolManager.sol",
        "if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();", ""),
    "M02_no_lock_close": ("PoolManager.sol",
        "        Lock.lock();\n    }", "    }"),
    "M03_settle_ignores_synced_reserves": ("PoolManager.sol",
        "paid = reservesNow - reservesBefore;", "paid = reservesNow; reservesBefore;"),
    "M04_sqrtpricemath_amount0_roundup_flipped": ("libraries/SqrtPriceMath.sol",
        "? UnsafeMath.divRoundingUp(FullMath.mulDivRoundingUp(numerator1, numerator2, sqrtPriceBX96), sqrtPriceAX96)",
        "? FullMath.mulDiv(numerator1, numerator2, sqrtPriceBX96) / sqrtPriceAX96"),
    "M05_burn_skips_allowance": ("ERC6909Claims.sol",
        "if (from != sender && !isOperator[from][sender]) {", "if (false && from != sender && !isOperator[from][sender]) {"),
    "M06_mint_drops_toInt128_cap": ("PoolManager.sol",
        "_accountDelta(currency, -(amount.toInt128()), msg.sender);\n            _mint(",
        "_accountDelta(currency, -(int128(int256(amount))), msg.sender);\n            _mint("),
    "M07_take_skips_delta_debit": ("PoolManager.sol",
        "_accountDelta(currency, -(amount.toInt128()), msg.sender);\n            currency.transfer(to, amount);",
        "currency.transfer(to, amount);"),
    "M08_crossTick_no_feegrowth_flip": ("libraries/Pool.sol",
        "info.feeGrowthOutside0X128 = feeGrowthGlobal0X128 - info.feeGrowthOutside0X128;\n            info.feeGrowthOutside1X128 = feeGrowthGlobal1X128 - info.feeGrowthOutside1X128;",
        "feeGrowthGlobal0X128; feeGrowthGlobal1X128;"),
    "M09_swap_skips_hook_delta": ("PoolManager.sol",
        "if (hookDelta != BalanceDeltaLibrary.ZERO_DELTA) _accountPoolBalanceDelta(key, hookDelta, address(key.hooks));\n\n        _accountPoolBalanceDelta(key, swapDelta, msg.sender);",
        "_accountPoolBalanceDelta(key, swapDelta, msg.sender);"),
    "M10_transferFrom_skips_allowance": ("ERC6909.sol",
        "if (msg.sender != sender && !isOperator[sender][msg.sender]) {", "if (false) {"),
    "M11_collect_no_controller_check": ("ProtocolFees.sol",
        "function collectProtocolFees(address recipient, Currency currency, uint256 amount)\n        external\n        returns (uint256 amountCollected)\n    {\n        if (msg.sender != protocolFeeController) InvalidCaller.selector.revertWith();",
        "function collectProtocolFees(address recipient, Currency currency, uint256 amount)\n        external\n        returns (uint256 amountCollected)\n    {"),
    "M12_position_fee_checkpoint_not_updated": ("libraries/Position.sol",
        "self.feeGrowthInside0LastX128 = feeGrowthInside0X128;", ""),
    "M13_settle_native_counts_value_twice": ("PoolManager.sol",
        "paid = msg.value;", "paid = msg.value * 2;"),
    "M14_clear_wrong_sign": ("PoolManager.sol",
        "_accountDelta(currency, -(amountDelta), msg.sender);", "_accountDelta(currency, amountDelta - amountDelta, msg.sender); NonzeroDeltaCount.decrement();"),
    # face-specific control: harmless on a plain EVM, double-counts on a network whose native asset has an ERC-20 face
    "M15_settle_credits_msgvalue_as_native_too": ("PoolManager.sol",
        "if (msg.value > 0) NonzeroNativeValue.selector.revertWith();",
        "if (msg.value > 0) _accountDelta(CurrencyLibrary.ADDRESS_ZERO, msg.value.toInt128(), recipient);"),
}


def run(cmd, cwd, env=None, timeout=3600):
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout, shell=True)
    return p.returncode, p.stdout + p.stderr


def main():
    results = {}
    for mid, (f, old, new) in MUTANTS.items():
        if ONLY and mid not in ONLY:
            continue
        # restore pristine src
        shutil.rmtree(os.path.join(MT, "src"))
        shutil.copytree(ORIG, os.path.join(MT, "src"))
        path = os.path.join(MT, "src", f)
        s = open(path).read()
        n = s.count(old)
        if n != 1:
            results[mid] = {"error": f"pattern count {n}"}
            continue
        open(path, "w").write(s.replace(old, new))
        shutil.rmtree(os.path.join(MT, "cache", "invariant"), ignore_errors=True)
        t0 = time.time()
        rc, out = run("forge build 2>&1 | tail -3", MT, timeout=1800)
        res = {"file": f, "build_s": round(time.time() - t0)}
        caught = None
        cfgs = [dict(MODEL="0", PFEE="1", NOSEED="1")] if os.environ.get("NOSEED") else [dict(MODEL="0", PFEE="1"), dict(MODEL="1", PFEE="1")]
        if os.environ.get("MODELS"):
            cfgs = [dict(MODEL=x, PFEE="1") for x in os.environ["MODELS"].split(",")]
        for cfg in cfgs:
            shutil.rmtree(os.path.join(MT, "cache", "invariant"), ignore_errors=True)
            env = dict(cfg, FOUNDRY_INVARIANT_RUNS=os.environ.get("MRUNS", "200"), FOUNDRY_INVARIANT_DEPTH="50")
            t0 = time.time()
            rc, out = run("forge test --match-test invariant_all --fuzz-seed 0x45 -vv", MT, env)
            m = re.search(r"\[FAIL: ([^\]]*)\]", out)
            seq = re.search(r"\(original: (\d+), shrunk: (\d+)\)", out)
            res[f"cfg_{cfg['MODEL']}"] = {
                "rc": rc, "secs": round(time.time() - t0),
                "fail": m.group(1)[:300] if m else None,
                "shrunk": seq.group(2) if seq else None,
            }
            if m:
                caught = m.group(1)[:300]
                if not os.environ.get("ALLCFG"):
                    break
        res["caught"] = caught
        results[mid] = res
        print(mid, json.dumps(res), flush=True)
    # restore pristine src at the end
    shutil.rmtree(os.path.join(MT, "src"))
    shutil.copytree(ORIG, os.path.join(MT, "src"))
    out = os.path.join(WORK, "mutants_result_noseed.json" if os.environ.get("NOSEED") else "mutants_result.json")
    old = {}
    if os.path.exists(out):
        old = json.load(open(out))
    old.update(results)
    json.dump(old, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
