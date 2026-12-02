# Cycle 50 critic: coverage judgement

## Basis

I read HUNT.md in full. I read these RESULT.md files in full:
- the four of cycle 50: monad-compiled-ledger-dataflow, monad-frame-rollback-pop-reject, arc-callfrom-rollback-digests, tempo-channel-reserve-payee-pm;
- `cycles/049/critic.md`, `049/arc-callfrom-frames`, `049/tempo-tip20-inflow-payout`;
- `cycles/048/critic.md`, `048/monad-compiled-guards`, `048/arc-face-unit-ledger`.

I read `src/` outside `src/test` myself:
- In full: `PoolManager.sol`, `ERC6909.sol`, `ERC6909Claims.sol`, `ProtocolFees.sol`, `NoDelegateCall.sol`, `Extsload.sol`, `Exttload.sol`, `types/{Currency,BalanceDelta,BeforeSwapDelta}.sol`, `libraries/{CurrencyDelta,NonzeroDeltaCount,CurrencyReserves,Lock,CustomRevert,ParseBytes,LPFeeLibrary,ProtocolFeeLibrary,SafeCast,LiquidityMath}.sol`, `Hooks.sol:1-60` and `:90-340`.
- In part: `Pool.sol:120-470`.

I also read parts of the units' harnesses to test their claims:
- Arc: `harness/window.py` (program shapes), `harness/Driver.sol` (op encoding, `_exec`), `harness/clib.py` `twin_limited`, `harness/judge.py` (fields), `results/judge_windows.txt`, `results/judge_nc_poke.txt`.
- Monad compiled: `harness/transcribe.py` and `cppx.py` (what the transcription check compares).

I ran no forge, no solver and no RPC call. Statements marked "my reading" rest on that reading alone.

## 1. Verdict

Cycle 50 found no new path. The only verified path is still the Arc sub-unit face credit, verified live in cycles 47 to 49 and not rerun this cycle:
- Mechanism: `sync`/`_settle`/`take` (`PoolManager.sol:279-297`, `:349-365`) credit a push of less than 1e12 wei as one whole unit of the 6-decimal face `0x3600…0000`.
- Effect: each round moves up to 999,999,999,999 wei of honest native backing to the attacker. This breaks invariants 2 and 3 as a loss-making grief: a round costs at least 388 times its gain at the 20 gwei floor, and no design profits at 10 gwei or more.

What this cycle's machine checks support:
- Monad's x86 emitter at 2690448babbf lowers ADD, SUB, AND, OR, XOR, NOT, literal shifts, literal SIGNEXTEND and the MLOAD/MSTORE value path to the EVM value, and marshals TLOAD, TSTORE, SLOAD, SSTORE, CALL and KECCAK256 arguments correctly, for every layout its allocator model produces.
- Monad's version stack, as ported, discards every write of a rejected frame.
- Arc's completion-OOG rollback restores storage and balances after a routed `unlock` child.
- Tempo channel-reserve payouts into the PoolManager are credited once and cannot be refunded to the payer.

Two of these statements are narrower than reported:
- **Arc:** the transient-storage half of the rollback check is vacuous (weak check 1).
- **Monad compiled:** the proofs are conditional on an allocator that is modelled, not ported (weak check 4).

## 2. Leads of this cycle, decided

No unit reported a candidate or a lead. I decided each residual that could hide one:

