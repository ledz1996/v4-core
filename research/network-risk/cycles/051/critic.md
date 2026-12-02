# Cycle 51 critic: coverage judgement

## Basis
- HUNT.md read in full.
- RESULT.md read in full: the four of cycle 51 (arc-callfrom-transient-rollback, monad-allocator-liveness, monad-memory-keccak-slot, monad-parallel-merge-validation); `050/critic.md`; `049/critic.md`. The four cycle-50 RESULT.md files I read for verdicts and residuals (headers and "not covered" sections); `049/arc-callfrom-frames` I took through `049/critic.md`.
- `src/` outside `src/test` read by me: PoolManager, ERC6909, ERC6909Claims, ProtocolFees, Extsload, Exttload, NoDelegateCall, Currency, BalanceDelta, BeforeSwapDelta, Slot0, PoolId, PoolKey, CurrencyDelta, CurrencyReserves, Lock, NonzeroDeltaCount, CustomRevert, SafeCast, Hooks, ParseBytes, LPFeeLibrary, ProtocolFeeLibrary, Pool, Position, SqrtPriceMath, SwapMath, FullMath, UnsafeMath, LiquidityMath, BitMath, TickBitmap. TickMath, StateLibrary, TransientStateLibrary, interfaces: not re-read.
- I checked by listing and grep that `051/monad-allocator-liveness/harness/` has no transcription check for `alloc.py` (only 2 `virtual_stack.cpp:` references in it; `transcribe2.py`/`cppx2.py` compare the cycle-050 emitter port). I read the MegaETH resource-limit spec saved in `cycles/007/high-throughput.work/raw/mega_spec_megaevm_resource-limits.md` (address book only, rule 7) and the 045 catalog entries for Tempo 0x76.
- I ran no forge, no solver, no RPC.

## 1. Verdict
No new path was found or verified this cycle; the only verified path is still the Arc sub-unit face credit (cycles 47-49: `sync`/`_settle`/`take`, `PoolManager.sol:279-297,349-365`, credit a push of < 1e12 wei as one 6-decimal face unit, breaking invariants 2 and 3 as a loss-making grief, >= 388x cost/gain at the 20 gwei floor). The strongest statement the machine checks of cycle 51 support is: on Arc, a succeeded-then-undone CallFrom `unlock` child with non-zero net transient effect leaves no transient, storage or balance residue (1214 cases, non-vacuous by rule N), and on Monad @2690448babbf the ported allocator, the compiled memory/keccak path at the delta-slot, ERC-20 payout and hook-return sites, and the optimistic merge (production `relaxed_validation=false`) all preserve EVM/serial results - the Monad statements conditional on hand ports whose fidelity is mechanically checked only for the memory and merge ports.

## 2. Leads and residuals of this cycle, decided
| Residual | Decision |
|---|---|
| Arc S2 (direct `PM.sync(T)` route) not run | **Closed by reading.** `sync` writes `RESERVES_OF_SLOT = balanceOfSelf()` (`PoolManager.sol:285-286`, `CurrencyReserves.sol:19-24`); a surviving sync with no reverted balance change gives credit `balance - balance = 0`. The only harmful residue needs a reverted balance drop in the same child, which is S1 (covered, 0 credit). |
| Arc B3 ok=0 for 8 of 9 series; S1 e2 at G 200000 | **Closed.** The ok=0 path is the parent's own checkpoint revert (`evm.rs:1039-1040` commits the child checkpoint at once), identical across entries; S1 ok=0 cases (transient half) and B3 e0 200000 (storage/balance half) cover it. S1 e2 is covered at G 300000/400000 by the same `evm.rs:1149-1176` path. |
| Arc planted manager only on anvil | Accepted with the caveat in weak check 1; rule N plus the altered-digest controls give the comparison teeth. **The Arc CallFrom surface is closed; no further lens.** |
| Monad allocator: generic lowering of CALLDATALOAD, BYTE, non-literal shifts, MUL/DIV/SDIV/SMOD/MULMOD | **Open.** CALLDATALOAD feeds `take`/`burn`/`mint` amounts and `to`; its `spill_avx_reg_range(14)` temporaries are not ported, so the drive cannot see a clobber there. -> lens 2. |
| Monad allocator: port fidelity | **Open** (weak check 3). -> lens 2. |
| Monad memory: keccak.hpp:32 uninitialized offset at size 0 | **Closed.** No zero-length KECCAK256 in `src/` (all are 0x40, 0x3a, 0xa0 bytes). |
| Monad memory: sizes/sites limited to {32,64,68} from a wrapper | **Open.** `Position.calculatePositionKey` (`Position.sol`, unaligned MSTOREs at fmp+0x26/+0x06/+0x03, keccak(fmp+0x0c, 0x3a)) and `PoolId.toId` (keccak(key, 0xa0)) are outside the checked domain. -> lens 3. |
| Monad memory: MIP-3 8 MB cap | **Dropped (rule 9).** Memory is per transaction; an attacker cannot raise an honest transaction's memory use, so it breaks no invariant for victims. |
| Monad merge: reserve balance, code map/CREATE, gas fees | **Closed.** Reads go through exact-validated `get_balance`/`get_original_balance`; PoolManager never CREATEs or SELFDESTRUCTs. |

