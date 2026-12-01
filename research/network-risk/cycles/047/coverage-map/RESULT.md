# coverage-map (cycle 47): where the repository's own tests are blind

No break of any of the four invariants on unmodified `src/` was found by this unit. Everything below is a statement about the tests, not a defect of `src/`. Unmodified `src/` passes every gap-closing test written here under both profiles and both modes.

## 1. Money-path survivors and uncovered branches (first, as the brief asks)

A survivor is a mutant that every test in the suite lets through, under the debug profile and again under the default profile (via_ir, optimizer_runs 44444444, cancun). The gap test named for each one passes on unmodified `src/` and fails on the mutant (negative control, `results/gap_negative_controls.json`).

| id | src line | mutant | modes it survives | what an ordinary account could do if this line were wrong on some network | network mechanism that would be needed (cycle 45 chain-catalog) | gap test (passes on src, fails on mutant) |
|---|---|---|---|---|---|---|
| K003 | PoolManager.sol:112 `if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled` | line deleted | noiso + iso, debug + default | It could `take()` every currency the PoolManager holds inside one `unlock` and never settle (invariants 1-3). Coverage agrees: the revert branch is never taken (BRDA:112,2,0,-), and no test in `test/` mentions `CurrencyNotSettled`. | A TSTORE by the PoolManager in a nested frame (take or settle) that the outer `unlock` frame's TLOAD cannot see, or a TSTORE that is dropped. M3-TSTORE: the opcodes run on all 21 chains, and per-frame scoping was not observed. | `test_gap_takeWithoutSettle_reverts`. The mutant fails with "next call did not revert as expected", noiso and iso. |
| K128 | PoolManager.sol:361 `CurrencyReserves.resetCurrency()` in `_settle` | line deleted | iso only (killed in setUp without isolate, because transient state leaks across calls) | It could `sync` once, transfer X, call `settle()` twice and be credited 2X, then take X of other users' funds (invariants 1, 2). | A dropped TSTORE(CURRENCY_SLOT, 0) (M3-TSTORE). The suite only notices the missing reset through state that leaks between top-level calls. Real transaction boundaries (`--isolate`) hide it. | `test_gap_doubleSettle_creditsOnce`. The mutant gives "delta value incorrect: 2000000000000000000 != 1000000000000000000" under iso. |
| K124 | PoolManager.sol:113 `Lock.lock()` | line deleted | iso only | Later calls in the same transaction could call `take`, `mint` or `modifyLiquidity` outside any callback, and nothing would check the count again (invariants 1-4). | Calls from several parties in one transaction that share transient storage: M3-4337 (EntryPoint v0.7 on all 21 chains), M3-TEMPO-0x76, M3-ARC-CALLFROM. The lock write is present in src. The suite proves re-locking only across transactions. | `test_gap_lockedAfterUnlock_sameTx`. The mutant gives "still unlocked after unlock() returned" under iso. |
| K061 | Pool.sol:501 `else if (tickCurrent >= tickUpper)` | `>=` becomes `>` | noiso, debug + default | A position whose upper tick equals the current tick would be paid the fee growth of the in-range LPs. In the negative control, an out-of-range position took the whole 1e18 donation (invariants 1, 2). | None. This is pure signed comparison, and no catalogued mechanism changes it. | `test_gap_outOfRangeAtUpperEarnsNothing`. The mutant gives "fees0 to out-of-range LP: 1000000000000000000 != 0". |
| K091 / K093 | SqrtPriceMath.sol:268 and :285 (negative-liquidity amount0/amount1 rounding down) | `false` becomes `true` (round the payout up) | noiso, debug + default | Each add-and-remove cycle could pay out up to 1 wei per currency more than was deposited, so the last LP could be short (invariants 2, 3). This is dust. | None changes the rounding. It is profitable only with near-free or sponsored gas (M5-GAS-CAPS, the M3-TEMPO-0x76 fee payer). | `test_gap_removeRoundsDown` (1000 fuzz runs). The mutants give "97596405290794 != 97596405290793" and "7385 != 7384". |
| K095 | Position.sol:94 `FullMath.mulDiv(feeGrowthInside0 - last, liquidity, Q128)` | `mulDiv` becomes `mulDivRoundingUp` | debug noiso. **Invalid** under the default profile (Yul stack-too-deep). | Each poke could pay up to 1 wei of fees more than accrued (invariant 2, dust). | As K091. | `test_gap_feesRoundDown`. The mutant gives "...223 != ...222". |
| K083 | SqrtPriceMath.sol:208 (inner `mulDivRoundingUp` of getAmount0Delta round-up) | inner rounding becomes `mulDiv` | noiso, debug + default | A swapper or LP paying currency0 could underpay by up to 1 wei (invariant 2, dust). | None. | not written |
| K089 | SqrtPriceMath.sol:105 (subtract path, amount > 2^160) | `mulDivRoundingUp` becomes `mulDiv` | noiso, debug + default | An exact-output zeroForOne swap with more than 2^160 of currency1 out could move the price slightly too little. Not reachable with uint128-bounded balances. | None. | not written |
| K066 | SwapMath.sol:91 `uint256(amountRemaining) >= amountOut` | `>=` becomes `>` | noiso, debug + default | At equality the step recomputes the price from the output instead of taking the target. No loss shown. | None. | not written |
| K032 | Pool.sol:170 upper-tick `maxLiquidityPerTick` cap | guard deleted | noiso, debug + default. Branch uncovered (BRDA:170,7,0,-). | Stacking positions on one upper tick could push its gross liquidity past the cap, risking reverts on crossing. This is swap liveness. LPs can still remove. | None. | not written |

