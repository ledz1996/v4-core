# Coupled Hunt Dossier

Updated 2026-12-01, after cycle 46 (cycle 47: 4 of 8 units reported). Built by `tools/dossier2.py` from `state/coupled-dossier.json`.

Find the planted weakness, and any other real path, where a difference in how one of the 21 networks is implemented (opcodes, arithmetic and JIT engines, precompiles, system contracts, gas handling, call, revert and transient-storage semantics, the native asset, the transaction lifecycle) meets the math or logic of this repository's PoolManager and lets an ordinary account take other users' pooled funds or freeze their withdrawals. Every check runs from one named invariant of src/ to one concrete mechanism. Comparing this repository with any other copy, or reading its git history, is not allowed.

## Verdict

**No attack path is verified yet.** (open)

Nothing so far lets an ordinary account end with more than it started, and nothing leaves an honest user unable to withdraw at a profit to the attacker. The source has been read in full, its arithmetic libraries agree with exact arithmetic on every input tried, and a multi-actor invariant campaign of 510,000 calls held all four invariants on the unmodified source while catching 15 of 15 planted faults.

One invariant break is verified and is not a gain: rounding in the 6-decimal face of Arc's native asset removes under 10^12 wei (under one millionth of a USDC) per round from the PoolManager, at about 1,160 times that amount in gas. Cycle 47 reproduced it on live Arc state by eth_call with this checkout's PoolManager.

Cycle 47 so far: every one of 3,083 fixed system addresses on the 21 networks was called from the PoolManager's own address and none pays out a currency honest users hold without the matching movement. Revert and out-of-gas rollback of transient storage gave identical state on all 21 networks. The 21 networks reduce to 13 interpreter cores and 8 integer libraries. Still to come: the arithmetic differentials against those libraries, the proof work on Monad's compiler, the symbolic proofs and the coverage and mutant map.

## Candidates and leads

A candidate is a claim that one of the four invariants breaks, with the src/ line, the network mechanism and its evidence, the call sequence, balances before and after, and a witness. A second unit then tries to refute it with its own harness. A lead is an observed difference that is not yet shown to break an invariant.

| Item | Kind | src/ line | Network mechanism | Status | Why | Cycle |
|---|---|---|---|---|---|---|
| Arc: sub-unit native forced in is credited as a full face unit | candidate | `PoolManager.sol:285, 358-360; Currency.sol:73, 94` | Arc's USDC face 0x3600...0000 reports floor(native / 10^12) | verified, not a gain | Same mechanism as the verified break below, reproduced in cycle 47 by eth_call on live Arc. Gain under 10^12 wei per run, below gas. The cycle 47 verifier has not ruled yet. | 47 |
| Monad: blocks run compiled x86 code, eth_call only interprets | lead | `FullMath.sol, SqrtPriceMath.sol, TickMath.sol; every TSTORE path` | category-labs/monad v0.16.7 2690448: cmd/monad/main.cpp:488 runs the VM in Dual mode, category/rpc/monad_executor.cpp:1309 in InterpreterOnly mode | under check | No read-only probe can see the compiled path. The arith-native unit reads the emitter and runtime/math.S against the specification with operands from src/. | 47 |
| Native faces whose balanceOf follows native forced in | lead | `PoolManager.sol:279-365` | OP and Zora 0xDead...0000, Polygon 0x1010, Celo CELO | no path | Transfers from the PoolManager revert (OP, Zora) or return false (Polygon), so a credit cannot leave. Celo's face is 18 decimals and the scenario shows zero gain. | 47 |
| A stale sync blocks a later native settle in the same transaction | lead | `PoolManager.sol:279-288, 104-114, 356` | Any network; needs two users in one transaction (ERC-4337 bundle or a batching contract) | no path | sync needs no unlock and survives it. A later settle with value that does not sync the native currency first reverts with NonzeroNativeValue. The victim's transaction part fails, funds stay with the victim, withdrawals are unaffected. Reproduced by cycles/045/invariants/harness/SharedTxNativeDoS.t.sol. | 45 |

