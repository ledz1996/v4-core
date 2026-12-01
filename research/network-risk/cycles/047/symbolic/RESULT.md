# cycle 047 / symbolic: full-domain symbolic checks of the math and accounting libraries

**No break of any of the four invariants was found.** No counterexample on unmodified `src/` moves an amount in the caller's favour. Every theorem below holds (UNSAT, a solver PASS, or an exhaustive pass). Every one has a planted-fault negative control on the same query, and that control returned SAT or a counterexample. There are no candidates and no leads.

## Provenance
- The work directory did not exist at the start of this run, so there was no earlier draft. Everything here was built and run in this cycle.
- Only these files outside the work directory were opened:
  - `HUNT.md`
  - `cycles/045/math-diff/RESULT.md`, read to avoid repeating its work
  - `src/` files: `FullMath`, `SqrtPriceMath`, `SwapMath`, `ProtocolFeeLibrary`, `Pool`, `TickBitmap.compress`, `PoolManager`, `ProtocolFees`, `CurrencyDelta`, `NonzeroDeltaCount`, `CurrencyReserves`, `Lock`, `Currency`, `ERC6909`, `ERC6909Claims`, `Position`, `LiquidityMath`, `UnsafeMath`, and the `TickMath`/`LPFeeLibrary` constants
- I did not use any other copy of v4-core, git history, the network or the RPC.
- The private tree is `tree/`: a copy of `src`, `foundry.toml`, `remappings.txt`, `test/utils/{CurrencySettler,Constants,LiquidityAmounts}.sol` (needed by `src/test`) and my own tests, with `lib` symlinked. It uses the default profile: solc 0.8.26, via_ir, runs 44444444, cancun.
- z3 4.12.6, halmos 0.3.3. Seed 47 wherever randomness is used.

## (1) FullMath.mulDiv / mulDivRoundingUp
The model (`harness/fullmath_z3.py: mulDiv_model`) is a statement-by-statement bit-vector transcription of `FullMath.sol:14-116`. EVM MULMOD is computed exactly in 2W bits. The spec is floor/ceil(a·b/d) in double width, and the call reverts exactly when d = 0 or the result is ≥ 2^W.

| query | result | negative control (same query, planted fault) |
|---|---|---|
| A: W=8, 1 Newton step, whole algorithm: mulDiv == floor and reverts iff spec reverts | UNSAT (94 s) | SAT for each of: one Newton step less, `gt` borrow dropped in remainder subtraction, `lt` borrow dropped in prod1, flip without `+1`, seed `^3`, ceil in the 256-by-256 branch |
| A: W=8 mulDivRoundingUp == ceil, reverts iff ceil ≥ 2^W or d = 0 | UNSAT (127 s) | SAT: no increment; no `++result > 0` wrap check |
| A: W=16, 2 steps | **unknown at 900 s** (not proved by z3) | – |
| W=8 exhaustive enumeration of the same model, all 2^24 (a,b,d), 16,273,408 with prod1 ≠ 0 (`fullmath_enum.py`) | 0 bad (floor and ceil) | 0 Newton steps: 8,349,405 bad |
| W=16, 2^24 random triples (seed 47; 16,773,829 with prod1 ≠ 0; 9,500,062 non-reverting) | 0 bad | one step less: 7,793,031 bad |
| B1 W=256: prod1 = mm − prod0 − (mm<prod0) equals floor(P/2^256) for P ≤ (2^256−1)^2, mm = P mod (2^256−1). mm is a free word defined by P = q(2^256−1)+mm | UNSAT 0.4 s | SAT when the lt borrow is dropped |
| B2 W=256: [prod1−(r>prod0), prod0−r] = [prod1 prod0] − r for r ≤ P | UNSAT | SAT with `ge` for `gt` |
| B3a W=256: twos = (−d)&d is a power of two, divides d, and is the lowest set bit | UNSAT | SAT with `(−d)\|d` |
| B3b W=256: d/twos is odd (256-bit UDIV) | UNSAT 17 s | SAT with twos = 1 |
| B3c W=256: flip = (0−twos)/twos + 1 equals 2^(256−k) mod 2^256 | UNSAT 36 s | SAT without the +1 |
| B3d W=256: (prod0/twos) \| (prod1·flip) equals the low word of [prod1 prod0] >> k. Proved as 256 queries, one per concrete k = 0..255 (`fullmath_z3.py B3d`). The symbolic-k form gave no answer in more than 25 min and was dropped | UNSAT for all k, 2.7 s | SAT at k=0 without the +1 |
| B4a: the seed (3d)^2 satisfies d·x ≡ 1 mod 16 for all 8 odd residues (the low 4 bits of d·x depend only on the low 4 bits of d and x) | holds | `^3` fails |
| B4b: Hensel step as an integer identity: d·x = 1+e·p ⇒ d·x(2−d·x) = 1−(e·p)^2 | UNSAT | SAT with `x(3−dx)` |
| B4c/B4d: 4·2^6 ≥ 256, so six steps reach 256 bits. Concretely, the code's iterate inverts 200,007 odd d mod 2^256 | 0 bad | **five steps: 175,195 bad** |
| B5: X = q·dd, dd·inv ≡ 1 (mod 2^256) ⇒ X·inv ≡ q (mod 2^256) (integer identity) | UNSAT | SAT for an inexact X = q·dd+1 |

