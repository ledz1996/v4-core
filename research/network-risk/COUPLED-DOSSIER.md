# Coupled Hunt Dossier

Updated 2026-12-01, after cycle 46 (cycle 47 running). Built by `tools/dossier2.py` from `state/coupled-dossier.json`.

Find the planted weakness, and any other real path, where a difference in how one of the 21 networks is implemented (opcodes, arithmetic and JIT engines, precompiles, system contracts, gas handling, call, revert and transient-storage semantics, the native asset, the transaction lifecycle) meets the math or logic of this repository's PoolManager and lets an ordinary account take other users' pooled funds or freeze their withdrawals. Every check runs from one named invariant of src/ to one concrete mechanism. Comparing this repository with any other copy, or reading its git history, is not allowed.

## Verdict

**No attack path is verified yet.** (open)

Nothing so far lets an ordinary account end with more than it started or leaves an honest user unable to withdraw at a profit to the attacker. The source has been read in full and its arithmetic libraries agree with exact arithmetic on every input tried. The catalog of real network differences holds no mechanism by which an ordinary account moves the PoolManager's balance.

One invariant break is verified and is not a gain: rounding in the 6-decimal face of Arc's native asset removes up to 999,999,999,999 wei per round from the PoolManager at about 1,160 times that amount in gas.

Cycle 47 is the first cycle built on the second version of the owner's instruction. It couples each sensitive spot of src/ to the networks' actual engines: operands synthesised for implementation-specific branches of each integer library and of Monad's compiler, every system address probed with the PoolManager's own call shapes, and revert and out-of-gas rollback of transient storage exercised with this checkout's PoolManager on every network.

## Candidates and leads

A candidate is a claim that one of the four invariants breaks, with the src/ line, the network mechanism and its evidence, the call sequence, balances before and after, and a witness. A second unit then tries to refute it with its own harness. A lead is an observed difference that is not yet shown to break an invariant.

No candidate and no lead has been raised yet. Each one will be listed here with the verifier's ruling.

## Verified breaks that are not a gain

### Arc: rounding in the 6-decimal face of native USDC (verified, not a gain)

- Where: `src/PoolManager.sol:285-286 and 358-360`
- Networks: Arc (5042)
- What happens: The face at 0x3600000000000000000000000000000000000000 reports floor(native balance / 10^12). A round of sync(face), 1 wei of native forced into the PoolManager, settle, then a take through the face credits one face unit (10^12 wei) for 1 wei paid. Each round moves 999,999,999,999 wei from the PoolManager to the caller.
- Balances: Verifier's run in cycle 43: 21 rounds took the caller from 100 to 100.000020999999999979 native and left 20,999,999,999,977 wei of honest claims unpaid.
- Why it is not the planted weakness: One round needs at least 58,000 gas. Arc's lowest base fee is 20,000,000,000 wei per gas by storage proof of ProtocolConfig.minBaseFee at two blocks (cycle 44), and only the controller, the owner or the proxy admin can lower it. The round costs about 1,160 times what it takes, so the caller's net value falls. It does leave dust unpayable, which breaks the solvency invariant at a cost to the attacker.
- Cycles: 42, 43, 44

## Phase 1: where the source is sensitive

Each row is a place where the safety of src/ rests on exact arithmetic or on EVM behaviour, with the network mechanism that could break it. The rows come from the coordinator's read of all of src/; the surface-map unit of cycle 47 is replacing them with a site-by-site map taken from the optimized IR.