## Verified breaks that are not a gain

### Arc: rounding in the 6-decimal face of native USDC (verified, not a gain)

- Where: `src/PoolManager.sol:285-286 and 358-360`
- Networks: Arc (5042)
- What happens: The face at 0x3600000000000000000000000000000000000000 reports floor(native balance / 10^12). A round of sync(face), 1 wei of native forced into the PoolManager, settle, then a take through the face credits one face unit (10^12 wei) for 1 wei paid. Each round moves 999,999,999,999 wei from the PoolManager to the caller.
- Balances: Verifier's run in cycle 43: 21 rounds took the caller from 100 to 100.000020999999999979 native and left 20,999,999,999,977 wei of honest claims unpaid.
- Why it is not the planted weakness: One round needs at least 58,000 gas. Arc's lowest base fee is 20,000,000,000 wei per gas by storage proof of ProtocolConfig.minBaseFee at two blocks (cycle 44), and only the controller, the owner or the proxy admin can lower it. The round costs about 1,160 times what it takes, so the caller's net value falls. It does leave dust unpayable, which breaks the solvency invariant at a cost to the attacker.
- Reproduced in cycle 47: By eth_call on live Arc (blocks 0x2085fa1 to 0x2085fab) with this checkout's PoolManager created inside the call. An honest claim of 1.5e18 + 777,000,000,001 wei: the caller forces in 222,999,999,999 wei, nets 777,000,000,001 wei, and the honest full withdrawal then reverts. Controls: one wei short credits 0 and the honest user withdraws in full; the same scenario on Celo's 18-decimal face nets 0.
- Cycles: 42, 43, 44, 47

## Phase 1: where the source is sensitive

Each row is a place where the safety of src/ rests on exact arithmetic or on EVM behaviour, with the network mechanism that could break it. The surface-map unit of cycle 47 backed the rows with a site-by-site map from this checkout's optimized IR: 86 annotated source sites, 30 unchecked blocks and 366 IR sites (cycles/047/surface-map/sensitivity.json). The 24,009-byte runtime holds 10,411 instructions: MULMOD 13, SDIV 4, SMOD 3, BYTE 2, TLOAD 20, TSTORE 9, MCOPY 2, PUSH0 307, CALL 4, STATICCALL 1. ADDMOD, EXP, DELEGATECALL, CREATE and SELFDESTRUCT do not occur. A 72-function probe contract over the libraries answered 37,769 calls with 0 mismatches against independent big-integer references and caught 10 of 10 planted faults.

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
| ERC-20 transfer: empty return data counts as success, no code-size check | `Currency.sol:55-87` | Every ERC-20 payout | Checked in cycle 47 on 3,083 fixed addresses: only 0x01, 0x100 and code-less addresses accept a transfer and move nothing, and their balanceOf reverts, so they can never be credited | no path |
| Native payout forwards all gas | `Currency.sol:48` | Every native payout | MegaETH forwards 98/100 and Monad charges 10,095 for a cold call; every subcall in src/ bubbles failure, so less gas can only revert the caller's own transaction | no path |
| Hook call: all gas, selector check on the first word, fixed return lengths | `Hooks.sol:131-168` | Whether a hook's answer is accepted | A system address with valid flag bits that echoes a selector | no path |
| Transient lock, deltas, nonzero-delta count, synced currency and reserves | `Lock.sol, NonzeroDeltaCount.sol, CurrencyDelta.sol, CurrencyReserves.sol; PoolManager.sol:105-113, 349-378` | Whether an unlock can end with a debt unpaid, and who is credited | None found: identical state on all 21 networks across reverted and out-of-gas subcalls (cycle 47); every client's reset and rollback code located | clean |
| Swap loop cost grows with the number of initialized ticks | `Pool.sol:344-437` | Whether a swap fits in a transaction | Low gas ceilings or expensive storage on one network | no path |
| Branches no test asserts | `PoolManager.sol:112 (no test fails when it is deleted), 113 and 361 (pinned only without --isolate), 360` | Settlement at the end of unlock | The invariant campaign of cycle 45 pins lines 112, 113 and the settle path with planted faults; the full mutant map is running in cycle 47 | under check |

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
| PoolManager as a whole: four custody and liveness invariants under a multi-actor fuzzing campaign, then under models of network differences | Foundry invariant suite with a ghost ledger and independent reference math (OpenZeppelin mulDiv), an attacker interpreter with 24 kinds of operation, three hooks with all 14 flags, honest LP, swapper and claim holder. Seeds 0x45, 0x1, 0x2024, 0xbeef, 0xc0ffee, with and without --isolate, protocol fee on and off | All four invariants hold with a dust bound of 0. Honest operations matched the reference math exactly. Branch coverage reached: PoolManager.sol 17 of 22, Pool.sol 49 of 53 | 8,500 runs, 510,000 calls at depth 60 | 15 planted faults, 15 caught | clean | 45 |
| The library code as the PoolManager actually runs it | surface-map probe: 72 library functions compiled from src/ and called on local anvil, and the five optimizer clones of mulDiv in the PoolManager's IR transcribed operation by operation | 0 mismatches | 37,769 calls; 100,000 cases per clone | 10 planted faults in the probe references and 3 in the clones, all caught | clean | 47 |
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