**What rests on the reduced-width proof.** B1–B5 prove each step of the 512-by-256 branch at full width:
- prod1 is reconstructed (B1);
- the remainder is subtracted (B2);
- the twos are factored out (B3a–d);
- inv is an inverse mod 2^256 (B4);
- multiplying by inv gives q mod 2^256 (B5).

The 256-by-256 branch (prod1 = 0) is a single EVM DIV.

Two things are only checked mechanically at W = 8, plus exhaustive enumeration at W=8 and random enumeration at W=16; at full width they rest on the hand argument below:
- **Composition.** Each lemma's output satisfies the next lemma's hypothesis: (P−r) is divisible by d and so by twos, and q = (P−r)/d < 2^256 by `require(denominator > prod1)`.
- **The revert condition.** `require(d > prod1)` ⇔ a·b < d·2^256 ⇔ q < 2^256, which also excludes d = 0.

## (2) Rounding direction: SqrtPriceMath and SwapMath (`rounding_int.py`, 62/62 OK)
**Method.** The libraries are modelled from the source text over **unbounded** non-negative integers or reals, which covers the documented domain (prices < 2^160, L < 2^128, amounts < 2^256, fee ≤ 1e6) and more:
- FullMath, divRoundingUp and EVM DIV are replaced by their floor or ceil relations, as proved in (1).
- Q = 2^96 is a symbolic positive number.
- Each overflow-guarded branch is modelled by the exact fact its guard establishes.

**Guards.** `guards_bv.py` checks bit-precisely that the guards establish exactly those facts, at W=8 and W=16 with the 256:160:128:96 ratios scaled (12/12 OK). The three guards are:
- the add branch-1 guard ⇔ N1+a·S < 2^W;
- the remove guard ⇔ a·S < N1;
- amount ≤ 2^160−1 ⇒ `amount<<96` is exact.

Negative controls: a weakened guard gives SAT. W=32 timed out at 590 s.

**Solvers.** SqrtPriceMath theorems use QF_NIA. The SwapMath theorems use one query per (direction, mode, branch, property), each with only the hypotheses it needs; dropping hypotheses is sound for UNSAT. They are proved over the reals (QF_NRA, complete) with integer-tightened hypotheses, writing x<y as x≤y−1. Goals that need integrality are stated as x < y+1.

**Theorems proved (UNSAT):**
- **getAmount0Delta**: roundUp ≥ exact and equals ceil(exact); round-down ≤ exact and equals floor(exact).
- **getAmount1Delta**: roundUp ≥ exact; round-down ≤ exact.
- **Next price from amount0, add (input, zeroForOne)**: result ≥ the exact price, in both branches (line 34 and the fallback at line 39). Both branches return ≤ S, so the `uint160(...)` casts are lossless.
- **Next price from amount0, remove (output, oneForZero)**: result ≥ exact, so the price moves at least as far as exact.
- **Next price from amount1**: add gives ≤ S + amt·Q/L (no further than exact); remove gives ≤ S − amt·Q/L (at least as far).
- **computeSwapStep, exact input**: amountIn+fee ≤ |amountRemaining| (both branches); fee·(1e6−f) ≥ amountIn·f; fee·1e6 ≥ (amountIn+fee)·f; amountIn ≥ the exact input of the realised move; amountOut ≤ the exact output; the price stays within [target, current]. All for both directions.
- **computeSwapStep, exact output**: amountOut ≤ amountRemaining; amountOut ≤ the exact output of the move; amountIn ≥ the exact input; fee·(1e6−f) ≥ amountIn·f; the price stays within [target, current]. All for both directions, with f < 1e6 (Pool.sol:311-315).
- **Protocol cut (Pool.sol:391-395)**: floor((amountIn+fee)·p/1e6) ≤ fee whenever p ≤ swapFee and fee·1e6 ≥ (amountIn+fee)·swapFee. So the unchecked `step.feeAmount -= delta` cannot wrap.

