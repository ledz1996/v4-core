# pack-diff (cycle 45): custom types, bit packing, slots, assembly

**Verdict:** no discrepancy found in the assigned scope. No checked routine favours the caller, and none breaks any of the four invariants. Every specification was written from the file's own comments or NatSpec.

## Proven clean

### halmos 0.3.3, full 256-bit symbolic domain, all PASS

Files: `harness/PackSpec.t.sol` and `harness/PackSpecExtra.t.sol`. Logs: `logs/halmos_pack1.log`, `logs/halmos_pack2.log`, `logs/halmos_extra.log`.

- **BalanceDelta**
  - `toBalanceDelta` with clean and with dirty int128 arguments.
  - `amount0` and `amount1`.
  - `+` and `-`: equal to checked per-component int128 arithmetic, and revert exactly when a component leaves the int128 range.
  - `==` and `!=`.
- **BeforeSwapDelta:** pack and both getters.
- **Slot0**
  - All 4 getters, including both 12-bit protocol-fee halves.
  - All 4 setters, with clean and with dirty arguments. Each setter changes only its own field, and the empty top 24 bits stay untouched.
  - The `StateLibrary.getSlot0` decode.
- **CurrencyDelta**
  - `_computeSlot` equals `keccak256(abi.encode(target, currency))` even when the high bits of the arguments are dirty.
  - Distinct (account, currency) pairs give distinct slots.
  - The key used by `TransientStateLibrary` is the same.
- **Position.calculatePositionKey**
  - Equals `keccak256(abi.encodePacked(owner, tickLower, tickUpper, salt))` with dirty owner and tick arguments.
  - The free memory pointer is preserved.
- **PoolId:** equals `keccak256(abi.encode(key))`.
- **ParseBytes:** selector, delta and fee are read from the stated bytes. A fee word with dirty high bits is used only through its low 24 bits.
- **ProtocolFeeLibrary:** `isValidProtocolFee` with a clean and with a dirty argument, and both getters.
- **LPFeeLibrary:** all helpers.
- **TickBitmap.position**
- **Hooks**
  - The 14 flag constants are exactly bits 13..0, and the header example 0x2400 decodes as its comment says.
  - `hasPermission`.
  - `isValidHookAddress`, checked against the 4 rules plus the zero-address/dynamic-fee rule.
  - `validateHookPermissions`.
- **SafeCast:** all 6 casts.
- **Currency pure helpers:** the comparison operators, `isAddressZero`, `toId` and `fromId`.
- **StateLibrary slot formulas:** pool state at `keccak(id, 6)`, plus +4 for ticks, +5 for the bitmap and +6 for positions.
- **Bonus libraries:** `LiquidityMath.addDelta` (including the exact revert data), `UnsafeMath.divRoundingUp`, `SwapMath.getSqrtPriceTarget`, `BitMath` msb/lsb.
- **TickBitmap.compress:** PASS for all int24 tick and positive int24 spacing (567 s).
- **Still running at hand-off:** the halmos jobs for `calculateSwapFee` and `tickSpacingToMaxLiquidityPerTick`. Both are covered exhaustively by forge below.

### forge fuzz, 50,000 runs, seed 0x045a

Files: the `*Fuzz` contracts, `CurrencyHooksSpec`, `StateSpec`. All PASS.

- **Currency.transfer, ERC20 branch.** Success happens exactly when:
  - the call did not revert, and
  - it returned either no data, or at least 32 bytes whose first word is exactly 1.

  Tested cases:
  - Accepted: true, no data, a 64-byte return starting with 1.
  - Rejected: false, 2, all-ones, 1 byte, 31 bytes, zero-padded short returns when the scratch word was pre-set to 1, an empty revert, a revert with data.
  - An address with no code returns success, as the "or had no return data" comment implies.

  In every rejected case the revert data is exactly `WrappedError(token, transfer.selector, returndata, ERC20TransferFailed)`. The calldata is exactly `transfer(to, amount)`, even with a dirty `to`. Memory is cleaned and `fmp` is unchanged.
- **Currency.transfer, native branch.** A failure wraps `NativeTransferFailed` with the bubbled reason.
- **Hooks call path.**
  - These all revert with `InvalidHookResponse`: no code, empty return, a 4- or 31-byte return, a wrong selector, a delta return whose length is not 64, a `beforeSwap` return whose length is not 96.
  - A revert is wrapped as `HookCallFailed`.
  - Only the 4-byte selector is compared.
  - `beforeSwap`: the amount update and the `HookDeltaExceedsSwapAmount` check behave as stated, and the fee is parsed only for dynamic pools.
  - `afterSwap`: the specified/unspecified ordering is correct, the int128 checks hold, and caller delta = swapDelta − hookDelta.