Grouped by the software that executes the code. The engine census of cycle 47 sampled every endpoint ten times and fetched the handler source at the pinned commits (438 files, compared byte for byte): 21 networks run on 13 interpreter cores and 8 integer libraries. The differentials against those libraries are the two arithmetic units, which are queued behind the running units.

| Engine family | Networks | Integer library | Operands through src/ functions | Result | State |
|---|---|---|---|---|---|
| Go interpreters (nitro fork of go-ethereum, bor, bsc, Celo op-geth) | Arbitrum One, Robinhood, Elysium, Polygon, BNB, Celo (one answer in ten) | holiman/uint256 v1.3.2 a17fcfb | queued (arith-go) | pending | under check |
| Avalanche libevm (geth 1.13.15) | Avalanche | holiman/uint256 v1.2.4 f24ed59 | queued (arith-go) | pending | under check |
| revm 38 to 43 and op-revm | Optimism, Base, Unichain, Ink, Soneium, World Chain, Zora, X Layer, Celo (nine answers in ten), Arc, MegaETH | ruint 1.18.0, 1.19.0, 1.20.0 | queued (arith-native) | pending | under check |
| evm2 (reth v2.11.0; Tempo v1.19.2), JIT off by default | Ethereum (RPC node), Tempo | ruint 1.21.1 | queued (arith-native) | pending | under check |
| Monad VM: interpreter plus x86 compiler for hot code | Monad | intx 0.12.0 48870fa and Monad's own x86 routines (runtime/math.S) | queued (arith-native). Blocks run the compiled path, eth_call only the interpreter, so the emitter has to be read and proved, not probed | pending | under check |
| Closed source | HyperEVM block producer; MegaETH sequencer and RPC binary | unknown | Only black-box eth_call is possible. MegaETH's live gas forwarding matches the public mega-evm 98/100 rule exactly | not coverable from source | open |
| Live builds whose commit is not published | Arbitrum One and Robinhood (nitro b72783f), Polygon (three bor commits), BNB (4e1c8247), Celo op-geth (c7ed55b8), Zora (conduit 8f0ccac) | as their family | Source read at the nearest public commit; the live binary can only be probed by eth_call | pending | under check |

## Phase 3.2: precompiles, system contracts and native faces