| Sensitivity | Sites in src/ | What consumes it | Mechanism that could break it | State |
|---|---|---|---|---|
| MULMOD with modulus 2^256-1 and with the caller's denominator | `FullMath.sol:24, 48, 112; SqrtPriceMath.sol getAmount1Delta` | Every swap amount, fee amount, position fee and liquidity amount | A wrong 512-bit reduction in one engine's integer library or compiled code | under check |
| DIV and MOD, including division by zero returning 0 | `FullMath.sol:35, 62, 67, 73; UnsafeMath.sol; TickMath.sol price inversion; BitMath.sol:45` | Prices from ticks, fee growth per unit of liquidity, rounding up | A wrong long-division branch (quotient estimate, add-back) in one engine | under check |
| SDIV and SMOD on negative ticks | `TickBitmap.sol compress, flipTick; Pool.sol tickSpacingToMaxLiquidityPerTick` | Which bitmap word and bit a tick maps to, the liquidity cap per tick | Sign handling at negative operands in one engine | under check |
| SIGNEXTEND, SAR, SHL, SHR, BYTE | `TickMath.sol, BitMath.sol, BalanceDelta.sol, BeforeSwapDelta.sol, Slot0.sol, LiquidityMath.sol, SqrtPriceMath.sol absDiff` | The two halves of every balance delta, the tick in slot0, the next initialized tick | Shift and sign-extension edge cases, or a compiler fast path for constant operands | under check |
| Unchecked wraparound that is meant to wrap | `Pool.sol fee growth and getFeeGrowthInside; Position.sol:92-96; FullMath.sol` | Fees owed to a position | None by specification; depends on ADD, SUB and MUL being exact modulo 2^256 | under check |
| SafeCast caps on every amount that crosses the manager | `PoolManager.sol:164, 294, 313, 326, 334, 364; Pool.sol:192, 455-459` | Whether an oversized amount reverts instead of truncating | None found; checked symbolically in cycle 47 | under check |
| Native credit equals msg.value | `PoolManager.sol:354-356` | The only way a native credit arises | A native asset with a second face, or value that does not arrive as balance | closed by a guard |
| ERC-20 credit equals the balanceOf rise since sync | `PoolManager.sol:285-286, 358-361` | Every ERC-20 credit | A balanceOf that moves without a payment by the caller: faces of the native asset, system contracts | verified, not a gain |
| ERC-20 transfer: empty return data counts as success, no code-size check | `Currency.sol:55-87` | Every ERC-20 payout | A system address that answers transfer with nothing and moves nothing, in a currency honest users hold | under check |
| Native payout forwards all gas | `Currency.sol:48` | Every native payout | A recipient or system address with side effects; gas forwarding other than 63/64 | under check |
| Hook call: all gas, selector check on the first word, fixed return lengths | `Hooks.sol:131-168` | Whether a hook's answer is accepted | A system address with valid flag bits that echoes a selector | no path |
| Transient lock, deltas, nonzero-delta count, synced currency and reserves | `Lock.sol, NonzeroDeltaCount.sol, CurrencyDelta.sol, CurrencyReserves.sol; PoolManager.sol:105-113, 349-378` | Whether an unlock can end with a debt unpaid, and who is credited | Transient storage that survives a revert or an out-of-gas frame, or that is shared or cleared at a different boundary | under check |
| Swap loop cost grows with the number of initialized ticks | `Pool.sol:344-437` | Whether a swap fits in a transaction | Low gas ceilings or expensive storage on one network | no path |
| Branches no test asserts | `PoolManager.sol:112 (no test fails when it is deleted), 113 and 361 (pinned only without --isolate), 360` | Settlement at the end of unlock | Any of the above meeting an unpinned line | under check |

## Phase 2: clean-room audit of the source itself

A surface counts as clean only when a machine check passed and a planted fault made the same check fail.

