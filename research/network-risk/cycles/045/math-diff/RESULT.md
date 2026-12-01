# math-diff: arithmetic libraries vs. a specification derived from the mathematics

No discrepancy in src/libraries favours the caller, and none breaks the four invariants. Every target library matches its mathematical specification under the default profile (solc 0.8.26, via_ir, runs 44444444, cancun). The planted weakness is not in these 13 libraries' arithmetic.

## Method
- Subject: the compiled library code, wrapped by `harness/H.sol` (external pass-throughs only), run by forge in the private tree `tree/`.
- Spec: Python big-integer or `Fraction` arithmetic written from the definitions (`harness/spec_*.py`). The I/O helper is `harness/mdio.py`: Python writes the ABI rows, the generic runner `Run.t.sol:test_run` calls H once per row and dumps the status and return data, and Python checks the output.
- Full-domain checks: halmos (`harness/Halmos.t.sol`), and exhaustive Solidity loops (`Run.t.sol:test_exhaust`, `test_tickBulk`).
- Seed 45 for every script. Commands, run from `harness/`: `python3 spec_tickmath.py 45`, `spec_fullmath.py 45`, `spec_sqrtprice.py 45`, `spec_swapmath.py 45`, `spec_misc.py 45`, `python3 mutate.py`. The other two commands run in `tree/`: `MD_EXHAUST=true forge test --match-test test_exhaust`, and `forge build --ast --extra-output storageLayout metadata --force && halmos --contract HalmosMD --match-test '^check_(to|add|div|msb|lsb|protocolFeeGetters|lpFee|position|compress|target|absDiff|usable)' --solver-timeout-assertion 300000`.

## Proven clean (cases, failures = 0)
- **TickMath** (9,000,339 checks):
  - `getSqrtPriceAtTick` was checked for all 1,774,545 ticks against a 700-bit table, cross-checked against 130-digit Decimal at 50 ticks. Let E = true/2^128 + true^2/2^224 (in Q96 units). The stated bound is `-E <= code - true <= 1 + 2E`; the observed values are 0.28E and 1 + 1.23E. In relative terms the error lies in [-4.1e-34, +2.3e-10], and the top of that range is the 1-unit round-up at MIN_TICK.
  - The price is strictly increasing in the tick.
  - For every t, `tickAt(price(t)) == t` (t < MAX) and `tickAt(price(t)-1) == t-1` (t > MIN).
  - 60,014 random, midpoint, log-uniform, near-true-price and out-of-range prices give the greatest t with price(t) <= p, using the code's price table. Against the true-price table, 1,234 of them disagree.
  - The reverts are exact: InvalidTick for |t| > 887272, InvalidSqrtPrice for p < MIN_SQRT_PRICE or p >= MAX_SQRT_PRICE.
  - The constants equal price(MIN_TICK) and price(MAX_TICK), and MIN_TICK/MAX_TICK = ∓floor(128·log_1.0001 2). maxUsableTick and minUsableTick are correct for every spacing 1..32767, and spacing 0 panics.
- **FullMath**: 120,020 checks. 30,426 of the non-reverting cases have a 512-bit product. A call reverts exactly when d = 0 or the result is >= 2^256.
- **BitMath**: 145,794 checks (all 1-bit and 2-bit inputs plus random). halmos proves msb and lsb over the full 256-bit domain.
- **SqrtPriceMath** (356,694 checks):
  - getAmount0Delta and getAmount1Delta are exactly floor or ceil of the rational value. The signed variants round down when the caller receives and up when the caller pays. absDiff is exact.
  - The next-price functions are exact ceil (amount0 remove, and amount0 add in the precise branch) or exact floor (amount1). Their reverts happen exactly where the mathematics forces them.
  - The Input and Output wrappers never move the price past the exact price in the trader's favour.
- **SwapMath**: 482,782 checks, including a grid of fees {0, 1, 100, 500, 3000, 1e4, 1e5, 5e5, 999999, 1e6} × amounts {0, 1, 2, 1e18, 2^255-1, -2^255, …} × both directions × exact in/out. All of these hold:
  - On exact input, amountIn + fee <= the specified amount. On exact output, amountOut <= the specified amount.
  - amountIn >= the exact input and amountOut <= the exact output for the realised move.
  - The fee is at least f/1e6 of the gross input, and the price ends within [current, target].
  - Exact-out at a 1e6 fee always reverts (1,353 cases).

  halmos proves getSqrtPriceTarget.
- **TickBitmap**: 92,161 checks. They cover 400 flip/query scenarios against a set model, with spacings 1, 10, 60, 200, 32767 and random, at word edges and the ends of the domain, plus misaligned-flip reverts. halmos proves position over all int24.
- **LiquidityMath, SafeCast (all 6), UnsafeMath.divRoundingUp, LPFeeLibrary, ProtocolFeeLibrary getters and isValid**: halmos PASS over the full domain, plus vectors.
- **calculateSwapFee**: exhaustive over l in [0, 1e6] for 23 protocol fees, including 0 and 1000, plus 38,000 vectors. It equals p + ceil(l(1e6-p)/1e6) <= 1e6.
- **Fee and position loop**: exhaustive over all 2^24 inputs, 0 bad.
- **Constants**: MAX_PROTOCOL_FEE = 1000; DYNAMIC 0x800000, OVERRIDE 0x400000, mask 0xBFFFFF; MAX_LP_FEE 1e6; Q96 and Q128.

