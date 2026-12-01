# Cycle 47 critic: coverage judgement

Basis: HUNT.md read in full; the nine RESULT.md files of cycle 47 and the four named cycle 45 results (math-diff, pack-diff, invariants, chain-catalog) read; every file of `src/` outside `src/test` read by me (46 files). I ran no forge, no solver and no RPC call. I did not rerun any unit's check. Where I state something from my own reading of the code it is marked "my reading".

## 1. Verdict

One path is verified, but only as a loss-making grief: on Arc (5042) the 6-decimal USDC face `0x3600…0000` over the 18-decimal native balance lets an ordinary account, through unmodified `sync` / `_settle` / `take` (`src/PoolManager.sol:285`, `:358-360`, `:295`), take up to 1e12-1 wei of other users' native per settle and leave the last honest withdrawal short by the same amount (invariants 2 and 3), at about 1,335 times the gain in gas at the one base fee sampled (20 gwei), so invariant 1 holds unless Arc's base fee can fall below about 0.015 gwei, which no unit checked. No profitable path and no other break was found: the machine checks support that the math, packing and flash accounting of `src/` meet first-principles specifications on a conforming EVM, and that the RPC-node engines of the 21 networks agree with that EVM on branch-directed arithmetic operands (two networks only in part) and on a 1,039-word lock / delta / reserve digest, while block producers, Monad's compiled path and the pool-state paths of the real PoolManager runtime on network engines are outside every check.

Supporting facts from my reading of `src/`:

- I found no defect on a conforming EVM. Guards, rounding directions, masks and slot constants are as the units report.
- The native-face double credit is closed by construction (my reading, no machine check). A native credit is given only by `paid = msg.value` when the synced currency is zero (`PoolManager.sol:353-354`). A face credit is given only as the balance difference since the last `sync` (`:358-360`). `settle{value}` reverts while a token is synced (`:356`). The only writer of a non-zero synced currency also rewrites the reserves (`CurrencyReserves.sol:27-32`). One inflow therefore cannot be counted under both ids when the units are equal. The Arc case is the unit mismatch only: over-credit is below one face unit per settle.
- NatSpec against code: `IProtocolFees.sol:40` says `collectProtocolFees` reverts when unlocked; `ProtocolFees.sol:44-57` has no such check and `_isUnlocked` (`PoolManager.sol:392`) is never called. `IPoolManager.sol:111` says only `initialize` and `updateDynamicLPFee` are callable without unlocking; `sync` (`PoolManager.sol:279`) also is. The repository's tests agree with the code in both cases. Neither gives an ordinary account a path (the first needs the fee controller).
- The repository's own snapshot `snapshots/PoolManagerTest.json` records "poolManager bytecode size" 24009, equal to the size surface-map compiled. No unit ran the suite's gas-snapshot check.

## 2. Leads of this cycle, decided

| Lead | Decision |
|---|---|
| Arc face candidate C1 (precompile-sweep, verify-precompile-sweep-1) | Real for invariants 2 and 3. Severity open on one point: Arc's base-fee floor. Goes to lens `arc-face-unit-ledger`. |
| Native faces with equal units: Celo CELO, Polygon 0x1010, OP/Zora 0xDead…0000 (precompile-sweep) | Closed by my reading above, by symbolic's theorem "settle credits exactly one of msg.value or the balance rise" and by the live Celo and Polygon sequences. No enumerated model was built. The model is step 1 of lens `arc-face-unit-ledger`, with C1 as its negative control. |
| Monad blocks run compiled code, eth_call interprets (engine-map) | Half decided. arith-native proved MUL by literal, `mul_mod2`, shift by literal and SIGNEXTEND by literal. Comparisons with deferred flags, non-literal shifts, AVX variants, the runtime-call ABI and the out-of-gas block exit were read, not modelled. Goes to lens `monad-compiled-guards`. |
| surface-map R-1 (PoolManager runtime differential) | Open. Goes to lens `pm-pool-paths-on-engines`. |
| surface-map R-2 (transfer accepts empty return data) | Closed by precompile-sweep: such a currency cannot be credited because `balanceOf` reverts. |
| surface-map R-3 (`Pool.sol:395`) | Closed by symbolic (cut <= fee, control SAT). |
| surface-map R-4 (EIP-1153 semantics) | Closed for RPC engines by lifecycle-probe; open for producers and for transaction boundaries (see 3). |
| MegaETH 98/100 forwarding, Monad cold charge | Dropped correctly: every subcall of `src/` bubbles failure (`Hooks.sol:134-137`, `Currency.sol:48-53`, `:64-86`, `PoolManager.sol:110`). I confirmed there is no `try`/`catch` and no ignored call result in `src/`. |
| bor KECCAK256 caches (arith-go, out of lens) | My reading of the saved source (`arith-go/src/bor-v2.13.0-beta2@6976194f9eef/core/vm/instructions.go:264-330`, `bounded_cache.go`, `shared_cache.go`): both caches key on the full input bytes and store the hash by value, so the published tag cannot return another input's hash. No run, no negative control, and the five live builds are unpublished. |