**Negative controls (all SAT):**
- inner or outer rounding flipped in getAmount0Delta;
- the rounding bit dropped or added in getAmount1Delta;
- floor for ceil in each next-price branch, and ceil of N1/S in the fallback;
- amountRemainingLessFee rounded up;
- fee rounded down (exact in and exact out);
- the next price overshoots the exact price, or falls short on output;
- amountOut = remaining+1;
- p = swapFee+1 in the protocol cut.

## (3) halmos jobs and the alternatives that finished
| function | result on compiled code (default profile) | full-domain result | negative control |
|---|---|---|---|
| `ProtocolFeeLibrary.calculateSwapFee` | halmos `check_swapFee` **TIMEOUT** (600 s) | Exhaustive over p ∈ [0,4095] × l ∈ [0,1e6] (4,096,004,096 cases) on the assembly model: fee = p + ceil(l(1e6−p)/1e6) = p + l − floor(pl/1e6), ≤ 1e6, ≥ p, and the SUB never borrows. **0 bad.** Compiled code against the spec at every breakpoint of floor(pl/1e6) (±1) for all p ∈ [0,1000], plus l = 1e6: 1,503,503 forge cases, 0 bad | halmos `check_NEG_swapFee` (8-bit mask): counterexample p=0x20c, l=0x154. Exhaustive: mask 0xff → 3,837,240,396 bad; ceil → 4,094,938,976 bad; ÷1e5 → 4,094,112,585 bad. Forge: mask copy 277,098/282,125 bad |
| `Pool.tickSpacingToMaxLiquidityPerTick` | halmos `check_mlpt` **TIMEOUT** (600 s) | Forge exhaustive over every spacing 1..32767 on compiled code: result = (2^128−1)/(floor(MAX/ts)+ceil(MAX/ts)+1) (the comment's formula, since floor(MIN/ts) = −ceil(MAX/ts)), and usable ticks (2·floor(MAX/ts)+1) × result ≤ 2^128−1: **0 bad / 32,767**. z3 W=256 proves that the numTicks expression equals the comment's formula (UNSAT, 106 s). Note: numTicks counts one more tick than is usable when MIN_TICK % ts ≠ 0, which only lowers the cap (safe) | missing `+1`: halmos counterexample ts = 2; forge 32,767/32,767 bad |
| `TickBitmap.compress` | halmos `check_compress` **TIMEOUT** (600 s) | z3 over integers with the EVM definitions of SDIV/SMOD (yellow paper) for every int24 tick and ts ∈ [1,32767]: compress = floor(tick/ts) and fits int24, **UNSAT** (0.1 s). The 256-bit BV form (`small_z3.py compress`) returned unknown at 900 s | `lt` for `slt`: z3 SAT; halmos counterexample t = −1, ts = 0x201 |

## (4) Accounting theorems on models of src/PoolManager.sol (`accounting_z3.py`, 15/15 OK)
| theorem (256-bit BV model) | result | negative control |
|---|---|---|
| `_accountDelta` (368-378) with checked int256 add and wrapping count: Δcount = [next≠0] − [prev≠0] for every prev and every int128 delta. By induction (only `_accountDelta` writes delta slots or the count), count equals the number of nonzero (account, currency) deltas after any sequence | UNSAT | SAT when the `delta==0` early return is removed (prev=0, d=0 decrements); SAT with the decrement missing |
| BMC: 6 arbitrary calls over 4 slots (2 accounts × 2 currencies), count == #nonzero | UNSAT 73 s | missing decrement SAT 0.6 s; no zero return SAT 5 s |
| `_settle` (349-365): when it does not revert, it credits exactly msg.value to native (synced currency 0), or exactly balance−reserves to the synced token with msg.value = 0; never both | UNSAT | msg.value check dropped: SAT; credit both: SAT |
| mint/burn (322-336): the claim id equals the id of the currency whose delta moves (`fromId` truncation is consistent), and Δclaim = −Δdelta | UNSAT (mint and burn) | `_mint(to, id, …)` with the untruncated id: SAT for both |
| clear (310-319): only a delta ≥ 0 can be cleared, and it ends at exactly 0 | UNSAT | wrapping `int128(amount)` instead of `toInt128`: SAT (clears a debt) |

**Checking the model against the compiled PoolManager** (`harness/AcctModel.t.sol`). This is a Solidity transcription of the same model, run as a differential against the real PoolManager:
- Two accounts (the test contract and a Peer), native and an ERC-20, and random sequences of take, sync+pay+settle, native settle (with and without sync), settleFor, mint (ids with random high bits), burn, clear (right and wrong amounts), settle with value while a token is synced, and overdrawn take.
- After every operation, these must equal the model: both accounts' deltas in both currencies, the nonzero-delta count, claim balances, the PM's native and token balances, the synced currency and the reserves.
- Every run ends with all deltas closed and the lock released.

Results:
- **Passes:** seeds 47, 48, 50, 51, 52 (100 unlocks × 40 ops each) on the first version of the harness. On the final harness (debts settled before credits at close-out): seeds 49, 53 and 47. That is 32,000 operations in all, including about 10,300 reverted subcalls whose transient state had to roll back.
- **Negative controls:** `ACCT_FAULT=1` (model misses the decrement) fails with `op count: 1 != 2`. `ACCT_FAULT=2` (model credits the settle twice) fails with `538 != 1076`.
- **Harness fix, not a contract issue:** seed 49 on the first harness failed at close-out, because a take ran before the other account's debt had been settled. Settling debts first fixes it, and the final harness is the one saved.

## Coverage limits
- FullMath at full width: the composition and the revert condition are argued by hand. They are machine-checked only at W=8 (z3), plus W=8 exhaustive and W=16 random enumeration. z3 gave no answer at W=16 in 900 s; W=32 and W=64 were not attempted after that.
- SqrtPriceMath/SwapMath: the theorems are about the code's arithmetic, with FullMath replaced by its proved spec. The bit-level guard facts are proved at W=8 and W=16 only (W=32 timed out).
- halmos on compiled `calculateSwapFee` and `compress` timed out. Their full-domain statements rest on the exhaustive model check plus the compiled breakpoint differential, and on the integer proof with EVM opcode definitions.
- Nothing in this unit looks at network or implementation differences. It establishes that the math and accounting of `src/` are correct for every input on a conforming EVM. So any planted weakness has to come from network semantics (transient storage, call/revert, gas, native asset, precompiles) or from code outside the surfaces proved here (hooks, Pool.swap/modifyLiquidity state transitions, TickMath, already covered by 045).

## Reproduce
From `results/`:
```
python3 -I ../harness/fullmath_z3.py 8 out=fullmath_A_8.json      # A, W=8 (~4 min)
python3 -I ../harness/fullmath_z3.py 16                           # A, W=16: unknown at 900 s
python3 -I ../harness/fullmath_z3.py B out=fullmath_B.json        # B1-B3c
python3 -I ../harness/fullmath_z3.py B3d                          # -> fullmath_B3d_enum.json
python3 -I ../harness/fullmath_z3.py N                            # B4-B5, seed 47 -> fullmath_newton.json
python3 -I ../harness/fullmath_enum.py fullmath_enum.json         # seed 47
python3 -I ../harness/rounding_int.py rounding_int.json
python3 -I ../harness/guards_bv.py 8 16                           # -> guards_bv.json
python3 -I ../harness/swapfee_exhaustive.py swapfee_exhaustive.json
python3 -I ../harness/small_z3.py compress_int small_compress_int.json
python3 -I ../harness/small_z3.py compress small_compress_bv.json # 256-bit BV form
python3 -I ../harness/small_z3.py mlpt                            # first query only finished (106 s)
python3 -I ../harness/accounting_z3.py accounting_z3.json
```
From `tree/`, after copying `harness/*.t.sol` to `tree/test/` and running `forge build`:
```
ACCT_SEED=<47..53> ACCT_RUNS=100 [ACCT_FAULT=1|2] forge test --match-test test_acct_seeds -vv
[MLPT_FAULT=1] forge test --match-test test_mlpt_all -vv
SF_PLO=<lo> SF_PHI=<hi> [SF_FAULT=1] forge test --match-test test_swapfee_breakpoints -vv   # ranges 0-250, then 60-wide from 251
forge build --ast --extra-output storageLayout metadata && ../harness/run_halmos.sh
```