Uncovered branches from coverage (`--ir-minimum`, identical in both modes) that are real gaps rather than source-map artefacts:
- `src/PoolManager.sol:112`, the CurrencyNotSettled branch (K003 above).
- `src/libraries/Pool.sol:170`, the upper-tick cap (K032).
- `src/PoolManager.sol:126`, `src/libraries/Hooks.sol:166` and `:259`, the hook-address and hook-return-length guards (K007, K024, K025). These matter only for pools that use the attacker's own hook, so they are excluded by the threat model.
- `src/PoolManager.sol:392-393` `_isUnlocked()` is dead code that is never called.

## 2. Other survivors (not money)

These all survive under both profiles. The reason is given in `mutants.json` under `consequence`.

- **Equivalent or effectively equivalent:** K063, K064 (clamp at MIN/MAX_TICK); K067, K068 (zero-amount step); K069 (needs product == 0); K070 (only at 2^160-1); K104, K108, K109 (dropped signextend on clean int128/int24 values); K107.
- **Boundary only, no loss:** K050, K051 (tick == MIN_TICK or MAX_TICK); K056, K058 (limit == current price gives a no-op swap); K057, K059 (limit == MIN_SQRT_PRICE or MAX_SQRT_PRICE); K055 (amountSpecified == 0 is blocked by PoolManager unless a hook rewrites it).

## 3. Sweep totals

- 136 mutants.
- 170 debug-profile runs (34 mutants in PoolManager.sol and the transient libraries ran both with and without `--isolate`).
- 35 default-profile rechecks of every debug survivor (205 runs in total).

Final verdicts:

| verdict | count |
|---|---|
| killed | 105 |
| survivor (noiso) | 26 |
| survivor (noiso + iso) | 2: K003, K007 |
| survivor (iso only) | 2: K124, K128 |
| invalid under default | 1: K095, which survived under debug |

No mutant was invalid under debug. Per category:
- (a) guards: 50, of which 5 survive.
- (b) comparisons: 28, of which 15 survive.
- (c) rounding: 27, of which 4 survive and 1 (K095) is invalid under default.
- (d) casts, masks and shifts: 15, of which 4 survive (all are dropped-signextend or mask changes judged equivalent).
- (e) transient writes: 16. All are killed without isolate. With `--isolate`, 14 are killed and K124 and K128 survive.

## 4. Clean (with negative controls)

- **Transient-storage writes in Lock, NonzeroDeltaCount, CurrencyReserves and CurrencyDelta, and their call sites in PoolManager.** Method: delete each write (16 mutants), full suite, both modes, debug profile. Result: 16/16 killed without isolate and 14/16 killed with isolate. Negative control: the mutants are the planted faults. The two gaps that `--isolate` exposes (K124, K128) are closed by G3 and G2, which fail on those mutants and pass on src.
- **Guards on take, settle, settleFor, clear, mint, burn, sync, collectProtocolFees, ERC6909 allowance and operator, and Currency.transfer failure.**
  - Covered: K001, K002, K008-K020, K040, K041, K131 (the `delta == 0` early return), K072/K073 (hook-delta accounting), K074 (`_settle` native branch), K111/K112 (ERC-20 return-data check and calldata length).
  - Result: all killed.
  - Negative control: each mutant is the fault, and each was caught by the test named in `mutants.json` (`killers`).
- **Unmodified src against the six gap tests (G1-G6).**
  - Result: 6/6 pass under the debug and default profiles, with and without `--isolate` (`results/gap_default_unmodified.txt`). G4 and G5 ran 1000 fuzz runs with seed 0x4444.
  - Negative control: each test fails on its mutant (K003, K128, K124, K091, K093, K095, K061), 14/14 runs (`results/gap_negative_controls.json`).

