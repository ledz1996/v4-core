# surface-map (cycle 47): RESULT

No break of the four invariants on unmodified src/ was found or claimed. Cycle-47 rerun reproduced every deliverable: sensitivity.json (86 sites, 30 unchecked blocks), opcode histogram of the 24009-byte runtime, 72-function SrcProbe (37,769 differential eth_calls, 0 mismatches, 10 planted faults caught), five mulDiv IR clones (100000 cases each, 0 mismatches, 3 planted faults caught), PoolManager runtime at scratch address 0x5FbDB2315678afecb367f032d93F642f64180aa3 (owner = slot 0, value 0x...0c0de0).

No candidates. No leads, six residuals.

## Deliverables
* **sensitivity.json**: sensitivity.json (86 sites with src file:line, IR expression/function, operand sources and ranges, consumer, balance/price/delta/revert fed, why unchecked/wrapping is safe, engine sensitivity); results/ir/ir_sites.json (366 IR-level sites with enclosing IR function/dispatcher case); results/ir/opcode_counts.json + opcode_counts.asm (python opcode walk skipping PUSH data, CBOR trailer excluded)
* **ir artefacts**: results/ir/PoolManager.irOptimized.yul (+ .stripped.yul), PoolManager.deployedBytecode.hex, PoolManager.methodIdentifiers.json, PoolManager.creationBytecode.hex
* **probe**: harness/SrcProbe.sol; results/SrcProbe.runtime.hex (13,544 bytes), SrcProbe.abi.json, SrcProbe.methodIdentifiers.json, README.md (selector table, one example each, python expected values, live eth_call agreement: 0 DIFF), curl/*.json (exact eth_call bodies with state override)
* **poolmanager runtime**: results/PoolManager.runtime.0x5FbDB2315678afecb367f032d93F642f64180aa3.hex (24009 bytes; immutable address at runtime bytes 13618..13637); owner storage slot 0; layout in results/PoolManager.storageLayout.json; override test: initialize succeeds at the scratch address, reverts DelegateCallNotAllowed (0x0d89438e) at any other address

## Runtime facts
{"codesize": 24009, "cbor_trailer_bytes": 12, "opcodes_used_not_in_cancun_baseline": ["TLOAD 20", "TSTORE 9", "MCOPY 2", "PUSH0 307"], "external_calls": "CALL x4 (unlock callback, native transfer, ERC20 transfer, hook), STATICCALL x1 (balanceOf); no DELEGATECALL/CREATE/SELFDESTRUCT/ADDMOD/EXP", "mulmod": 13, "sdiv_smod_byte": "4/3/2"}

## Clean
* **FullMath.mulDiv / mulDivRoundingUp and the five mulDiv clones in the optimized PoolManager IR**
  * method: probe differential vs python bigint spec + op-for-op python transcription of IR clones (Q128, 1e6, Q96, a<<96/d, generic) incl. inverse of 15625
  * cases: mulDiv/mulDivRoundingUp 400 each live; 100000 per clone offline; 0 mismatches
  * negative control: ref off-by-one (mulDiv): 300/400 mismatches; clone with inverse^1: 7011/100000, Q96 shift 95: 45962/100000, generic without twos handling: 38611/100000
* **SqrtPriceMath (all 9 functions incl. signed helpers, absDiff) and SwapMath (computeSwapStep, getSqrtPriceTarget)**
  * method: probe differential vs python spec-level reference (explicit overflow->revert), edge-weighted random inputs, seed 47
  * cases: 400 per function (live eth_call), 0 mismatches after two reference bugs were corrected against source semantics (checked add in fallback; div-by-zero convention, see lead L-01)
  * negative control: planted getAmount1Delta rounding flip: 382/400; computeSwapStep fee dropped: 301/400; getSqrtPriceTarget always-max: 192/400
* **TickMath getSqrtPriceAtTick / getTickAtSqrtPrice and the 20 Q128 constants**
  * method: constants recomputed with 120-digit Decimal and compared to literals parsed from src; 1209 ticks vs Decimal sqrt(1.0001^t) (abs error <=2 at small prices, relative <1e-18), round trip, range predicate, floor property getSqrt(t)<=p<getSqrt(t+1) on 1208 prices
  * cases: 20 constants + 1209 ticks + 1208 prices, 0 mismatches
  * negative control: one bit flipped in constant index 7: detected (only index 7 differs)
* **TickBitmap (compress, position, flipTick, nextInitializedTickWithinOneWord) and BitMath msb/lsb**
  * method: flipThenNext one-shot eth_call vs python bitmap model (400 random spacing/flip/query cases incl. spacing 32767 and MIN/MAX ticks, misalignment revert); msb/lsb exhaustive on 1272 values built from every bit position
  * cases: 400 + 1272x2 + 400 compress + 400 position, 0 mismatches
  * negative control: compress with truncating division: 144/400; msb replaced by lsb: 357/400
* **bit packing and casts: Slot0 getters/setters, BalanceDelta/BeforeSwapDelta, Position key, CurrencyDelta slot, SafeCast x6, LiquidityMath.addDelta, Protocol/LP fee libraries, tickSpacingToMaxLiquidityPerTick, Hooks flag helpers, Currency id helpers**
  * method: probe differential vs python bit model / keccak256 (pure python implementation checked against the empty-string vector)
  * cases: ~400 per function, 0 mismatches; transient slot constants equal keccak256(name)-1 for Unlocked, NonzeroDeltaCount, ReservesOf, Currency
  * negative control: slot0Tick without sign extension: 202/400; balanceDelta amount1 unsigned: 196/400; calculateSwapFee without subtraction: 200/400; addDelta with widened bound: 5/400

* **zero-liquidity paths of the SqrtPriceMath next-price functions (former lead L-01, closed)**
  * method: source reachability (the only non-test callers of getNextSqrtPriceFromAmount1RoundingDown/Amount0RoundingUp are getNextSqrtPriceFromInput SqrtPriceMath.sol:147-148 and getNextSqrtPriceFromOutput :176-177, each behind the liquidity==0 guard :135-143 / :164-172; their only callers are SwapMath.sol:78,98) plus local eth_call through the probe
  * cases: 8 eth_calls (p=77777614642888659436862116758996696582903814467, L=0, a=9, both flags): both entry points revert InvalidPriceOrLiquidity 0x4f2461b8; computeSwapStep with L=0 covered in the 400-case selftest, 0 mismatches (results/l01_check.json)
  * negative control: the unguarded internal functions called directly in the same run return the unsafe values (p unchanged for Amount1RoundingDown add=false; 0 for Amount0RoundingUp add=true)

## Leads
None. (L-01 of the earlier draft was closed above.)

## Residual
* R-1: the PoolManager executes optimizer clones of FullMath/SqrtPriceMath code; only the five mulDiv clones were transcribed and checked. The remaining IR (swap loop, nextInitializedTick lsb inlining, modifyLiquidity inline updateTick) was read against the source by hand with no machine check; a differential against the deployed-at-scratch runtime is the next step (eth_call with a code override at the caller carrying an unlockCallback).
* R-2: Currency.transfer (src/types/Currency.sol:40-88) treats a call that succeeds with empty returndata as success and has no extcodesize check; take() can therefore "pay out" a currency with no code or whose address is a system contract/precompile returning empty data. sync()/settle() use a checked staticcall (revert on empty returndata) so such a currency cannot be credited. No observation on any network yet; the per-network question is which low addresses/system contracts answer a 68-byte transfer call with empty data or with a 32-byte 1.
* R-3: Pool.swap protocol-fee subtraction (Pool.sol:395, unchecked step.feeAmount -= delta) is argued safe algebraically (delta <= feeAmount) but not solver-checked.
* R-4: transient storage semantics (rollback on reverted/OOG subcalls, clearing at transaction end, TLOAD in STATICCALL) underpin invariant 4; this unit only lists the 20 TLOAD / 9 TSTORE sites and their assumptions (sensitivity.json S-T-01..05). No network was probed.
* R-5: Pool.swap loop gas (S-G-01) bounded analytically only (about 6,932 words at spacing 1 plus initialized ticks); no gas measurement was made.
* R-6: eth_call batches with the 27 KB code override exceed anvil default 2 MB body limit above ~30 calls; other nodes were not tried (no external RPC used in this unit).


## What was rebuilt and what was checked and kept (this run)
* Rebuilt: tree/ re-copied (src identical to checkout, diff -r empty); forge build and every forge inspect artefact under results/ir/; opcode_counts; ir_sites.json; SrcProbe runtime/abi/selectors; anvil deployment, PoolManager runtime hex and owner slot read; selftest.json (seed 47, 37,769 calls); curl bodies and answers; README.md (73 rows, 0 diff); ir_clone_check.json (seed 47); sensitivity.json (regenerated, every line re-anchored against tree/src). Full log: raw/run_all.rerun.log.
* Checked and kept: harness/SrcProbe.sol (read in full, imports src unchanged); python references (independent bigint models); ir_clone_check transcription spot-checked against fun_mulDiv_40430 in the new IR (inverse of 15625 recomputed and present); sensitivity text for Pool.swap, SwapMath, SqrtPriceMath, FullMath, Currency, CurrencyReserves/Delta, NonzeroDeltaCount, Lock, Hooks.callHook re-read against the source; residuals R-1..R-6.
* Changed: L-01 closed (harness/l01_check.py, results/l01_check.json).

## Commands and seeds
harness/run_all.sh (all steps); seeds: selftest.py --seed 47, ir_clone_check.py --seed 47; anvil 1.5.1-stable (b0a9dd9) --hardfork cancun on 127.0.0.1:18547/18548; forge 1.5.1-stable; solc 0.8.26 via foundry; no external network or RPC used

Re-run: `bash harness/run_all.sh` from this directory; then `anvil --port 18549 --hardfork cancun` and `python3 -I harness/l01_check.py http://127.0.0.1:18549`.