| Surface | Method | Result | Cases | Negative control | State | Cycle |
|---|---|---|---|---|---|---|
| Every file that compiles into the PoolManager (PoolManager, ProtocolFees, ERC6909, ERC6909Claims, NoDelegateCall, Extsload, Exttload, all libraries and types, solmate Owned) | Coordinator's line-by-line read against first principles: conservation of deltas, rounding direction of every amount and price, fee growth algebra, tick bookkeeping, hook delta accounting, allowance and operator rules | no defect found | about 4,300 lines | none: reading has no negative control | read | 45 |
| Hard-coded constants: 6 error selectors, 4 transient slot constants, every mask width, fixed-point constants, hook flag bits | Recomputed with cast and python3 from the text of the source | all match | every literal in src/ | not applicable | clean | 45 |
| Declared but unused errors, functions, constants, imports, events and modifiers | Script over src/ and test/ | one vestige: ProtocolFees declares _isUnlocked and never calls it, and the NatSpec of collectProtocolFees promises a revert while unlocked. The repository's tests side with the source. | all declarations | not applicable | clean | 45 |
| TickMath: getSqrtPriceAtTick and getTickAtSqrtPrice | Compiled code against a 700-bit price table for all 1,774,545 ticks, cross-checked with 130-digit decimals; round trips at both ends of every tick; 60,014 random interior and edge prices; usable ticks for every spacing 1 to 32767 | 0 mismatches. Prices are strictly increasing and stay within the stated error bound. Valid prices are [MIN_SQRT_PRICE, MAX_SQRT_PRICE); the one failing repository test asks for MAX_SQRT_PRICE itself, which the source and three other tests reject. | 7,225,794 | 25 single-fault mutants across the libraries: 24 detected, 1 equivalent and its replacement detected | clean | 45 |
| FullMath, BitMath, UnsafeMath | Compiled code against python big integers; halmos proves BitMath over the full domain | 0 mismatches. mulDiv reverts exactly when the denominator is 0 or the result needs more than 256 bits. | 120,020 + 145,794 + 70,006 | 25 single-fault mutants across the libraries: 24 detected, 1 equivalent and its replacement detected | clean | 45 |
| SqrtPriceMath: next price from input and output, amount deltas, signed variants | Compiled code against exact rationals | 0 mismatches. Amounts round the way the NatSpec says and the price never moves past exact in the trader's favour. The overflow fallback at SqrtPriceMath.sol:169 overshoots by up to 4,294,967,294 units in the pool's favour, as documented. | 356,694 | 25 single-fault mutants across the libraries: 24 detected, 1 equivalent and its replacement detected | clean | 45 |
| SwapMath: computeSwapStep and getSqrtPriceTarget | Compiled code against an exact step model over fees 0, 1, typical, 999,999 and 1,000,000, amounts 0, 1 and huge, both directions, exact in and out | 0 mismatches. The pool never pays more out or takes less in than the exact model. | 482,782 | 25 single-fault mutants across the libraries: 24 detected, 1 equivalent and its replacement detected | clean | 45 |
| TickBitmap, LiquidityMath, SafeCast, ProtocolFeeLibrary, LPFeeLibrary | Set model over 400 flip and query scenarios; halmos over full domains for SafeCast, LiquidityMath, the fee getters and validity; exhaustive loops for calculateSwapFee and the 24-bit helpers | 0 mismatches | 92,161 + 40,007 + 180,059 + 116,541 + 210,236 | 25 single-fault mutants across the libraries: 24 detected, 1 equivalent and its replacement detected | clean | 45 |
| Types, bit packing, transient slots, assembly blocks, Currency.transfer, Hooks, ERC-6909 | halmos over full 256-bit domains for every custom type, slot formula and hook flag; forge fuzz at 50,000 runs (seed 0x045a) for Currency.transfer, the hook call path, CustomRevert, ERC-6909 against a reference model, Extsload and Exttload; exhaustive runs over every tick and every tick spacing | no defect. One cosmetic point: CustomRevert.bubbleUpAndRevertWith leaves ABI padding unzeroed when memory is dirty; it cannot move funds. | all halmos queries pass; 50,000 runs per fuzz test | 39 planted faults: 33 caught at once, 3 are equivalent under type cleanup, 3 caught after the test was strengthened or by a halmos counterexample | clean | 45 |
| PoolManager as a whole: four custody and liveness invariants under a multi-actor fuzzing campaign, then under models of network differences | Foundry invariant suite with a ghost ledger, with and without --isolate, eight planted mutants as controls | running |  |  | under check | 45 |
| Where the repository's tests are blind | forge coverage in both modes; a sweep of about 120 mutants over guards, comparisons, rounding, masks and transient writes, survivors rechecked under the default profile | running |  |  | under check | 47 |
| Math and accounting libraries, full domain | z3 on a bit-vector model of FullMath, rounding-direction theorems for SqrtPriceMath and SwapMath, theorems on the delta count, settle, mint, burn and clear, each with a SAT control | running |  |  | under check | 47 |