## 5. Coverage method and findings

- **Runs.** `forge coverage --ir-minimum --report lcov --no-match-test test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation`, once without and once with `--isolate`. 597 tests passed in both runs (3m27s and 3m37s).
- **The excluded test.** It fails because of the test itself: it bounds tick to MAX_TICK-1, so nextTick = MAX_TICK and getTickAtSqrtPrice(MAX_SQRT_PRICE) reverts by design. This was reproduced in the cycle 45 log, and the source at test/libraries/TickMath.t.sol:205-222 was re-read.
- **Mode difference.** No line or branch is covered in one mode only. Only hit counts differ.
- **Artefacts.** I read 20 lcov records directly from both lcov files (`results/lcov_spotcheck.txt`). Under `--ir-minimum`, inline-assembly lines and some `require` branches report 0 hits even though they run. Each class is shown to execute by a killed mutant or a test that expects its revert (listed in `coverage.json` under `artefacts`).
- **Unresolved.** The branch numbering for `Currency.sol:91/99` is suspect, and I did not settle it.

## 6. What was rebuilt and what was kept from the cycle 45 draft

- **Rebuilt.** Every result was recomputed in this cycle:
  - both coverage runs, `coverage.json` and the lcov files;
  - all mutant runs. The draft's `mutants_raw.json` (71 results, debug only, no default recheck) was not reused. My debug results agree with its survivors (draft M003, M007, M024, M025, M032, M050, M051, M055, iso M173 and M177 match K003, K007, K024, K025, K032, K050, K051, K055, K124 and K128).
- **Checked and kept.** The draft's mutant spec (`harness/spec.py`) and coverage parser (`harness/cov2json.py`):
  - I re-read every anchor against the `src/` line it edits (dry-run list in the log).
  - I trimmed the spec to 130, added 6 mutants (K131-K136) and set `--isolate` for all PoolManager and transient-library mutants (`harness/myspec.py`).
  - The parser was adapted to two modes.
  - The draft's claim that assembly lines are an artefact was re-verified with killed mutants rather than accepted.
- **New.** `harness/myrun.py` (uses `--fail-fast`, fixed fuzz seed and checks that the tree is restored), `harness/GapTests.t.sol`, `harness/negctl.py`, `harness/merge.py`.

## 7. Deviation from the rules

To check that tree2 was restored, I once ran `git status --short src test` in `/home/user/v4-core` (no output). That reads the git index. Later restore checks use `cmp` of every `src/*.sol` against tree2. No history was read.

## 8. Residual

- I did not test whether any of the 21 networks scopes transient storage per frame or drops TSTORE. That is what K003, K128 and K124 would need, and it belongs to the engine and lifecycle units.
- K083, K089, K066 and K032 have no gap test.
- The rounding survivors are dust (at most 1 wei per operation). No profitable loop was shown.

## 9. Commands

Work directory: `/home/user/v4-core/research/network-risk/cycles/047/coverage-map`.

```
# trees
mkdir tree && cp -r /home/user/v4-core/{src,test,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib   # tree2 likewise; test/PoolManager.gas.spec.ts removed
# coverage
cd tree && forge coverage --ir-minimum --report lcov --no-match-test test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation   # -> results/lcov_noiso.info
cd tree && forge coverage --ir-minimum --report lcov --isolate --no-match-test test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation   # -> results/lcov_iso.info
python3 -I harness/cov2json.py
# mutants (one forge at a time; each run: FOUNDRY_FUZZ_RUNS=1000 FOUNDRY_FUZZ_SEED=0x4444 forge test --fail-fast --no-match-test <relation> [--isolate])
python3 -I harness/myrun.py ../tree2 ../results/mutants_debug.json debug dry          # list
python3 -I harness/myrun.py ../tree2 ../results/mutants_debug.json debug run "" noiso,iso
python3 -I harness/myrun.py ../tree2 ../results/mutants_default.json default run "<debug survivors>" noiso,iso
python3 -I harness/merge.py                                                           # -> mutants.json
# gap tests (copy harness/GapTests.t.sol to tree/test/)
cd tree && [FOUNDRY_PROFILE=debug] FOUNDRY_FUZZ_RUNS=1000 FOUNDRY_FUZZ_SEED=0x4444 forge test --match-path test/GapTests.t.sol [--isolate]
python3 -I harness/negctl.py                                                          # negative controls in tree2
```

Logs: `logs/cov_*.log`, `logs/sweep_debug.log`, `logs/sweep_default.log`, `logs/mutants/K###_<profile>_<mode>.log`.