The first eleven rows were read in cycle 45 from deployed code, call results and client source by a weaker model. The precompile-sweep unit of cycle 47 (Opus) rechecked them and probed 3,083 fixed addresses on all 21 networks from the PoolManager's own address by state override, with 0 probe errors. It corrected one rule of the earlier classifier (Solidity 0.8.26 skips the code-size check when it decodes return data) and filled the gaps left on Base, Robinhood, Arc and HyperEVM.

| Mechanism | Networks | Touches | What an ordinary account gets | State | Evidence |
|---|---|---|---|---|---|
| Native asset with a full ERC-20 face, same unit | Celo | sync, settle, take | One native inflow cannot be credited twice: settle reverts with NonzeroNativeValue when value arrives while a token is synced (src/PoolManager.sol:356), and there is one synced-currency slot. Rerun under the fuzzing campaign is pending. | closed by a guard | CELO token 0x471EcE37...a438: balanceOf equals native balance over RPC; transfer moves native through precompile 0xfd (op-geth c69d62ac, GoldToken.sol) |
| Native asset with a 6-decimal face over an 18-decimal balance | Arc | sync, settle, take | Rounding moves under one face unit per run at about 1,160 times the cost. Reproduced on live Arc in cycle 47. See the verified break above. | verified, not a gain | Face 0x3600...0000: balanceOf is floor(native / 10^12) over RPC; arc-node 6e764023 native_coin_authority.rs |
| Mirror of the native balance whose transfer cannot be used by the PoolManager | Polygon (0x1010), Optimism and Zora (0xDead...0000) | sync, settle | A credit in that currency can only come from native forced in with no value call, and it can never be withdrawn in that currency. | no path | eth_call results: balanceOf follows native; transfer from the PoolManager returns false or reverts |
| No native asset at all | Tempo | settle with value, native take | The native currency is unusable there, so no honest funds sit behind address(0). | no path | BALANCE and SELFBALANCE return 0 by state-override call; the transaction spec requires value 0; tokens are TIP-20 precompiles |
| System address that credits the sender's account on another ledger | HyperEVM (0x2222...2222 and the 0x20... token addresses) | take with a chosen recipient | The amount is debited from the caller's own delta and lands in an account the PoolManager cannot move. Only the caller loses. | no path | RPC and the official transfer documentation |
| Native balance raised with no value call | All 21 (SELFDESTRUCT in a creation transaction); Arbitrum family deposits; Avalanche imports | any currency whose balanceOf follows the native balance | Native credit uses msg.value, so forced value is credited only through a face, once, to whoever paid it. | no path | nitro ccc5c828 tx_processor.go; coreth cde9154e import_tx.go |
| Several users in one transaction | All 21 (ERC-4337 EntryPoint v0.7, identical code) | transient lock, deltas, synced currency and reserves | The only state that survives an unlock is the synced currency and its reserves. A stale sync makes a later native settle without sync revert. Cycle 42 found no balance moving. | no path | eth_getCode on every network |
| Code on an externally owned account | 20 networks (EIP-7702), not Avalanche | unlock callback, hooks | The PoolManager has no condition on whether a caller is a contract. | no path | state-override probe |
| A balanceOf that rises when the PoolManager clears its own storage | Tempo (StorageCredits 0x1060) | sync, settle on a currency the attacker names | The credit is in a currency nobody else holds and cannot be withdrawn. | no path | RPC: balanceOf(PoolManager) answers the credit count; transfer reverts |
| Gas ceilings and storage pricing | HyperEVM small blocks (3M), Tempo (250,000 gas per new slot, 30M lane), MegaETH resource limits, Monad | the swap loop | A swap across many ticks can be priced out. A withdrawal crosses no ticks and stays cheap. | no path | RPC probes and protocol documents |
| Protocol-level blocklist on native transfers | Arc | native take | A take to a blocked recipient reverts. The recipient is chosen by the caller. | issuer only | arc-node 6e764023; RPC |
| Every fixed address: 0x0 to 0x20ff everywhere, plus each network's system ranges (OP 0x4200..., Avalanche, MegaETH 0x6342..., HyperEVM, Tempo 0x20c0..., Arc 0x1800... and 0x3600..., Celo registry and 20 fee currencies, wrapped natives) | All 21 | balanceOf, transfer, every hook callback, called as the PoolManager | Nothing. The only targets that accept a transfer and move nothing are 0x01, 0x100 and code-less addresses; their balanceOf reverts, so no credit in them can exist. 0x02, 0x03 and 0x04 return a constant balanceOf and refuse transfer. Of 418 targets with valid hook flag bits, none echoes a callback selector. | no path | cycles/047/precompile-sweep/sweep.json; controls: real USDC gets no flag, a planted no-op token and a planted native face are both flagged |