## 3. Uncovered pairings (no check with a negative control yet)
1. **MegaETH per-call-frame resource budgets** (Rex4: a child gets 98/100 of the parent's remaining compute gas, data size, KV updates, state growth; overflow "MUST revert with `MegaLimitExceeded(uint8,uint64)`", parent continues) and transaction-level halt with gas rescue, against a PoolManager `unlock` child whose last writes are TSTOREs (`CurrencyReserves.sol:21-22`, `Lock.sol:13`, `NonzeroDeltaCount.sol:16,23`, `CurrencyDelta.sol:28`). If the synthetic revert is not a journal `checkpoint_revert` (or skips transient storage), a surviving `(T, R-a)` lets `settle` credit `a` from nothing (invariant 4, then 1). Never read in source; never run.
2. **Tempo 0x76 batched calls**: failure handling of call k (atomic batch per spec, untested) against per-call transient vs storage rollback. A batch that reverts a call's storage/balance but keeps its TSTOREs gives the same credit as item 1 (invariant 4, then 1).
3. **Transient storage at transaction boundaries outside plain geth/revm tx loops**: nitro scheduled retryable redeems (Arbitrum One, Robinhood Chain), OP deposit transactions, HyperEVM system transactions, Tempo zone withdrawals. `sync` is not lock-gated, so a transaction can end with `CURRENCY_SLOT = T`; if that leaks into the next transaction, an honest native `settle{value}` takes the ERC-20 branch and reverts with `NonzeroNativeValue` (`PoolManager.sol:353-356`) (invariant 3, grief) or stale reserves are read (invariant 4). Only anvil and Monad's port were checked.
4. **`paid = msg.value` (`PoolManager.sol:354`) against value-carrying system frames** (OP deposits, Arbitrum retryables, HyperEVM system transactions): reading only since cycle 48. A frame whose `msg.value` exceeds the wei that arrived breaks invariants 1 and 2.
5. **Monad compiled memory at `Position.calculatePositionKey` and `PoolId.toId`**: unaligned register-form MSTOREs, 58-byte and 160-byte KECCAK256. Wrong hashed bytes alias two owners' positions or two pools in an honest pool (invariants 1 to 3).
6. **Monad allocator at CALLDATALOAD/BYTE/MUL-family internal temporaries and the allocator port itself**: a clobbered calldata-derived amount or recipient at `take`/`burn`/`mint` (invariant 1).
7. **Polygon bor Block-STM** against PoolManager storage, claims and native balance. Never read (invariants 2, 3).
8. **Whether the PoolManager is compiled on Monad, and mixed frames; block producers versus the RPC node on every network.** Not coverable read-only (invariants 1 to 4).

## 4. Weak checks
1. **arc-callfrom-transient-rollback, "clean" rows 1-2.** The negative control that matches the claim (a rollback that leaves transient state inside an Arc window) was not run on Arc; the planted manager ran on anvil with an ordinary revert. The claim survives on rule N (the S1 success cases show `cur=T, res=3000`, so the window equality is not vacuous) plus the hand-altered digest controls, but the chain-side detection is shown only by inference.
2. **arc-callfrom-transient-rollback, revm journal row.** Static reading; its cited control is the anvil run, a different revm build from Arc's pinned 38.0.0/16.0.1.
3. **monad-allocator-liveness, allocator clean row.** `harness/alloc.py` (975 lines) has no mechanical transcription against `virtual_stack.cpp`/`emitter.cpp`; the operand transcription (`transcribe2.py`) covers the cycle-050 emitter port only. Both allocator faults are planted in the port itself, so a port that departs from the C++ in the same way as the real code would pass. This is cycle 50's weak check 7 in a new place.
4. **monad-allocator-liveness, generic lowerings.** For CALLDATALOAD, BYTE, non-literal shifts and the MUL family, internal temporaries are not modelled, so a violation there cannot appear: the "0 violations" is vacuous for those instructions.
5. **monad-allocator-liveness, runtime-call aliasing row.** No value-level control (the unit says so); the cited control is allocator-level only.
6. **monad-memory-keccak-slot, domain.** Sites come from a separately compiled wrapper (`harness/sol/Sites.sol`), not from the PoolManager runtime, and sizes are {32, 64, 68}; the 58-byte position key and 160-byte pool id are not in the domain. Register allocation around `touch_memory` (fast path depends on it) was read only.
7. **monad-parallel-merge-validation, transcription.** It compares if-conditions and called identifiers; a port that compares the wrong version or field inside a matching branch passes. The deleted-branch mutant is coarse, and the semantic controls are planted in the port.
8. **Carried over, still open:** pm-pool-paths has no keccak or transient fault control on a network; the precompile-sweep hook classifier has no planted target; lifecycle Part A has no return-delta hooks or dynamic-fee pools; the equal-unit faces on Polygon, OP and Zora rest on read probes only.

## 5. Next lenses

### Lens 1: megaeth-frame-budget-rollback (model: opus)
**Invariant.** 4, then 1. After an `unlock` child that is ended by a MegaETH per-frame budget overflow (`MegaLimitExceeded`), `CURRENCY_SLOT`, `RESERVES_OF_SLOT` (`CurrencyReserves.sol:7-8,19-24`), lock, count, all deltas, claims and balances equal the twin run without the overflow, and a following `settle()` (`PoolManager.sol:349-365`) credits 0.

**Mechanism to read first (quote path and line).** mega-evm at the version pinned in mega-reth `v2.3.1-4499c42` `Cargo.lock`: where per-frame budgets (Rex4, 98/100) are charged for compute gas, data size, KV updates and state growth; whether a TSTORE counts toward any of them; which `InstructionResult`/frame result the overflow returns; whether that path goes through the revm journal `checkpoint_revert` (and so restores transient storage) or a custom path; the transaction-level halt with gas rescue and how state is discarded.

**Build.** Reuse `cycles/051/arc-callfrom-transient-rollback/harness` (`Driver.sol`, `clib.py`, `judge.py` rules L, T, V, C, N; `shapes.py` S1 and S3). Route: an attacker frame burns budget (compute gas by a loop, or KV updates / data size by writes and logs) so that the child `unlock{burn(T,a); take(T,A,a); sync(T); fin n}` overflows its frame budget at points swept across its last 2,000 compute-gas units; then, in the parent, S3 `unlock{settle(); take(T,A,credit)}`. Read-only `eth_call` with state overrides on MegaETH (`state/networks.json` endpoint), PM at a scratch address, about 1 request/s, stop at the first 429.

**Mechanism-existence probe (before any clean statement).** A child doing K SSTOREs (or a compute loop) under a reduced parent budget must return the `MegaLimitExceeded` selector at a measured K, with the parent continuing. If `eth_call` does not enforce frame budgets, record that and stop.

**Counterexample.** Any field differing from the twin, an S3 credit above 0, or attacker value above start.

**Controls.** Non-vacuity: the same child with enough budget leaves `syncedCurrency=T`, `reserves=R-a`, S3 credit 0. Negative: the planted poke manager (tree2) writing `(T, R-a)` after an overflowed child must make S3 credit `a` and be flagged by L, T, C; an altered stored digest must be flagged.

### Lens 2: monad-allocator-transcription (model: mythos)
**Invariant.** Every live virtual-stack element keeps its value at the ledger sites, now including the calldata-derived amount and recipient of `take` (`PoolManager.sol:291-297`), `burn`/`mint` (`:322-336`) and `ERC6909.transfer`/`transferFrom` (invariant 1).

**Build.** (a) Apply the method of `cycles/051/monad-parallel-merge-validation/harness/transcription_check.py` to `cycles/051/monad-allocator-liveness/harness/alloc.py`: extract every if-condition (with line) and called identifier from `virtual_stack.cpp` and the emitter allocation functions at monad @2690448babbf and compare with tables in the port, then add operand-level comparison of the spill/move instructions. (b) Port instruction by instruction the internal temporaries of the CALLDATALOAD, BYTE, non-literal SHL/SHR and MUL/DIV/SDIV/SMOD/MULMOD entry paths (`spill_avx_reg_range(14)` and the rest) and rerun `driver.py` on the 913 real blocks plus 345 entry configs per ledger block.

**Counterexample.** A block and entry state where a live element is overwritten before its last use, or two elements own one location.

**Negative controls.** One branch deleted from a copy of `virtual_stack.cpp` -> transcription mismatch; one spill-order swap in a C++ copy -> mismatch; CALLDATALOAD lowering that skips `spill_avx_reg_range(14)` -> drive violation; the two 051 allocator faults still flag.

### Lens 3: monad-memory-position-poolid (model: mythos)
**Invariant.** `Position.calculatePositionKey` hashes exactly EVM bytes `[fmp+0x0c, fmp+0x46)` and `PoolId.toId` exactly `[key, key+0xa0)`, so distinct (owner, tickLower, tickUpper, salt) and distinct pool keys get distinct slots (invariants 1 to 3 for honest LPs in honest pools).

**Build.** Extend `cycles/051/monad-memory-keccak-slot/harness/model.py`. Take the opcode sequences from this checkout's PoolManager runtime (private tree, default profile), not a wrapper: four unaligned register-form MSTOREs (fmp+0x26, +0x06, +0x03, fmp), KECCAK256(fmp+0x0c, 0x3a), three cleanup MSTOREs; the PoolKey memory build and KECCAK256(key, 0xa0); `TickBitmap.flipTick` keccak(0,0x40). z3 over symbolic fmp in [0x80, 2^28), all three expansion paths, {V1, MIP3}, with the 051 transcription check reapplied.

**Counterexample.** Hashed bytes differ from the EVM bytes, or an unaligned store writes outside `[off, off+32)` or loses neighbouring bytes.

**Negative controls.** Register-form store with off-by-one byte offset -> SAT; keccak size rounded to 0x40 -> SAT; expansion without zeroing on the 58-byte path -> SAT.

### Lens 4: tempo-batch-and-boundary-transient (model: opus)
**Invariant.** 4 (then 3). Within a Tempo 0x76 transaction, a call that fails leaves no transient write behind while its storage and balance writes are undone; and `CURRENCY_SLOT`/`RESERVES_OF_SLOT` left by an unlocked `sync` (`PoolManager.sol:279-288`) are cleared before the next transaction, so an honest `settle{value}` (`:353-354`) does not take the ERC-20 branch.

**Mechanism.** tempo c0c937211e0d: the 0x76 handler (per-call execution, checkpoints, failure semantics) in `crates/evm/src/handler/*` and the revm journal finalize/transient clear for each transaction; the zone-withdrawal portal call path. Quote path and line.

**Build.** Read and quote; then, if `eth_call`/`eth_simulateV1` on the Tempo endpoint accepts a `calls` batch, run call 1 = S1 child, call 2 = a failing call, call 3 = S3 probe, against the twin without call 2, and run two consecutive simulated transactions (sync(T) at the end of the first, native settle in the second) if the endpoint supports multi-transaction simulation. If it does not, record it and build a line-referenced port with the transcription check of lens 2.

**Counterexample.** Credit above 0, any digest field differing from the twin, or the second transaction seeing `CURRENCY_SLOT != 0`.

**Negative controls.** Planted poke manager writing `(T, R-a)` after the failed call -> flagged; a port/reference variant that skips transient clearing at the boundary -> the second transaction's native settle reverts and is flagged.
