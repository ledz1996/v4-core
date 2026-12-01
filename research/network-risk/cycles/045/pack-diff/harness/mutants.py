#!/usr/bin/env python3
# Negative controls: plant one small fault at a time in tree2/src, run the matching spec test, expect FAIL.
import subprocess, sys, json, os

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T2 = os.path.join(W, "tree2")

M = [
    ("bsd_spec_sar127", "src/types/BeforeSwapDelta.sol",
     "deltaSpecified := sar(128, delta)", "deltaSpecified := sar(127, delta)", "testFuzz_bsd"),
    ("slot0_tick_shift161", "src/types/Slot0.sol",
     "_tick := signextend(2, shr(TICK_OFFSET, _packed))", "_tick := signextend(2, shr(161, _packed))",
     "testFuzz_slot0_getters"),
    ("tickbitmap_position_sar9", "src/libraries/TickBitmap.sol",
     "wordPos := sar(8, signextend(2, tick))", "wordPos := sar(9, signextend(2, tick))", "testFuzz_position"),
    ("pool_updatetick_shl127", "src/libraries/Pool.sol",
     "shl(128, liquidityNet)", "shl(127, liquidityNet)", "testFuzz_state_roundtrip"),
    ("currency_accept_false", "src/types/Currency.sol",
     "or(and(eq(mload(0), 1), gt(returndatasize(), 31)), iszero(returndatasize()))",
     "or(gt(returndatasize(), 31), iszero(returndatasize()))", "test_erc20_modes"),
    ("currency_short_return", "src/types/Currency.sol",
     "gt(returndatasize(), 31)", "gt(returndatasize(), 0)", "test_erc20_"),
    ("currency_mask_to", "src/types/Currency.sol",
     "mstore(add(fmp, 4), and(to, 0xffffffffffffffffffffffffffffffffffffffff))", "mstore(add(fmp, 4), to)",
     "testFuzz_erc20_calldata_and_memory"),
    ("currencyDelta_nomask", "src/libraries/CurrencyDelta.sol",
     "mstore(32, and(currency, 0xffffffffffffffffffffffffffffffffffffffff))", "mstore(32, currency)",
     "testFuzz_currencyDelta_slot"),
    ("currencyDelta_swap", "src/libraries/CurrencyDelta.sol",
     "mstore(0, and(target,", "mstore(0, and(xor(target, 1),", "testFuzz_currencyDelta_slot"),
    ("reserves_slot", "src/libraries/CurrencyReserves.sol",
     "0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95",
     "0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd96", "test_constants_match_layout"),
    ("currency_slot_eq_reserves", "src/libraries/CurrencyReserves.sol",
     "CURRENCY_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9",
     "CURRENCY_SLOT = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95", "test_constants_match_layout"),
    ("lock_slot", "src/libraries/Lock.sol",
     "0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23",
     "0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab24", "test_constants_match_layout"),
    ("nzdc_slot", "src/libraries/NonzeroDeltaCount.sol",
     "0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b",
     "0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0c", "test_constants_match_layout"),
    ("bd_amount1_signext", "src/types/BalanceDelta.sol",
     "_amount1 := signextend(15, balanceDelta)", "_amount1 := signextend(14, balanceDelta)", "testFuzz_bd_getters"),
    ("bd_add_shr", "src/types/BalanceDelta.sol",
     "let a0 := sar(128, a)\n        let a1 := signextend(15, a)\n        let b0 := sar(128, b)\n        let b1 := signextend(15, b)\n        res0 := add(a0, b0)",
     "let a0 := shr(128, a)\n        let a1 := signextend(15, a)\n        let b0 := sar(128, b)\n        let b1 := signextend(15, b)\n        res0 := add(a0, b0)", "testFuzz_bd_add_small"),
    ("bd_pack_nomask", "src/types/BalanceDelta.sol",
     "balanceDelta := or(shl(128, _amount0), and(sub(shl(128, 1), 1), _amount1))",
     "balanceDelta := or(shl(128, _amount0), _amount1)", "testFuzz_bd_pack"),
    ("bsd_spec_shr", "src/types/BeforeSwapDelta.sol",
     "deltaSpecified := sar(128, delta)", "deltaSpecified := shr(128, delta)", "testFuzz_bsd"),
    ("slot0_lp_offset", "src/types/Slot0.sol",
     "LP_FEE_OFFSET = 208", "LP_FEE_OFFSET = 207", "testFuzz_slot0_"),
    ("slot0_settick_nomask", "src/types/Slot0.sol",
     "shl(TICK_OFFSET, and(MASK_24_BITS, _tick))", "shl(TICK_OFFSET, _tick)", "testFuzz_slot0_setters"),
    ("slot0_tick_nosignext", "src/types/Slot0.sol",
     "_tick := signextend(2, shr(TICK_OFFSET, _packed))", "_tick := and(MASK_24_BITS, shr(TICK_OFFSET, _packed))",
     "testFuzz_slot0_getters"),
    ("position_order", "src/libraries/Position.sol",
     "mstore(add(fmp, 0x06), tickUpper) // [0x23, 0x26)\n            mstore(add(fmp, 0x03), tickLower)",
     "mstore(add(fmp, 0x03), tickLower) // [0x23, 0x26)\n            mstore(add(fmp, 0x06), tickUpper)",
     "testFuzz_positionKey"),
    ("parse_fee_off", "src/libraries/ParseBytes.sol",
     "lpFee := mload(add(result, 0x60))", "lpFee := mload(add(result, 0x5f))", "testFuzz_parse"),
    ("hooks_flag", "src/libraries/Hooks.sol",
     "AFTER_SWAP_FLAG = 1 << 6", "AFTER_SWAP_FLAG = 1 << 5", "test_hook_flags"),
    ("hooks_len", "src/libraries/Hooks.sol",
     "if (result.length < 32 ||", "if (result.length < 4 ||", "test_callHook_cases"),
    ("hooks_valid_rule", "src/libraries/Hooks.sol",
     "if (!self.hasPermission(AFTER_SWAP_FLAG) && self.hasPermission(AFTER_SWAP_RETURNS_DELTA_FLAG)) return false;",
     "", "testFuzz_isValidHookAddress"),
    ("hooks_afterswap_order", "src/libraries/Hooks.sol",
     "? toBalanceDelta(hookDeltaSpecified, hookDeltaUnspecified)\n                : toBalanceDelta(hookDeltaUnspecified, hookDeltaSpecified)",
     "? toBalanceDelta(hookDeltaUnspecified, hookDeltaSpecified)\n                : toBalanceDelta(hookDeltaSpecified, hookDeltaUnspecified)",
     "testFuzz_afterSwap"),
    ("claims_no_allowance", "src/ERC6909Claims.sol",
     "allowance[from][sender][id] = senderAllowance - amount;", "allowance[from][sender][id] = senderAllowance;",
     "testFuzz_erc6909"),
    ("erc6909_operator_inverted", "src/ERC6909.sol",
     "if (msg.sender != sender && !isOperator[sender][msg.sender]) {", "if (msg.sender != sender && isOperator[sender][msg.sender]) {",
     "testFuzz_erc6909"),
    ("statelib_pools_slot", "src/libraries/StateLibrary.sol",
     "POOLS_SLOT = bytes32(uint256(6))", "POOLS_SLOT = bytes32(uint256(5))", "test_constants_match_layout|testFuzz_statelib_slots"),
    ("statelib_pf_shift", "src/libraries/StateLibrary.sol",
     "protocolFee := and(shr(184, data), 0xFFFFFF)", "protocolFee := and(shr(186, data), 0xFFFFFF)",
     "testFuzz_state_roundtrip"),
    ("transientlib_order", "src/libraries/TransientStateLibrary.sol",
     "mstore(0, and(target, 0xffffffffffffffffffffffffffffffffffffffff))\n            mstore(32, and(currency, 0xffffffffffffffffffffffffffffffffffffffff))",
     "mstore(32, and(target, 0xffffffffffffffffffffffffffffffffffffffff))\n            mstore(0, and(currency, 0xffffffffffffffffffffffffffffffffffffffff))",
     "testFuzz_state_roundtrip"),
    ("customrevert_i24", "src/libraries/CustomRevert.sol",
     "mstore(0x04, signextend(2, value))", "mstore(0x04, value)", "testFuzz_customRevert"),
    ("customrevert_bubble_ctxoff", "src/libraries/CustomRevert.sol",
     "mstore(add(fmp, 0x64), add(0xa0, encodedDataSize))", "mstore(add(fmp, 0x64), add(0xc0, encodedDataSize))",
     "testFuzz_bubble"),
    ("extsload_off_by_one", "src/Extsload.sol",
     "mstore(memptr, sload(startSlot))", "mstore(memptr, sload(add(startSlot, 1)))", "testFuzz_ext"),
    ("exttload_sload", "src/Exttload.sol",
     "mstore(memptr, tload(calldataload(calldataptr)))", "mstore(memptr, sload(calldataload(calldataptr)))", "testFuzz_ext"),
    ("tickbitmap_position_shr", "src/libraries/TickBitmap.sol",
     "wordPos := sar(8, signextend(2, tick))", "wordPos := shr(8, signextend(2, tick))", "testFuzz_position"),
    ("tickbitmap_compress_lt", "src/libraries/TickBitmap.sol",
     "slt(smod(tick, tickSpacing), 0)", "lt(smod(tick, tickSpacing), 0)", "testFuzz_compress"),
    ("pool_maxliq", "src/libraries/Pool.sol",
     "let numTicks := add(sub(maxTick, minTick), 1)", "let numTicks := sub(maxTick, minTick)", "test_exh_maxLiqPerTick"),
    ("pool_updatetick_pack", "src/libraries/Pool.sol",
     "and(liquidityGrossAfter, 0xffffffffffffffffffffffffffffffff)", "and(liquidityGrossAfter, 0x7fffffffffffffffffffffffffffffff)",
     "testFuzz_state_roundtrip"),
    ("protofee_threshold", "src/libraries/ProtocolFeeLibrary.sol",
     "FEE_0_THRESHOLD = 1001;", "FEE_0_THRESHOLD = 1002;", "testFuzz_protocolFee_valid"),
    ("protofee_swapfee", "src/libraries/ProtocolFeeLibrary.sol",
     "swapFee := sub(add(self, lpFee), div(numerator, PIPS_DENOMINATOR))", "swapFee := sub(add(self, lpFee), div(numerator, 999999))",
     "test_exh_swapFee"),
    ("poolid_len", "src/types/PoolId.sol", "poolId := keccak256(poolKey, 0xa0)", "poolId := keccak256(poolKey, 0x80)",
     "testFuzz_poolId"),
    ("safecast_u2i128", "src/libraries/SafeCast.sol", "if (x >= 1 << 127)", "if (x > 1 << 127)", "testFuzz_safecast"),
]

only = sys.argv[1:]
results = {}
for name, f, old, new, mt in M:
    if only and name not in only:
        continue
    path = os.path.join(T2, f)
    src = open(path).read()
    assert src.count(old) == 1, (name, src.count(old))
    open(path, "w").write(src.replace(old, new))
    try:
        p = subprocess.run(["forge", "test", "--match-test", mt, "--fuzz-runs", "5000", "--fuzz-seed", "0x045a",
                            "--gas-limit", "18446744073709551615"],
                           cwd=T2, capture_output=True, text=True, timeout=1800)
        out = p.stdout + p.stderr
        failed = "[FAIL" in out
        compiled = "Compiler run" in out or "No files changed" in out or "[PASS" in out or "[FAIL" in out
        status = "CAUGHT" if failed else ("SURVIVED" if compiled else "BUILD_ERROR")
        if status == "BUILD_ERROR":
            status += ": " + "\n".join(l for l in out.splitlines() if "rror" in l)[:300]
    finally:
        open(path, "w").write(src)
    results[name] = {"file": f, "test": mt, "result": status}
    print(name, status, flush=True)
json.dump(results, open(os.path.join(W, "logs", "mutants.json"), "w"), indent=1)