## 3. Uncovered pairings

1. **Pool-state paths of the compiled PoolManager on network engines.** `initialize`, `modifyLiquidity`, `swap`, `donate` (`Pool.sol:146-463`, `TickBitmap.sol:47-121`, `Position.sol:77-102`, the packed SSTORE at `Pool.sol:547`) were never executed on any network. lifecycle-probe Part B drives only lock, settle, take, mint, burn and clear; SrcProbe is a separate compilation. An engine fault there misprices LP principal or fees (invariants 2, 3).
2. **Guards lowered to compare-and-jump, on Monad's x86 compiler.** `FullMath.sol:30`, `PoolManager.sol:112` and `:314`, `SafeCast.sol:18-57`, `LiquidityMath.sol:13`, `Pool.sol:501`, `TickMath.sol:104`, `TickBitmap.sol:26` against deferred-flag comparisons, 22 non-literal shifts, AVX variants and register spills in `emitter.cpp` at 2690448. Blocks run this path and eth_call never does. A wrong branch skips `CurrencyNotSettled` or an overflow guard (invariants 1 to 4).
3. **Out-of-gas exit of Monad compiled code.** Per-block gas charging against the writes that precede a reverting check (`PoolManager.sol:294-295`, `:317`, `:364`; the M1a class). The rollback sweep ran on revm and on Monad's interpreter only. A write surviving a failed subcall leaves a credit (invariant 4, then 1).
4. **Block producers and sequencers that differ from the RPC node.** nitro b72783f, Elysium's build with no commit, five unpublished bor builds, bsc 4e1c8247, Celo's sequencer, the OP-stack sequencers, Zora's conduit 8f0ccac, the closed HyperEVM and MegaETH producers, Ethereum clients other than reth. All arithmetic and lifecycle sites (invariants 2, 4).
5. **KECCAK256 slots against bor's shared per-block caches under Block-STM.** `CurrencyDelta.sol:10-16` (64 bytes), ERC-6909 and pool mappings, pool id (160 bytes), position key (58 bytes). Source reading only (table above). A wrong hash aliases two accounts' deltas or claims (invariants 1, 2, 4).
6. **MULMOD at `FullMath.sol:24`, `:48`, `:112` against bor's reciprocal memo carried across the transactions of one block.** Checked only on a model of the published source (invariant 2).
7. **Lifecycle digest on the minority backends.** One eth_call per network reached Celo reth, bor c7de5655ad3b and BSC Geth v1.8.2. Celo op-geth, four other bor builds and bsc 4e1c8247 never answered it (invariant 4).
8. **Arithmetic sites on Robinhood Chain and Elysium.** 908 cases (BitMath, part of the bitmap sweep, packing, casts) were not sent to Robinhood; Elysium refused 2,670 of 4,700. Celo op-geth answers cannot be attributed (invariant 2).
9. **`sync` without the lock (`PoolManager.sol:279-288`) against transient clearing between transactions.** Checked on local anvil and by reading reset sites. Not checked for nitro retry and internal transactions, bor state-sync and span commits, BSC system transactions, OP deposits, Tempo zone withdrawals or HyperEVM system transactions. A stale synced currency crossing a boundary breaks invariant 4 and makes an honest native settle revert (invariant 3, liveness). My reading: it cannot credit anyone, because every later credit needs a fresh `sync`.
10. **Face-unit credit (`PoolManager.sol:358-360`) against Arc's base-fee floor and the face's other entry points.** The "unprofitable" statement rests on one head-block base fee. The fee rule in arc-node, the fee history, the 1,798-byte face code and the Native Coin Authority were not read for a cheaper sub-unit push (invariant 1).
11. **Two currency ids over one balance, enumerated.** One hand-picked sequence on Celo and on Polygon; no model over all orders of sync, settle, take, clear and force-feed (invariants 1, 2).
12. **MUL and DIV sites against the evm2 JIT (reth v2.11.0, Tempo).** JIT state is not observable and the LLVM lowering was not analysed (invariant 2).
13. **Inflow measured by `_settle` and payout by `Currency.transfer` (`Currency.sol:64-74`) against Tempo TIP-20 features an ordinary account can reach.** Receive policies that hold payments, virtual-address forwarding. The sweep probed transfers from the PoolManager to an EOA and to itself only. My reading finds no gain (a returned payment only refunds an earlier debit), but nothing was run (invariants 1, 2).
14. **Not a network pairing, for the coordinator:** no unit ran the repository's own gas-snapshot check (`snapshots/*.json`). It is the one in-tree fingerprint of compiled behaviour. Whether rule 1 allows it is the coordinator's call.