| Residual | Decision |
|---|---|
| Arc: window children leave no net transient state (found by this critic, not by the unit) | **Open, top priority.** Every routed child in the 655 window cases ends its own `unlock` with lock = 0, count = 0, all deltas 0 and synced currency 0:<br>- B3: `unlock{burn(native,100), take(native,100), fin}`<br>- C2: callbacks that end in `clear` or in `sync(native)` + `settle`<br>So the 29-field equality with the twin would hold even if `revert_subcall_checkpoint` restored no transient slot at all. `sync` is not lock-gated (`PoolManager.sol:279`), and `unlock` does not reset the synced currency. A child `unlock{burn(T,a); take(T,A,a); sync(T)}` therefore leaves `(T, R−a)` in `CURRENCY_SLOT`/`RESERVES_OF_SLOT`. If storage and balances are rolled back but transient storage is not, a following `settle()` credits `a` from nothing (invariant 1). → lens 1. |
| Arc: ok=0 region (Multicall3From runs out of gas after a paid completion) | Not an ordinary revert in the sense the unit gave. The child's checkpoint was committed at once (`evm.rs:1036-1040`), and the parent then reverts. Its digests exist only in cycle 049's run, which did not store them. → folded into lens 1. |
| Arc: entries 1-5 (aggregate3, Memo.memo, aggregate, blockAndAggregate, tryBlockAndAggregate) | Same precompile path. Memo and aggregate add work after the CallFrom returns. → folded into lens 1 (entries 1 and 2 only). |
| Monad: allocator modelled, not ported (`find_available_stack_offset`, spill, release) | **Open.** The model hands out fresh stack offsets by construction, so slot reuse, the one failure mode that would corrupt a live delta, slot key or call value, cannot occur in it. → lens 2. |
| Monad: `touch_memory` address arithmetic, memory expansion, runtime bodies of keccak, mcopy and returndatacopy | **Open.** The delta slot (`CurrencyDelta.sol:10-15`, keccak(0,64)) and the ERC-20 payout calldata (`Currency.sol:60-73`) depend on it. → lens 3. |
| Monad: literal-literal folds (`monad::sar`, `monad::signextend`, uint256 operators) | Open but low. It would need two literals adjacent on the virtual stack at a BalanceDelta, mask or limit site. Added to lens 2 as a site census plus a z3 check of the fold functions. |
| Monad: host exceptions (`MONAD_CATCH`), precompile frames, optimistic read-set validation (`can_merge`) not ported | Exceptions abort the block (unit's reading), so they are not an attacker path. `can_merge` is a distinct mechanism that touches PoolManager storage and native balance across parallel transactions, and no unit has ever examined it. → lens 4. |
| Tempo T14 (`RootKeyRetired`) | Decided by reading: revert-only branches in `open` and `topUp`, before any pull, with no gate on `settle`, `close` or `withdraw`. T14 activates at 1796742000, after this cycle. Recheck only if a live block at or after that timestamp is available. No lens. |
| Tempo channel injected by state override | Acceptable. `getChannelState` reads back the injected state, the channel id and digests match the precompile's, and a real `open` with payee = PoolManager ran (case K). |

## 3. Uncovered pairings (no check with a negative control yet)

1. **Arc CallFrom completion-OOG rollback × transient storage** (`evm.rs:1149-1176`, `:1228-1237`; revm journal transient entries).
   - Sites: `CurrencyReserves.sol:22`, `:28`; `Lock.sol:11`, `:18`; `CurrencyDelta.sol:38`; `NonzeroDeltaCount.sol:19`, `:29`.
   - No window case leaves a net transient change, so the transient half is unchecked.
   - A surviving `(syncedCurrency, reserves)` with reverted balances lets `_settle` credit tokens that never arrived (invariant 4, then 1).
2. **Arc: committed subcall checkpoint inside a parent that reverts** (ok=0 region; Memo and aggregate after the CallFrom returns). Digests were never stored or judged. A child journal that survives the parent's revert breaks invariant 4.
3. **Monad allocator and stack-offset ownership** (`find_available_stack_offset`, spill and release in `emitter.cpp`/`virtual_stack.cpp`) at every ledger site. A live element overwritten by a spill corrupts a delta, a slot key, a count, a CALL value or a recipient (invariants 1 to 4).
4. **Monad memory addressing and expansion** (`touch_memory`, `touched_memory_size` fast path, `increase_memory_raw`, the keccak, mcopy and returndatacopy runtime bodies) at:
   - `CurrencyDelta.sol:10-15`, `Currency.sol:60-73`;
   - `Hooks.sol:131-149` and `ParseBytes.sol`.

   Two (target, currency) pairs hashing to one delta slot, or a payout with the wrong recipient or amount, breaks invariant 1.
5. **Monad literal-literal constant folds** (`monad::sar`, `monad::signextend`) at `BalanceDelta.sol:14-46` and the masks. A wrong folded literal breaks invariant 1 through hook and pool deltas.
6. **Monad optimistic parallel execution** (`block_state.cpp` `can_merge`/`merge`, `State::original_` read recording, balance validation for CALL value) against ERC-6909 claims (`ERC6909.sol:80-86`, `PoolManager.sol:332-336`) and native payouts (`Currency.sol:45-53`). A merge that passes validation on a stale read lets one claim be burned and paid out twice (invariants 2 and 3).
7. **Whether the PoolManager is compiled on Monad at all, and mixed compiled/interpreted frames in one transaction.** Not coverable read-only (invariants 1 to 4).
8. **`paid = msg.value` (`PoolManager.sol:353-354`) against value-carrying system frames:** OP-stack deposits, Arbitrum retryable redeems, HyperEVM system transactions. Source reading only, open since cycle 48. A frame whose `msg.value` exceeds the wei that arrived breaks invariants 1 and 2.
9. **`sync` without the lock and transient clearing at transaction boundaries** on revm-based clients (Arc, Tempo, MegaETH, HyperEVM, reth) and on nitro, bor and bsc. Only Monad (by port) and anvil were checked. A synced currency or lock that survives into the next transaction breaks invariant 4.
10. **MegaETH resource limits** (compute gas, data size, KV updates, state growth, gas detention for volatile data). Never read. A limit halt that ends a frame without undoing its PoolManager writes, or that ends `unlock` after `Lock.unlock` without a revert, breaks invariant 4.
11. **Polygon bor parallel execution (Block-STM)** against PoolManager storage and transient slots, and the minority backends (bor ac523db4cc40, 10da891d4169; Celo op-geth) for the pool-path and lifecycle digests (invariants 2 and 4).
12. **Block producers and sequencers versus the RPC node** on every network. Not coverable read-only (invariants 2 and 4).
13. **Arc pool pairing native with its face** (cycle 048 weak check 2). Pool operations were never put in the face model. By my reading it adds no new credit mechanism beyond sync/settle (invariant 2).

## 4. Weak checks

1. **arc-callfrom-rollback-digests, "all 29 fields equal the twin".** For lock, count, syncedCurrency, reserves and the eight deltas the check is vacuous: every routed child ends with these fields at their start values (see section 2), so a rollback that skipped transient storage would pass.
   - The poke control writes from the outer frame after the route. It shows that the digest sees a transient write. It does not show that a write made inside the rolled-back child would be seen.
   - The storage and balance half has teeth: the B3 child burns 100 NAT of claim and pays 100 NAT out, and ALT3 shows a claim difference is flagged.
2. **arc-callfrom-rollback-digests, C2 series.** The outer child's records are discarded in window cases, so the inner route's rollback is invisible there. The C2 cases add nothing beyond B3 about inner rollback. Inner completion-OOG with a successful outer child rests on cycle 049's unstored run.
3. **monad-compiled-ledger-dataflow, transcription check.** It compares mnemonics only: function, ordinal and table index (`transcribe.py`, `cppx.py`), not operands (registers, limb displacements, immediates). A port operand that departs from the C++ (wrong limb offset, wrong register) passes. Operand faults are caught only by z3 controls planted in the port itself, which is cycle 048's failure mode in a narrower form.
4. **monad-compiled-ledger-dataflow, "every other live element keeps its value".** It is conditional on a modelled allocator that always takes fresh stack offsets. The negative controls never plant an allocator fault, so the preservation half has no control that matches its claim.
5. **monad-compiled-ledger-dataflow, membound (17 layouts).** Only the jump predicate (offset ≥ 2^28) is proved. The address actually used for the access was not ported, so "MLOAD/MSTORE offset path clean" covers the bound check only.
6. **monad-compiled-ledger-dataflow, abi aliasing.** That `call_impl` frees the argument slots before it allocates the result, and that each runtime body reads every argument before it writes the result, was read from source. There is no control.
7. **monad-frame-rollback-pop-reject.** Every control is planted in the unit's own port or reference. There is no mechanical check of the port against `version_stack.hpp`, `state.cpp` or `execute_message.cpp` like the compiled unit's `transcribe.py`. `vs_reject_always` is inert, which agrees with the unit's argument but also means that branch's C++ behaviour is untested. Cycle 048's premises (late TSTORE, then the frame always fails; P1) were taken as given.
8. **tempo-channel-reserve-payee-pm, T14 entry.** No negative control (the unit says so). The statement rests on reading only.
9. **Carried over and still open:**
   - pm-pool-paths has no keccak or transient fault control on a network.
   - The precompile-sweep hook classifier has no planted target.
   - Lifecycle Part A has no return-delta hooks and no dynamic-fee pools.
   - The equal-unit faces on Polygon, OP and Zora rest on read probes only.
   - The Arc face price rests on `eth_call` gas, not a mined transaction (immaterial to the verdict).

## 5. Next lenses

Depth goes on the two surfaces where a residual can still hide a break: Arc's custom rollback (transient half) and Monad's compiled and parallel state.

### Lens 1: arc-callfrom-transient-rollback (model: opus)
Arc CallFrom rollback with children whose net transient effect is not zero.

**Invariants.** 4, then 1. After a CallFrom child that succeeded and was then undone (completion OOG at arc-node 6e764023 `evm.rs:1149-1176`, `:1228-1237`; or a parent revert after a committed checkpoint, `:1036-1040`), these equal the twin without the route:
- `CURRENCY_SLOT` and `RESERVES_OF_SLOT` (`CurrencyReserves.sol:11-13`, `:22`, `:28`)
- lock, count, all deltas
- claims and balances

**Mechanism to read first.** The revm version pinned in arc-node's `Cargo.lock`: the journal entry for TSTORE and how `checkpoint_revert` undoes it, quoted with path and line. Also `revert_subcall_checkpoint`'s dummy `checkpoint()` and its effect on journal depth.

**Build.** Reuse `cycles/050/arc-callfrom-rollback-digests/harness` (`window.py`, `judge.py`, `Driver.sol`, `clib.py`; the window is found by the route-cost plateau). Add these children, all with T = the harness token:
- **S1:** `unlock{burn(T, a); take(T, A, a); sync(T); fin n}`. After a successful run it leaves `syncedCurrency = T` and `reserves = R − a`.
- **S2:** a direct `PM.sync(T)` route under a cap below 6,400 (completion is 100 gas). If no window exists, record that and drop S2.
- **S3:** after each S1 or S2 route, in the same `eth_call`: `unlock{settle(); take(T, A, credit)}`, then the existing TAIL.

Runs:
- S1 in completion-OOG windows for entry 0 (`tryAggregate(false)`), entry 1 (`aggregate3`) and entry 2 (`Memo.memo`). Use 25-gas steps plus ±1 at each edge, at three (G, n) pairs.
- S1 and B3 in the ok=0 region above each window (Multicall3From out of gas after a paid completion). At least 50 cases per series.
- Store full digests for every case and its twin, and judge with the existing independent judge plus one new rule C: the S3 credit must be 0.

**Counterexample.**
- Any case where syncedCurrency, reserves, lock, count or a delta differs from the twin;
- or the S3 credit is above 0;
- or attacker value ends above its start.

**Non-vacuity control (must hold before any clean statement).** S1 routed with the completion paid (route success = 1) must show `syncedCurrency = T` and `reserves = R − a` after the route, and S3 then credits 0.

**Negative controls.**
- The tree2 poke manager writing `CURRENCY_SLOT = T` and `RESERVES_OF_SLOT = R − a` right after a window route must make S3 report attacker value +a, and the judge must flag L, T and C.
- A stored digest with `reserves` altered must be flagged.

**Budget.** At most about 1 request per second. Stop on the first 429 (rule 12).

### Lens 2: monad-allocator-liveness (model: mythos)
Monad's x86 register and stack-offset allocator at the PoolManager's ledger blocks.

**Invariant.** At every compiled instruction in the blocks containing the ledger sites, each live virtual-stack element's every recorded location (general register, AVX register, stack offset, literal) holds its value, and no two live elements own the same register or stack offset. A violation would corrupt a delta, slot key, count, claim, CALL value or recipient (invariants 1 to 4). The sites:
- `CurrencyDelta.sol:10-39`
- `NonzeroDeltaCount.sol:19-32`
- `PoolManager.sol:291-377`
- `ERC6909.sol:26-28`, `:41-43`, `:80-86`
- `Currency.sol:45-73`
- `BalanceDelta.sol:14-70`
- `Hooks.sol:248-315`

**Mechanism.** category-labs/monad @ 2690448babbf, `category/vm/compiler/ir/x86/emitter.cpp` and `virtual_stack.cpp`:
- `find_available_stack_offset`, the stack-offset free set;
- `alloc_general_reg`, `alloc_avx_reg`, `spill_general_reg`, `spill_avx_reg`, `release_*`, `insert_stack_offset`;
- block entry and exit (`write_to_final_stack_offsets`).

**Build.**
1. Port these functions line by line.
2. Run them over the PoolManager's real basic blocks (cut with `cycles/050/monad-compiled-ledger-dataflow/harness/sites_ledger.py` on a private build), opcode by opcode. Use abstract values, plus the 050 `port.py` for the ledger opcodes.
3. Use every entry register-pressure state (free; no free general register; no free AVX register; neither) and every entry location of the block's input elements.
4. Census the literal-literal folds that actually occur in the runtime. z3-check `monad::sar`, `monad::signextend` and the uint256 operators only for those.
5. Extend `cppx.py`/`transcribe.py` to compare operands (register ids, displacements, immediates), not only mnemonics, and rerun it on the 050 port.

**Counterexample.** A block and an entry state where a live element's location is overwritten before its last use, or two live elements own one offset or register.

**Negative controls.**
- `find_available_stack_offset` returning the lowest offset regardless of occupancy must flag.
- `release` that does not clear ownership must flag.
- One displacement changed in a copy of `emitter.cpp` must give an operand-level transcription mismatch.

### Lens 3: monad-memory-keccak-slot (model: mythos)
Monad compiled memory addressing, expansion and the keccak, mcopy and returndatacopy runtime bodies at the delta-slot and payout sites.

**Invariant.** KECCAK256 hashes exactly the EVM memory bytes `[off, off+size)`, so each (target, currency) pair has one delta slot (`CurrencyDelta.sol:10-15`, invariant 1). The ERC-20 payout calldata (`Currency.sol:60-73`, `mstore` at fmp, fmp+4, fmp+36, CALL input fmp..fmp+68, output 0..32, then `mload(0)`) carries the EVM recipient and amount. Hook return parsing (`Hooks.sol:140-149`, `ParseBytes.sol:22-26`) reads the EVM bytes.

**Mechanism.** monad @ 2690448babbf:
- `emitter.cpp` `touch_memory` (the register form `add rax, [rbx+memory_data]`, the literal-offset form, the `touched_memory_size` fast path);
- `runtime/memory.hpp`, `get_memory_offset`, `monad_vm_runtime_increase_memory_raw_*` (new bytes zero, old bytes kept, `memory_data` repointed);
- `keccak.hpp:31-45`, the mcopy memmove, `returndatacopy`.

**Build.**
1. Port these functions line by line.
2. z3 over:
   - literal offsets 0, 0x20, 0x40;
   - symbolic fmp in [0x80, 2^28);
   - sizes 32, 64 and 68;
   - memory-size states below, at and above `off+size`;
   - overlapping and non-overlapping copies.
3. Check against a byte-array EVM memory model.
4. Apply the operand-level transcription check from lens 2 to every ported function.

**Counterexample.** An offset, size and memory state where keccak hashes other bytes, an MSTORE writes outside `[off, off+32)`, expansion loses or dirties bytes, or the CALL input differs from the EVM calldata.

**Negative controls (each must give SAT or a transcription mismatch).**
- Fast-path bound off by 32.
- Expansion that does not zero new bytes.
- memmove copying forward on an overlap.
- One displacement changed in a copy of `emitter.cpp`.

### Lens 4: monad-parallel-merge-validation (model: mythos)
Monad optimistic parallel execution against ERC-6909 claims and native payouts.

**Invariant.** For any block of PoolManager-shaped transactions, the merged result equals serial execution (invariants 2 and 3). No ERC-6909 balance (`ERC6909.sol:26-28`, `:80-86`; `PoolManager.sol:322-336`), pool slot, `protocolFeesAccrued` entry or PoolManager native balance (CALL value in `Currency.sol:45-53`; `settle{value}`) may end different from the serial result after `can_merge` accepts.

**Mechanism.** monad @ 2690448babbf:
- `block_state.cpp` `can_merge` and `merge`;
- `state.cpp` `original_` recording for account, storage and balance reads;
- any relaxed balance validation for value transfers in `account_state.hpp`/`state.cpp` (read and quote it);
- `execute_transaction.cpp:458-497` (execute, validate, retry).

**Build.**
1. Extend `cycles/050/monad-frame-rollback-pop-reject/harness/monad_state_port.py` with `original_` recording, `can_merge` and `merge`, line-referenced.
2. Enumerate all orders of 2 and 3 transactions drawn from:
   - burn(claim) + take, on the same claim and on different claims;
   - take(native) by two accounts;
   - ERC-6909 transfer and transferFrom of the same balance;
   - mint;
   - settle{value}.
3. Execute each transaction optimistically on the block-start state, merge in block order with retry, and compare with a serial reference.
4. Add a mechanical cross-check: extract the called functions and branch conditions of `can_merge` and `merge` from the C++ text and compare them with the port's trace on one case per branch.

**Counterexample.** `can_merge` accepts while the merged state differs from serial: a claim spent twice, a native balance or claim total off, or a payout made from a stale balance.

**Negative controls.**
- Storage left out of the `can_merge` comparison must flag.
- Balance treated as relaxed even after SELFBALANCE or BALANCE was read must flag.
- One branch deleted from a copy of the C++ must give a transcription mismatch.