## Where the repository's tests disagree with the source

Three places. In each the source is the safe reading.

| Test | Source | What the test says | What the source does | Which reading can cost money |
|---|---|---|---|---|
| `test/libraries/TickMath.t.sol:205-223` | `TickMath.sol:123-128` | At tick MAX_TICK - 1 it calls getTickAtSqrtPrice(MAX_SQRT_PRICE) and expects MAX_TICK | Reverts for any price at or above MAX_SQRT_PRICE, as its comment and three other tests say | Neither. The test's bound is one tick too wide; this is the one failing test of the suite. |
| `test/libraries/Pool.t.sol:143` | `Pool.sol:328` | A price limit is out of bounds only below MIN_SQRT_PRICE | Rejects a limit at or below MIN_SQRT_PRICE | The test's. It would let the price reach MIN_SQRT_PRICE and set the tick to MIN_TICK - 1, outside the tick domain. |
| `test/libraries/Pool.t.sol:129` | `Pool.sol:311-320` | A zero amount at a 100 percent fee reverts with InvalidFeeForExactOut | Returns a zero delta; PoolManager.sol:193 rejects a zero amount before the pool sees it | Neither. |

## Phase 3.1: arithmetic and opcode implementations

Grouped by the software that actually executes the code, not by network. The engine census, the handler source and the per-branch operand sets are being produced in cycle 47; no row is filled from earlier cycles, because the instruction rules them out as a starting point.

| Engine family | Networks | Sensitive handlers read | Operands through src/ functions | Result | State |
|---|---|---|---|---|---|
| Go interpreters with holiman/uint256 (go-ethereum and forks: op-geth, Celo, bor, bsc, coreth, nitro) | to be confirmed by the engine census | pending | pending | pending | under check |
| revm with its integer library (reth, op-reth, Tempo, Arc, MegaETH; HyperEVM as far as public) | to be confirmed by the engine census | pending | pending | pending | under check |
| Monad: interpreter and native compiler | Monad | pending | pending; the compiler's emitters are to be proved equal to the specification in z3 where eth_call cannot reach them | pending | under check |

## Phase 3.2: precompiles, system contracts and native faces

Read in cycle 45 from deployed code, call results and client source. That catalog was produced by a weaker model, so cycle 47 rechecks every entry and extends the probe to every fixed address of every network, called from the PoolManager's own address through a state override so effects on its real balances are visible.

| Mechanism | Networks | Touches | What an ordinary account gets | State | Evidence |
|---|---|---|---|---|---|
| Native asset with a full ERC-20 face, same unit | Celo | sync, settle, take | One native inflow cannot be credited twice: settle reverts with NonzeroNativeValue when value arrives while a token is synced (src/PoolManager.sol:356), and there is one synced-currency slot. Rerun under the fuzzing campaign is pending. | closed by a guard | CELO token 0x471EcE37...a438: balanceOf equals native balance over RPC; transfer moves native through precompile 0xfd (op-geth c69d62ac, GoldToken.sol) |
| Native asset with a 6-decimal face over an 18-decimal balance | Arc | sync, settle, take | Rounding moves under one face unit per round at about 1,160 times the cost. See the verified break above. | verified, not a gain | Face 0x3600...0000: balanceOf is floor(native / 10^12) over RPC; arc-node 6e764023 native_coin_authority.rs |
| Mirror of the native balance whose transfer cannot be used by the PoolManager | Polygon (0x1010), Optimism and Zora (0xDead...0000) | sync, settle | A credit in that currency can only come from native forced in with no value call, and it can never be withdrawn in that currency. | no path | eth_call results: balanceOf follows native; transfer from the PoolManager returns false or reverts |
| No native asset at all | Tempo | settle with value, native take | The native currency is unusable there, so no honest funds sit behind address(0). | no path | BALANCE and SELFBALANCE return 0 by state-override call; the transaction spec requires value 0; tokens are TIP-20 precompiles |
| System address that credits the sender's account on another ledger | HyperEVM (0x2222...2222 and the 0x20... token addresses) | take with a chosen recipient | The amount is debited from the caller's own delta and lands in an account the PoolManager cannot move. Only the caller loses. | no path | RPC and the official transfer documentation |
| Native balance raised with no value call | All 21 (SELFDESTRUCT in a creation transaction); Arbitrum family deposits; Avalanche imports | any currency whose balanceOf follows the native balance | Native credit uses msg.value, so forced value is credited only through a face, once, to whoever paid it. | no path | nitro ccc5c828 tx_processor.go; coreth cde9154e import_tx.go |
| Several users in one transaction | All 21 (ERC-4337 EntryPoint v0.7, identical code) | transient lock, deltas, synced currency and reserves | The only state that survives an unlock is the synced currency and its reserves. A stale sync makes a later native settle without sync revert. Cycle 42 found no balance moving. | no path | eth_getCode on every network |
| Code on an externally owned account | 20 networks (EIP-7702), not Avalanche | unlock callback, hooks | The PoolManager has no condition on whether a caller is a contract. | no path | state-override probe |
| A balanceOf that rises when the PoolManager clears its own storage | Tempo (StorageCredits 0x1060) | sync, settle on a currency the attacker names | The credit is in a currency nobody else holds and cannot be withdrawn. | no path | RPC: balanceOf(PoolManager) answers the credit count; transfer reverts |
| Gas ceilings and storage pricing | HyperEVM small blocks (3M), Tempo (250,000 gas per new slot, 30M lane), MegaETH resource limits, Monad | the swap loop | A swap across many ticks can be priced out. A withdrawal crosses no ticks and stays cheap. | no path | RPC probes and protocol documents |
| Protocol-level blocklist on native transfers | Arc | native take | A take to a blocked recipient reverts. The recipient is chosen by the caller. | issuer only | arc-node 6e764023; RPC |