## 4. Weak checks

1. **cycle 45 invariants, "Arc face model (b) PASS, dust bound 0".** Contradicted by C1, which verify-precompile-sweep-1 reproduces on a local face model. The control (M15) is a different fault class, so that PASS is void for the unit-mismatch class.
2. **precompile-sweep, "418 valid-hook targets, 0 return their own selector".** The control is a target that fails the check (WETH). No planted target that returns its selector shows the classifier would flag one.
3. **precompile-sweep, "Celo face: attacker net 0".** One sequence. The control (Arc) has teeth for the unit mismatch only, not for operation order.
4. **verify-precompile-sweep-1, "invariant 1 holds once gas is counted".** One base-fee sample, no floor from source, no control. `block.basefee` reads 0 inside the eth_call.
5. **lifecycle-probe Part B, "21 networks, 0 differences".** True for one backend per network (see 3.7). The control with a broken PoolManager is local only. The transaction-boundary statement is anvil only.
6. **lifecycle-probe Part A.** M1a survives, so "a write before a reverting check is undone" rests on Part B alone. Hooks with return-delta permissions and dynamic-fee pools are not in the battery.
7. **arith-go, Barrett reduction.** Two branches (the `reduce4` `r += m` step, the `Reciprocal` final decrement) have no control with teeth: planted faults changed no result.
8. **arith-go and arith-native, Celo.** Calls are routed per call; no answer is attributed to op-geth. "Celo clean" holds for the mixture, not for each engine.
9. **arith-native, Monad emitter proofs.** Four SAT scenarios of the first run were reclassified as a generator fault by reading `emitter.cpp:1258`. No independent check shows the excluded layouts cannot occur at the PoolManager's sites. The proofs use uninterpreted 64x64 products and the unit's own x86 model.
10. **symbolic, FullMath at full width.** The composition of the step lemmas and the revert condition are a hand argument at W=256 (machine-checked at W=8 only). Cycle 45 math-diff's 120,020 differential cases back it.
11. **coverage-map.** `test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation` was excluded from every coverage and mutant run, so TickMath mutants were judged without the suite's round-trip test. Its failure is at tick 887271 only (`InvalidSqrtPrice(MAX_SQRT_PRICE)`, cycle 45 log) and agrees with `TickMath.sol:123-129`.
12. **surface-map, swap loop and inline `updateTick` in the optimized IR.** Compared with the source by hand (its own R-1).
13. **arith-go, rule 2.** Arbitrum run r1 retried 24 batches after HTTP 429. The answers are valid, the conduct is a deviation.

## 5. Next lenses (three; depth on the settle ledger first)

### arc-face-unit-ledger (model: mythos)
Arc face: bound and price the unit-mismatch drain, and close the shared-balance lead with a model.

- Files: `src/PoolManager.sol:279-365`, `src/types/Currency.sol:40-96`, `src/libraries/CurrencyReserves.sol`.
- Step 1, model. A z3 or halmos bounded model with state (PoolManager native balance B in wei, synced currency, synced reserves, deltas and claims for two ids, native and face) and operations sync(native), sync(face), settle with value v, settle without value, take(native, a), take(face, v), force-feed d wei, mint, burn, clear. The face has unit u: balanceOf = floor(B/u), transfer(v) moves v*u wei. Properties: (P) over any closed unlock, attacker wei out minus wei in <= 0; (Q) over-credit per settle < u wei. Run with u = 1 to depth 8 (expected: no counterexample; this closes the Celo, Polygon and OP-legacy lead) and with u = 1e12 (expected: the C1 sequence; this is the negative control). Check the model against the compiled PoolManager with the face model of `cycles/047/verify-precompile-sweep-1/harness/V1ArcFace.t.sol`.
- Step 2, price. Read the base-fee rule in circlefin/arc-node (commit 6e764023 in the cycle 45 catalog) and take `eth_feeHistory` and headers from `https://rpc.mainnet.arc.io` as far back as it serves. Write the leanest attacker round and measure its gas in a contract-creation eth_call as `live_run.py` does.
- Step 3, entry points. Read the face runtime (`eth_getCode` of `0x3600…0000`) and `crates/precompiles/src/native_coin_authority.rs` for anything an ordinary account can call that raises the PoolManager's native by less than 1e12 wei more cheaply than CREATE plus SELFDESTRUCT, or that steps `balanceOf(PoolManager)` by more than one unit per push.
- Counterexample: any sequence with attacker net > 0 after gas at the protocol's floor base fee; an over-credit of one unit or more beyond Q; or any positive attacker net with u = 1.