## Observations (not exploitable)
1. **SqrtPriceMath.sol:169**: in the overflow fallback of getNextSqrtPriceFromAmount0RoundingUp (add), the result exceeds ceil(exact) by up to 4,294,967,294 units (556 cases). It is always >= exact, so it favours the pool. This is the approximation the NatSpec documents, and it needs amount·S >= 2^256.
2. **SqrtPriceMath.sol:221**: getNextSqrtPriceFromAmount1RoundingDown with L = 0, add = false and amount <= 2^160-1 returns S unchanged, because the division by zero gives 0. It is unreachable: both wrappers revert on L = 0, and SwapMath never calls them when L = 0.
3. **ProtocolFeeLibrary.sol:39**: calculateSwapFee masks the protocol fee to 12 bits, so 4096 behaves as 0. This only matters outside the domain that isValidProtocolFee allows.
4. **UnsafeMath.simpleMulDiv** wraps mod 2^256. This matches its NatSpec ("unchecked").

## TickMath at the ends of the price domain
- The source accepts sqrt prices in [MIN_SQRT_PRICE, MAX_SQRT_PRICE). MAX_SQRT_PRICE = price(MAX_TICK) itself reverts.
- Its comment at lines 123–124 says this is deliberate ("second inequality must be >= because the price can never reach the price at the max tick"). The repository's own tests agree: `test_getTickAtSqrtPrice_throwsForTooHigh`, `test_fuzz_getTickAtSqrtPrice_throwsForInvalid`, and `isValidPriceClosestToMaxTick` (MAX-1 → MAX_TICK-1).
- `test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation` bounds the tick to MAX_TICK-1 and then asserts tickAt(price(tick+1)), which is tickAt(MAX_SQRT_PRICE). The test is wrong; the source is consistent.
- At the low end, MIN_SQRT_PRICE is valid and maps to MIN_TICK.

## Pool.t.sol versus the source
- **Zero amount at a 100% fee** (Pool.t.sol:129 vs Pool.sol:311-320):
  - The test expects InvalidFeeForExactOut when `amountSpecified >= 0 && swapFee == MAX_LP_FEE`.
  - The source reverts only for `amountSpecified > 0` (with `swapFee >= MAX_SWAP_FEE`), and returns a zero delta for 0.
  - Neither reading costs money: a zero swap changes nothing, PoolManager.sol:193 rejects 0 anyway, and exact-out at 1e6 would revert in computeSwapStep (division by zero, machine-checked).
- **Price limit at the minimum** (Pool.t.sol:143 vs Pool.sol:328):
  - The test treats only `limit < MIN_SQRT_PRICE` as out of bounds. The source rejects `limit <= MIN_SQRT_PRICE`.
  - In the test, limit == MIN falls through with no swap and no assertion.
  - The test's reading is the risky one. It would let a zeroForOne swap reach price == MIN_SQRT_PRICE and, on crossing MIN_TICK, set slot0.tick = MIN_TICK-1. That tick is outside [MIN_TICK, MAX_TICK], so later TickMath or bitmap use could revert, leaving the pool stuck.
  - The source's `<=` matches its own comment ("Swaps can never occur at MIN_TICK").

## Negative controls (`res_mutants.json`)
- 24 of 25 single-fault mutants in `tree_mut` were detected, with at least one per library. They include:
  - a hex digit in a TickMath ratio constant (caught by the tight bound), MAX_SQRT_PRICE+1, and `<=`→`<` in tickHi;
  - BitMath mask and lookup digit; FullMath rounding and Newton step;
  - SqrtPriceMath rounding in a0, a1 and next1, and the next0 comparison; SwapMath fee rounding and the comparison;
  - LiquidityMath shift; SafeCast `>=`→`>`; TickBitmap mask and compress;
  - the fee threshold and rounding; LPFee `<=` and the mask; Q96.
- The one survivor, `swap_target` (lt→!gt), is an equivalent mutant: it differs only when next == limit, where both choices return the same value. Its replacement, `swap_target2`, is detected.
- halmos negative control: with a SafeCast `>=`→`>` mutant and an LPFee mask 0xBFFFFE mutant, halmos returns counterexamples (0x8000…0 and 0x400001).

## Not covered
- halmos TIMEOUT on `check_compress` and `check_usableTicks` (sdiv is nonlinear). These are covered by vectors instead: all 32,767 spacings for usable ticks, and 30,000 random compress cases plus the bitmap scenarios.
- halmos was not run on calculateSwapFee (the solver hung). That function is covered by the exhaustive loop above.
- Pool.sol, PoolManager and how the libraries are combined there, and any behaviour that differs on a non-EVM network, were out of scope for this unit.