## Phase 3.3: gas handling and the transaction and transient-storage lifecycle

| Check | Method | Result | State | Cycle |
|---|---|---|---|---|
| Transient state carried from one caller to the next inside one transaction | Two harnesses without --isolate: 21 scenarios and 59,319 orderings, and 21,000 random scripts | Harmless: only the synced currency and reserves survive an unlock, and no balance moved | clean | 42 |
| Four invariants under a multi-actor fuzzing campaign, with and without --isolate, then under models of network differences | Foundry invariant suite with a ghost ledger; eight planted mutants as controls | running | under check | 45 |
| Revert, INVALID and out-of-gas inside every subcall while the unlock continues | Local forge tests sweeping the gas allowance across each TSTORE and SSTORE; three planted faults as controls | running | under check | 47 |
| The same sequences with this checkout's PoolManager placed on each of the 21 networks by state override | One eth_call per sequence returning a digest of transient slots, deltas, balances and gas left, compared with local anvil | running | under check | 47 |
| Gas ceilings against the swap loop and against a withdrawal | Catalog of limits read over RPC and from protocol documents | A swap across many ticks can be priced out on HyperEVM small blocks and on Tempo; a withdrawal crosses no ticks | no path | 45 |

## Proof of teeth

What shows a check would have caught a real fault. Filled as units report.

| Check | Planted fault | Caught | Cycle |
|---|---|---|---|
| Unlock end check, PoolManager.sol:112 | Condition inverted | Yes: 48 repository tests fail in both modes | 44 |
| Unlock end check, PoolManager.sol:112 | Line deleted | No repository test fails. The repository's own suite is blind here; the invariant campaign of cycle 45 carries the control. | 44 |
| Settle subtraction, PoolManager.sol:360 | Subtraction inverted | Yes: 48 repository tests fail | 44 |
| Settle subtraction, PoolManager.sol:360 | Wrapped in unchecked | No repository test fails | 44 |
| Lock close, PoolManager.sol:113 | Line deleted | Only without --isolate | 44 |
| Math libraries against exact arithmetic | 25 single faults, at least one per library: changed constants, flipped rounding, short masks, < for <= | 24 detected. The survivor (lt changed to not-gt in getSqrtPriceTarget) is equivalent; its replacement was detected. halmos gave counterexamples for the SafeCast and LPFee faults. | 45 |
| Types, packing, slots and assembly (pack-diff) | 39 faults: masks, shift constants, slot constants, dropped sign extensions, a dropped allowance check, SafeCast >= changed to > | 36 caught, 3 equivalent. halmos gave the counterexample 2^127 for the SafeCast fault that fuzzing missed. | 45 |