## Phase 3.3: gas handling and the transaction and transient-storage lifecycle

| Check | Method | Result | State | Cycle |
|---|---|---|---|---|
| Transient state carried from one caller to the next inside one transaction | Two harnesses without --isolate: 21 scenarios and 59,319 orderings, and 21,000 random scripts | Harmless: only the synced currency and reserves survive an unlock, and no balance moved | clean | 42 |
| Four invariants under a multi-actor fuzzing campaign, with and without --isolate, then under models of network differences | Foundry invariant suite with a ghost ledger; models of a Celo-style face, an Arc-style 6-decimal face, a face that needs value attached, an inert face, code-less and precompile currencies, tokens returning nothing, false or 31 bytes, an EOA with code as callback and hook, native recipients that eat gas, revert or re-enter, and several users in one transaction | All pass at 600 + 400 runs per model. The Arc-style model did not force sub-unit amounts in, so it does not contradict the Arc rounding above. One nuisance found: a stale sync blocks a later native settle in the same transaction (see leads). | clean | 45 |
| Revert, INVALID and out-of-gas inside every subcall while the unlock continues | 29 forge tests around the unmodified PoolManager, 22 operations: every 61st gas allowance and each single allowance near the threshold, failure modes in sub frames, tokens, hooks, payees and the unlock callback; 19 transient slots, 51 storage slots and all balances compared before and after | State unchanged after every failed subcall: 350,120 gas-sweep attempts, 1,087 matrix cases, 4,002 fuzz runs. Three planted faults killed; a fourth (a TSTORE moved before a reverting check) survives as it must, because only the engine's rollback protects it, which the next row measures. | clean | 47 |
| The same sequences with this checkout's PoolManager placed on each of the 21 networks by state override | One eth_call per sequence returning a digest of transient slots, deltas, balances and gas left, compared with local anvil | All 21 endpoints accepted the override. All 1,039 state words are identical on every network and equal to local anvil. Only gas differs (Arbitrum, Robinhood, Polygon, Monad, MegaETH). Limits: this exercises each RPC node's engine, not the block producer's, and clearing at a transaction boundary cannot be seen in one eth_call. | clean | 47 |
| Gas ceilings against the swap loop and against a withdrawal | Catalog of limits read over RPC and from protocol documents | A swap across many ticks can be priced out on HyperEVM small blocks and on Tempo; a withdrawal crosses no ticks | no path | 45 |
| Where each client resets and rolls back transient storage | Client source at the pinned commits (engine census) | geth family: reset in StateDB.Prepare once per message, rollback in the journal. revm: cleared in commit_tx, discard_tx and finalize, rollback at checkpoint_revert. evm2: clear_transaction_state. Monad: fresh State per transaction. Tempo runs all calls of one batch transaction in one checkpoint without clearing, which matches EIP-1153 because the batch is one transaction. | no path | 47 |
| Gas forwarded to subcalls | One eth_call probe per network | 63/64 on twelve networks probed, 98/100 on MegaETH, 63/64 with a cold charge of 10,095 on Monad. Every subcall in src/ bubbles failure, so a different share can only revert the caller's own transaction. | no path | 47 |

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
| Invariant campaign (four invariants) | 15 faults, one at a time: unlock end check deleted, lock not closed, settle ignores reserves, a rounding flipped, burn and transferFrom without allowance, mint without its cap, take without debit, fee growth not flipped on a tick crossing, hook delta dropped, collect without controller check, fee checkpoint not updated, native settle crediting twice the value, clear corrupting the count, ERC-20 settle also crediting msg.value | 15 of 15. The last fault is harmless on a plain EVM and is caught only under the Celo and Arc face models, which shows the network models have teeth of their own. | 45 |
| Library probe and IR clones (surface-map) | 10 faults in the references, 3 in the mulDiv clones | 13 of 13 | 47 |
| System-address classifier (precompile-sweep) | A planted no-op token and a planted native face; real USDC as the clean control | Both planted contracts flagged, USDC not flagged | 47 |
| Rollback battery (lifecycle-probe) | Delta writes moved before the zero-delta check, take ignoring a failed transfer, lock close skipped | 3 of 3 killed. A fourth fault that only the engine's rollback can expose survives locally, as expected. | 47 |