- **CustomRevert:** all 7 `revertWith` overloads clean dirty arguments. `bubbleUpAndRevertWith` decodes to the stated `WrappedError`.
- **ERC6909/Claims**, checked against a reference model:
  - transfer, transferFrom, burnFrom, approve and setOperator move exactly the stated balances and allowances;
  - burning from another account needs the operator flag or enough allowance;
  - an allowance of type(uint256).max is never decremented.
- **Extsload and Exttload:** all 3 Extsload variants and both Exttload variants return exactly the requested slots, and an empty array works.
- **Real PoolManager integration test**, covering add liquidity, swap with a protocol fee, sync, settle and take:
  - The slots that `vm.record` saw written match the slots `StateLibrary` reads, and `vm.load` agrees.
  - The `updateTick` packing (gross in the low half, net in the high half) is correct, and so are the bitmap bits.
  - `TransientStateLibrary` reads, inside the callback, equal the returned deltas and the raw `exttload` values; the nonzero count is 2, and the synced currency and reserves are correct.
  - Lock, count and synced currency are all clean after `unlock` returns.

### Exhaustive enumeration (forge `Exhaustive.t.sol`)

- `tickSpacingToMaxLiquidityPerTick` for every spacing 1..32767.
- `compress` and `position` for every tick with spacing 1, and every 7th tick with spacings 10, 60, 200 and 32767.
- `calculateSwapFee` for protocol fee 0..1000 against LP fees 0..1e6. LP fees are dense near both ends and sampled every 997 in the middle.

### Constants and layout

- The keccak slot constants for ReservesOf, Currency, Unlocked and NonzeroDeltaCount equal `keccak − 1`, checked with `cast`.
- The `TickMisaligned` selector is 0xd4d8f3e6, and the `SafeCastOverflow` selector used in LiquidityMath is 0x93dafdf1.
- `forge inspect PoolManager storageLayout` gives:

  | Slot | Variable |
  |---|---|
  | 0 | owner |
  | 1 | protocolFeesAccrued |
  | 2 | controller |
  | 3 | isOperator |
  | 4 | balanceOf |
  | 5 | allowance |
  | 6 | _pools |

  The Pool.State offsets are 0..6, which matches `StateLibrary`.

### Not a bug, but worth knowing

`CustomRevert.bubbleUpAndRevertWith` does not zero the ABI padding bytes after the bubbled reason when memory is dirty. Decoding is unaffected.

## Negative controls

Results are in `logs/mutants_run1.json`, `logs/mutants_run2.json` and `logs/halmos_negctl.log`.

- 39 mutants were planted in `tree2` (`harness/mutants.py`) and 33 were caught on the first pass.
- Of the 6 survivors:
  - 3 were judged equivalent under Solidity's narrow-type cleanup: `shr` vs `sar` in `BeforeSwapDelta`, `and` vs `signextend` in the Slot0 tick getter, `shr` vs `sar` in `TickBitmap.position`. They were replaced by non-equivalent mutants (`sar(127)`, `shr(161)`, `sar(9)`), and all three were caught.
  - `currency_short_return` (`gt(rds, 31)` changed to `gt(rds, 0)`) was caught after the test was strengthened with the dirty-scratch case.
  - `pool_updatetick_pack` (gross mask 0x7f…) cannot be reached, because liquidityGross never reaches 2^127. It was replaced by `shl(127, …)`, which was caught.
  - `safecast_u2i128` (`>=` changed to `>`) got past fuzzing, but halmos returned the counterexample u = 2^127.
- halmos also returned counterexamples for the Slot0 `LP_FEE_OFFSET` 207 mutant.

## Not covered

- The arithmetic of SqrtPriceMath, SwapMath.computeSwapStep, TickMath, FullMath and `nextInitializedTickWithinOneWord`, and Pool.swap/modifyLiquidity economics.
- Behaviour that depends on the network, such as native currencies that also have an ERC20 interface, or no-code tokens.
- Reading the optimized IR by hand.

## Commands

All run from the `tree/` directory:

```
forge test --match-contract 'PackSpecFuzz|PackSpecExtraFuzz|CurrencyHooksSpec|StateSpec' --fuzz-runs 50000 --fuzz-seed 0x045a
forge test --match-contract Exhaustive --gas-limit 18446744073709551615
halmos --contract PackSpec --solver-timeout-assertion 600s
halmos --contract PackSpecExtra --solver-timeout-assertion 300s
python3 -I harness/mutants.py
```

The mutant script runs from the work directory and uses `--fuzz-runs 5000 --fuzz-seed 0x045a`.