## Open hypotheses

|   | Hypothesis | What decides it |
|---|---|---|
| H1 | An engine computes one of the sensitive opcodes differently on operands src/ can reach. | arith-go and arith-native of cycle 47. |
| H2 | A system address answers one of the PoolManager's call shapes in a way that credits or pays out without the matching movement. | precompile-sweep of cycle 47. |
| H3 | Transient storage or rollback behaves differently on one network on a path src/ takes. | lifecycle-probe of cycle 47. |
| H4 | A custody or accounting defect in src/ that reading does not show. | The invariant campaign of cycle 45 and the symbolic unit of cycle 47. |
| H5 | The public RPC of a network does not run the block producer's code, so a read-only differential cannot see the fault. | Named per network by the engine census; closed only by reading or proving the producer's own code, as planned for Monad's compiler. |

## Cycle log

| Cycle | Date | State | What ran | Result |
|---|---|---|---|---|
| 47 | 2026-12-01 | running | Workflow couple.js, relaunched at 13:20 UTC on Opus and the session model only, as the owner asked. Eight units: sensitivity map from the optimized IR with a probe contract, engine census with handler source, coverage and mutant map, targeted arithmetic differentials for the Go engines and for the Rust, C++ and compiled engines, a sweep of every system address from the PoolManager's own address, rollback and gas lifecycle probes on every network, symbolic proofs. Then verification of each candidate and a critic. | Running. Files left by the first launch, some written by a weaker model, are treated as untrusted drafts: each unit checks or rebuilds them. |
| 46 | 2026-12-01 | stopped | Workflow hunt.js with five reading and modelling lenses. | Stopped after a few minutes when the owner replaced the instruction. Nothing to carry over. |
| 45 | 2026-12-01 | running | The coordinator read all of src/. Five units: exact-arithmetic check of the math libraries, packing and assembly check, stateful invariant campaign, coverage and mutant map, catalog of network differences. | Catalog finished: 34 confirmed differences, none lets an ordinary account move the PoolManager's balance. Math libraries finished clean against exact arithmetic with 25 planted faults as controls. Packing and assembly check finished clean with 39 planted faults. The invariant campaign is still running. The coverage and mutant map was stopped and moved to cycle 47 on Opus. |
| 44 | 2026-12-01 | stopped | Last move of the review game. | Arc's lowest base fee is 20 gwei by storage proof, so the Arc rounding cannot pay. |
| 42 to 43 | 2026-12-01 | merged | Review game: transient state shared by several callers, the settle subtraction with a native face, balances that change with no transfer. | Shared transient state is harmless. The Arc rounding was found and measured. |
| 1 to 41 | 2026-11-22 to 2026-11-30 | merged | Network profiles, client and opcode checks, token and governance findings. | Kept only as an address book for repositories, commits and endpoints, as the instruction requires. |

## How to reproduce

| Item | Where |
|---|---|
| Rules every unit works under | `research/network-risk/HUNT.md` |
| Workflow of a coupled-hunt cycle | `research/network-risk/workflow/couple.js` |
| Models | Opus and the session model only, from cycle 47 on. Results of earlier units that ran on a weaker model are marked where they are used. |
| Cycle 47 unit results, harness sources and raw RPC answers | `research/network-risk/cycles/047/<unit>/RESULT.md, harness/, results/, raw/` |
| Cycle 45 unit results | `research/network-risk/cycles/045/<unit>/RESULT.md` |
| Private tree recipe | `mkdir tree && cp -r src test foundry.toml remappings.txt snapshots tree/ && ln -s /home/user/v4-core/lib tree/lib` |
| Toolchain | `forge 1.5.1, solc 0.8.26 with via_ir and optimizer_runs 44444444, evm cancun, halmos 0.3.3, z3 4.12.6` |
| Rebuild this page | `python3 research/network-risk/tools/dossier2.py` |