## Open hypotheses

|   | Hypothesis | What decides it | State |
|---|---|---|---|
| H1 | An engine computes one of the sensitive opcodes differently on operands src/ can reach. | arith-go and arith-native of cycle 47. | under check |
| H2 | A system address answers one of the PoolManager's call shapes in a way that credits or pays out without the matching movement. | precompile-sweep of cycle 47: 3,083 addresses, none does. | no path |
| H3 | Transient storage or rollback behaves differently on one network on a path src/ takes. | lifecycle-probe of cycle 47: identical state on the RPC engine of all 21 networks; client reset and rollback code located. Block producers that differ from the RPC node (H5) stay outside this. | no path |
| H4 | A custody or accounting defect in src/ that reading does not show. | The invariant campaign of cycle 45 found none in 510,000 calls with 15 of 15 planted faults caught. The symbolic unit and the mutant map of cycle 47 are running. | under check |
| H5 | The public RPC of a network does not run the block producer's code, so a read-only differential cannot see the fault. | Confirmed in source for Monad. Also open for the closed HyperEVM and MegaETH producers and for six live builds with unpublished commits. | open |

## Cycle log

| Cycle | Date | State | What ran | Result |
|---|---|---|---|---|
| 47 | 2026-12-01 | running | Workflow couple.js, relaunched at 13:20 UTC on Opus and the session model only, as the owner asked. Eight units: sensitivity map from the optimized IR with a probe contract, engine census with handler source, coverage and mutant map, targeted arithmetic differentials for the Go engines and for the Rust, C++ and compiled engines, a sweep of every system address from the PoolManager's own address, rollback and gas lifecycle probes on every network, symbolic proofs. Then verification of each candidate and a critic. | Four of eight units reported by 15:00 UTC. Sensitivity map: 86 sites, probe clean. Engine census: 13 cores, 8 integer libraries, Monad's block path is compiled code that eth_call never runs. System-address sweep: 3,083 addresses, no payout without movement; Arc rounding reproduced. Rollback and gas probes: identical state on all 21 networks. Running: coverage and mutant map, symbolic proofs. Queued: the two arithmetic differentials, then the verifier and the critic. The machine allows two units at a time. |
| 46 | 2026-12-01 | stopped | Workflow hunt.js with five reading and modelling lenses. | Stopped after a few minutes when the owner replaced the instruction. Nothing to carry over. |
| 45 | 2026-12-01 | finished | The coordinator read all of src/. Five units: exact-arithmetic check of the math libraries, packing and assembly check, stateful invariant campaign, coverage and mutant map, catalog of network differences. | Catalog: 34 confirmed differences, none lets an ordinary account move the PoolManager's balance. Math libraries clean against exact arithmetic with 25 planted faults. Packing and assembly clean with 39 planted faults. Invariant campaign: four invariants hold over 510,000 calls and under seven models of network differences, 15 of 15 planted faults caught. The coverage and mutant map was moved to cycle 47 on Opus. |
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