### monad-compiled-guards (model: mythos)
Monad x86 compiler: comparisons, branches and out-of-gas exit at the PoolManager's guards.

- Sources already saved: `cycles/047/engine-map/src/monad-vm@2690448babba`, `cycles/047/arith-native/src/monad@2690448babbf`; symbolic x86 state in `cycles/047/arith-native/harness/z3_monad_emitter.py`; site list from `harness/monad_sites.py` on this checkout's PoolManager build.
- Enumerate in the PoolManager runtime every LT, GT, SLT, SGT, EQ and ISZERO that feeds a JUMPI or is materialised, the 22 + 6 non-literal shift sites and the 2 non-literal BYTE sites.
- Port the emitter's comparison lowering (deferred flags, the limb compare chain, every operand location including AVX registers, flag loss through spills) and prove for every layout: branch taken exactly when the EVM predicate holds.
- Re-derive independently whether the four `mul_mod2` layouts excluded last cycle can occur (`emitter.cpp:1258` and every caller).
- Read the per-block gas charge and the out-of-gas exit; show that a block containing TSTORE, SSTORE or CALL leaves the same state as the interpreter when it runs out of gas.
- Counterexample: an operand and layout where the compiled branch differs from the specification at a named guard (`FullMath.sol:30`, `PoolManager.sol:112`, `:314`, `SafeCast.sol:18/26/33/42/50/57`, `LiquidityMath.sol:13`, `Pool.sol:95-97`, `:165`, `:209`, `:218`, `:498`, `:501`, `TickMath.sol:70`, `:104`, `:127`, `TickBitmap.sol:26`, `:57`), or a block whose out-of-gas exit keeps a transient or storage write.
- Negative controls: signed swapped for unsigned, operands swapped, one limb dropped from the chain; each must return SAT.

### pm-pool-paths-on-engines (model: opus)
The real PoolManager runtime through initialize, modifyLiquidity, swap and donate on the 21 RPC engines.

- Extend `cycles/047/lifecycle-probe/harness/Driver.sol` and `partb.py` (PoolManager runtime and scratch addresses in `results/codes.json`).
- One eth_call per network with state override: PoolManager, two minimal tokens, driver; protocol fee controller (slot 2) set to the driver.
- Script: initialize three pools (tick spacing 1, 60, 32767; one with native), set a protocol fee, add six positions (ranges across a bitmap word boundary and at the min and max usable ticks), swap both directions exact-in and exact-out across at least three initialized ticks and one empty word, swap to the price limit, donate, poke, remove everything.
- Choose amounts from `cycles/047/arith-go/results/cases_v1.jsonl` so that inside the PoolManager the 512-bit FullMath path, MULMOD with a denominator >= 2^192 (bor memo) and the add-back at `TickMath.sol:104` are taken.
- Digest: every returned BalanceDelta, slot0, liquidity, both fee-growth globals, tick infos, bitmap words and position states through `extsload`, token, native and claim balances.
- Reference: the same call on local anvil, and amounts recomputed with the python specifications of `cycles/045/math-diff/harness/spec_*.py`.
- Backends: on Polygon repeat until each of the five builds has answered; on BSC both builds; on Celo record `web3_clientVersion` around each call and say whether an op-geth answer was obtained. A few requests per second; stop on refusal.
- Counterexample: any digest word that differs from the reference on any backend, reduced to the opcode and operand.
- Negative controls: one perturbed reference word; locally, a PoolManager with `Pool.sol:501` `>=` changed to `>` and one with the `updateTick` packing shifted, at the same scratch address; each must change the digest.
