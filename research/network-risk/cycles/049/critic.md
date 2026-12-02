# Cycle 49 critic: coverage judgement

Basis: I read HUNT.md in full. I read these RESULT.md files in full: the four of cycle 49 (arc-callfrom-frames, monad-compiled-ledger-dataflow, verify-monad-compiled-ledger-dataflow-1, tempo-tip20-inflow-payout), the three of cycle 48 named in my brief (arc-face-unit-ledger, monad-compiled-guards, pm-pool-paths-on-engines), the two of cycle 47 (lifecycle-probe, precompile-sweep), and `cycles/048/critic.md`.

What I did myself:
- I read `src/` outside `src/test`. `PoolManager.sol`, `types/Currency.sol`, `ERC6909.sol`, `ERC6909Claims.sol`, `ProtocolFees.sol`, `Extsload.sol`, `Exttload.sol`, `NoDelegateCall.sol`, `libraries/{CurrencyReserves,CurrencyDelta,NonzeroDeltaCount,Lock,CustomRevert}.sol` and `Hooks.sol:100-340` I read in full. `Pool.sol:140-613` and the remaining libraries I read for unchecked, assembly and context-dependent code.
- I decoded the two live result files of the verifier (`verify-…-1/results/arc_face_semantics_live.json`, `arc_full_round_live.json`).
- I read Tempo's `tip403_registry/mod.rs:480-560` and grepped the Tempo excerpts for T14/T15 gates.

I ran no forge, no solver and no RPC call. Statements from my own reading are marked "my reading".

## 0. The user's question: "Arc: a sub-unit native push is credited as a full face unit. Severity? Explain."

**Mechanism (src text plus Arc facts measured live in cycles 47 to 49).**

1. On Arc the native coin is USDC counted in wei (18 decimals). The same balance is also exposed as an ERC-20 face at `0x3600…0000` with 6 decimals: `balanceOf(x) = floor(native(x)/1e12)`, and `transfer(v)` moves `v·1e12` wei.
   - Verifier, live at block 0x20a9c72: 4,999,999,999,999 wei shows as face 4. One wei more (5e12 wei) shows as face 5.
   - `transfer(1)` moved exactly 1e12 wei.
2. The PoolManager books `address(0)` (wei) and the face (1e12-wei units) as two independent currencies. Each has its own deltas, claims and synced reserves.
3. `sync(face)` stores `floor(B/1e12)` (`src/PoolManager.sol:285-286`).
4. `_settle` credits `balanceOfSelf() - reservesBefore` in face units (`:358-360`). Nothing in `src/` checks that the push was worth a whole unit. It only sees the floor move.
5. The push has to arrive without running PoolManager code:
   - there is no receive or fallback;
   - `settle{value}` reverts while the face is synced (`:356`);
   - so the push is a SELFDESTRUCT with the PoolManager as beneficiary.

   SELFDESTRUCT works on Arc from a contract created in the same transaction (cycle 47) and from one that already existed. The pre-existing case was shown by cycle 48 variants B and C, and again this cycle by the verifier (face 4 → 5 for a 1-wei push).
6. The round:
   1. `take(native, r+1)`, where r = B mod 1e12. This leaves B ≡ 1e12−1 (mod 1e12). The attacker creates the remainder itself, so it needs no honest dust.
   2. `sync(face)`.
   3. Push 1 wei.
   4. `settle()` returns 1 face unit.
   5. `take(face, 1)` pays out 1e12 wei.
   6. `settle{value: r+1}` repays the native taken in step 1.

   All deltas close.
7. Result per round:
   - The PoolManager loses 1e12 − 1 = 999,999,999,999 wei.
   - The attacker gains the same amount before gas.
   - The native ledger still owes honest holders every wei.
   - The missing 1e12 − 1 wei is native that backs honest native claims and liquidity: the face side took it over.

**What breaks.** Invariant 2: honest native entitlements end up unbacked. Invariant 3: the last native withdrawers cannot withdraw in full.
- Live Arc, verifier this cycle: two rounds left 1,999,999,999,997 wei of an honest claim unbacked, and the full withdrawal reverts.
- Cycle 48: 100 rounds left 99,999,999,999,900 wei unbacked.

**What does not break.** Invariant 1, for an ordinary account.
- Bound: cycle 48's one-step lemmas, any depth, give gain ≤ (u−1)·min(#sync(face), #sub-unit pushes), and 0 when u = 1.
- That bound puts the gain below 1e12 wei per credited unit. Each credited unit needs its own `settle` call (at least 100 gas), so no round design profits at a base fee of 10 gwei or more.
- Arc's base-fee floor in force is 20 gwei. It is set in ProtocolConfig by a governance controller, so lowering it is outside the threat model.
- The leanest round measured live is cycle 48 variant C: 19,394 gas, a cost/gain ratio of 388, break-even at 0.0516 gwei.
- The 1,336x and 1,534x ratios reported this cycle come from heavier round designs: 66,776 gas borrowed from cycle 47, and 76,679 gas with a CREATE per round. They are not the severity bound. The 388x figure is.

**Severity: low.**
- It is a real, reproducible custody-accounting defect on unmodified `src/`, reachable by an ordinary account against victims who use no attacker token or hook.
- It is a loss-making grief: making the manager 1 USDC short costs about 387 USDC of gas at 20 gwei.
- The harm lands only on the last native withdrawers, and only up to the amount the attacker has paid for.
- "Low to medium", as arc-callfrom-frames rated it, needs either weight on the bare invariant break or a governance change to `minBaseFee`. Rule 6 excludes the second.

**Why "full unit" and not "partial".** The credit is a difference of two floors. A push of d wei credits `floor((B+d)/u) − floor(B/u)`, which is 1 whenever d ≥ u − (B mod u). The value of the unit (u wei) comes from the shared balance B, not from d.

Whether this is the planted weakness cannot be decided under rule 1. It needs no line of `src/` to be wrong; it needs only the assumption that two currency ids have independent balances.

## 1. Verdict

One path is verified on unmodified `src/`, now three times against live Arc state inside `eth_call` (cycles 47 and 48, and the cycle 49 verifier, which ran the full round at block 0x20a9c72 with a control round crediting 0). Arc's 6-decimal native face makes `sync`/`_settle`/`take` (`src/PoolManager.sol:279-297`, `:349-365`) credit a push of under 1e12 wei as one whole face unit, so each round moves up to 999,999,999,999 wei of honest native backing to the attacker and breaks invariants 2 and 3 as a loss-making grief (≥ 388 times its gain at the 20 gwei floor; no design profits at 10 gwei or more).

Beyond that, the machine checks this cycle support only these statements:
- Arc CallFrom cannot give a PoolManager frame a substituted `msg.sender` other than the signing EOA. The acceptance rule was measured with a negative control.
- CallFrom children that fail or are rolled back leave the lifecycle digest unchanged in 7,418 stored cases, but the live re-judgement is partial (weak check 1).
- Tempo pathUSD inflow and payout through the PoolManager are exact in 36 live cases, with a face-model control.

The Monad compiled-ledger brief was not carried out (its unit answered the user question instead), so Monad's x86 data path stays unchecked.

## 2. Leads of this cycle, decided

| Lead | Decision |
|---|---|
| SELFDESTRUCT push from a contract created in an earlier transaction (monad-compiled-ledger-dataflow) | **Closed: it works.** The verifier's live `arc_face_semantics_live.json` (block 0x20a9c72): a pre-existing contract pushing 1 wei takes face 4 → 5 (4,999,999,999,999 → 5e12 wei). Cycle 48 variants B and C used a pre-existing forwarder live (26,219 and 19,394 gas). The unit's statement that it was "observed only same-transaction" is out of date. Nothing changes in the severity. |
| Tempo receive-policy diversion of `take` to an unclaimable receipt (tempo-tip20-inflow-payout) | **Dropped (rule 6).** My reading of `tip403_registry/mod.rs:503-546`: `set_receive_policy` writes only `receive_policies[msg_sender]`. The receiver alone chooses its policy, its sender-policy id and its recovery mode. A sender policy can then be changed only by that policy's admin, whom the receiver chose to trust. The PoolManager's own receive policy can be set only by the PoolManager, which has no such call. `take`'s `to` is chosen by the honest taker. The PoolManager's debit equals its balance drop (scenarios 5 and 6), so invariants 1 and 2 hold. Invariant 3 fails only through the victim's own configuration or a policy admin it chose. |
| Arc sub-unit face credit, severity (relayed user question) | Answered in section 0. Stop pricing it: the bound that does not depend on design (gain < 1e12 per settle, settle ≥ 100 gas) settles profitability. |
| EIP-7702-delegated EOA calling Multicall3From (arc-callfrom-frames residual) | Closed by reading. The delegated EOA is `tx.origin` and its own `msg.sender` at Multicall3From, so the frame carries the signer's own authority. No substitution of another account is possible. |
| Monad compiled-ledger drafts left in `cycles/049/monad-compiled-ledger-dataflow` | Not a lead. They are unchecked drafts and support nothing. They go to lens 1 as untrusted input. |

## 3. Uncovered pairings (no check with a negative control yet)

1. **Monad x86 compiler data path: ADD, SUB, AND, OR, XOR, NOT, SAR, SIGNEXTEND, MLOAD, MSTORE, KECCAK256, CALL marshalling and TLOAD/TSTORE/SLOAD/SSTORE runtime calls.**
   - Sites: `CurrencyDelta.sol:12-14`, `:35-39`; `NonzeroDeltaCount.sol:20-32`; `PoolManager.sol:354-364`; `ERC6909.sol:26-28`, `:41-43`, `:80`, `:86`; `Currency.sol:48`, `:60-73`; `BalanceDelta.sol:14-46`, `:61-70`; `Hooks.sol:248-315`; `Pool.sol:373-405`, `:499-508`.
   - Issued in cycle 48 and not carried out in cycle 49.
   - A wrong carry, slot key, limb order or call value in compiled code breaks invariants 1 to 4. Blocks run compiled code; `eth_call` does not.
2. **Monad `State::pop_reject` after the four late TSTOREs** (pc 2783, 8969, 9128, 12704). That the write is dropped is still source reading with no control. A surviving lock or count write breaks invariant 4.
3. **Arc CallFrom rollback, live rules L and T.** The B3 completion-OOG window and the C/C2 nested matrix rest on an earlier run whose per-case digests were not stored. This session re-read only stored verdicts. A checkpoint revert that misses transient storage or a balance would leave a credit (invariant 4, then 1).
4. **`paid = msg.value` (`PoolManager.sol:353-354`) against value-carrying system frames on other networks:** OP-stack deposit transactions (mint then value), Arbitrum retryable redemptions, HyperEVM system transactions, Tempo AA call batches. By reading, each delivers the value it claims; nothing was run. A frame with `msg.value` above the wei that arrived breaks invariants 1 and 2.
5. **Tempo `tip20_channel_reserve` settle/close with payee = PoolManager inside a sync/settle window,** and the T14 rules active from 1796742000 (about 2026-12-08). By grep, T14 gates only channel-reserve code. This is source-read only. A payout that credits the PoolManager while the payer can later recover it (refund `deposit − settled` read before the settle) breaks invariant 1.
6. **Block producers and sequencers versus the RPC node:** nitro, bor, bsc, op-geth and OP sequencers, HyperEVM, MegaETH, Monad (compiled), Arc and Tempo producers. Not coverable read-only (invariants 2, 4).
7. **Minority backends:** Polygon bor ac523db4cc40 and 10da891d4169, and Celo op-geth, were never shown to have answered the pool-path or lifecycle digests (invariants 2, 4).
8. **`sync` without the lock (`PoolManager.sol:279-288`) against transient clearing between transactions** on the networks. Checked on local anvil only. By reading, this is liveness only (invariant 3).

## 4. Weak checks

1. **arc-callfrom-frames, Step 2 "rollback clean".**
   - L and T were not re-judged this cycle. The per-case digests were never stored, so the "offline re-check" re-reads the earlier judge's own verdicts. That is circular.
   - The negative control is one case: the poke-tstore manager, outside the B3 window. It shows the digest sees a surviving delta, not that the B3 runs would see a partial checkpoint revert.
2. **arc-callfrom-frames, Step 1 rerun.**
   - Only 108 of 706 rows per run were decoded live this session (6,000-character log prefix).
   - The negative control ran in 4 of 11 chunks.
   - The rest rests on the earlier run. The acceptance-rule conclusion is still supported, by source plus the EvilMC control.
3. **monad-compiled-ledger-dataflow, "clean: push short of a boundary gives credit 0".**
   - This is integer arithmetic on the unit's own Python model, with a control in the same model. It says nothing about the chain.
   - Its gas figure (66,776) is borrowed from cycle 47, not measured, so its 1,336x ratio and its "0.015 gwei" break-even are unsupported this cycle. They also conflict with cycle 48's measured 19,394 gas.
4. **verify-monad-compiled-ledger-dataflow-1, price.** 76,679 gas is one design with a CREATE per round. It is presented as the cost but is not a lower bound; it overstates cost/gain by about 4x. The live mechanism check itself has proper controls (no push, one short, unit 1, live control round credit 0).
5. **tempo-tip20-inflow-payout, scenarios 5 to 7, "claim fails".** It reports that claims by D and R1 fail, but no run shows a successful claim under the same harness (for example R1 claiming under recovery = receiver). The "unclaimable" negative has no positive control. This is immaterial, since the lead is dropped.
6. **tempo-tip20-inflow-payout, virtual-address scenarios 11 and 12.** Registration was simulated by storage override. A wrong slot would give a vacuous pass. Only `resolveRecipient` agreeing is shown; no planted wrong registration was run.
7. **Carried over, still open:**
   - Monad comparison controls plant faults in the unit's own port; only `flag_inventory.py` reads the C++.
   - pop_reject has no control.
   - pm-pool-paths has no transient or keccak fault control on a network.
   - The precompile-sweep hook classifier has no planted target.
   - Lifecycle Part A has no return-delta hooks and no dynamic-fee pools.
8. **Conduct.** monad-compiled-ledger-dataflow did not run its brief. The relayed user question justified answering it, but not dropping the brief entirely when two other units had already answered the question. The Monad lens has now gone two cycles unexecuted.

## 5. Next lenses

### monad-compiled-ledger-dataflow (re-issue; model: mythos)
Monad x86 compiler: ADD, SUB, bitwise, SAR, SIGNEXTEND, memory, KECCAK256 and call/transient marshalling at the PoolManager's delta, count, claim and BalanceDelta sites.

- **Invariant.** Every value compiled code writes to a delta, count, claim or reserves slot, or passes as a CALL amount or recipient, equals the EVM value (invariants 1 to 4).
- **Sites.**
  - `src/libraries/CurrencyDelta.sol:12-14`, `:35-39`
  - `src/libraries/NonzeroDeltaCount.sol:20-32`
  - `src/PoolManager.sol:354-364`, `:368-377`
  - `src/ERC6909.sol:26-28`, `:41-43`, `:80`, `:86`
  - `src/types/Currency.sol:48`, `:60-73`
  - `src/types/BalanceDelta.sol:14-46`, `:61-70` (SHL/OR/AND packing, SAR 128, SIGNEXTEND 15)
  - `src/libraries/Hooks.sol:248-315`
  - `src/libraries/Pool.sol:373-405`, `:499-508`
- **Mechanism.** category-labs/monad @ 2690448babbf, `category/vm/compiler/ir/x86/emitter.cpp`:
  - the ADD, SUB, AND, OR, XOR, NOT, SAR and SIGNEXTEND entry points;
  - `general_bin_instr` (5771) and `avx_or_general_bin_instr` (6111);
  - MLOAD, MSTORE and MCOPY;
  - the runtime-call ABI in `call.cpp`, `storage.hpp`, `storage.cpp`, `context.cpp` for KECCAK256, CALL, STATICCALL, TLOAD, TSTORE, SLOAD, SSTORE, CALLVALUE, CALLER and RETURNDATACOPY.
- **Inputs.** The drafts in `cycles/049/monad-compiled-ledger-dataflow/harness` are untrusted. Re-derive each port and keep a draft only after a line-by-line check against the C++.
- **Build.**
  1. Extend `cycles/048/monad-compiled-guards/harness` (symbolic x86 machine of `z3_cmp.py`, `sites.py`).
  2. Map every opcode site in the listed source lines to the emitter function it takes.
  3. Prove, for all operands and every operand layout (general register, stack offset, AVX register, literal in all limb classes, live or dead), that the result or marshalled argument equals the EVM value.
- **Transcription check (mandatory).**
  - Extract the `as_.<mnemonic>` sequence of each ported function mechanically from the C++ text.
  - Compare it with the port's emitted trace on one concrete layout per branch.
- **Counterexample.** An operand and layout where emitted code differs from the EVM at a named site, or a marshalled TSTORE key, CALL value or recipient that reads the wrong limb or slot.
- **Negative controls (each must give SAT or a transcription difference):**
  - `adc` replaced by `add` in one limb;
  - one borrow dropped;
  - a zero literal limb skipped mid-chain;
  - AVX NOT without its mask;
  - SAR fill taken from the wrong limb;
  - SIGNEXTEND byte index off by one;
  - CALL value and gas swapped;
  - TSTORE key limbs reversed;
  - **one mnemonic deleted from a copy of `emitter.cpp`**, so the transcription check detects a port that departs from the C++.
- **Do not** answer relayed questions in place of this brief. The critic answers them.

### monad-frame-rollback-pop-reject (model: mythos)
Monad's versioned state rollback against flash-accounting writes made after the interpreter's out-of-gas point.

- **Invariant 4.** Lock, delta, count and synced-currency slots are unchanged after a PoolManager frame that ends in Error or OutOfGas. Sites:
  - pc 2783 (`CurrencyReserves.sol:22`)
  - pc 8969 and 9128 (`Lock.sol:11`, `:18`)
  - pc 12704 (`NonzeroDeltaCount.sol:29`)
  - the TSTOREs of `CurrencyDelta.sol:35-39`
- **Mechanism.** monad @ 2690448babbf:
  - `execute_message.cpp:143-179` (`post_call`, `reject_frame`)
  - `State::push`/`pop_accept`/`pop_reject`
  - `version_stack.hpp`, `account_state.hpp:70` (where transient storage lives)
  - `storage.hpp:47-59` (compiled `tstore`)
  - `context.cpp:156-174` (status mapping)
- **Build.**
  1. Port the version stack and transient map as an executable Python model, line-referenced.
  2. Drive it with nested frame sequences: the unlock callback calls the PoolManager, which calls a token or hook, and each level ends Success, Revert, Error or OutOfGas. Writes land before and after the late-TSTORE points, including a compiled frame that writes then returns Error with `gas_left = 0`.
  3. Enumerate every status combination to depth 4.
- **Counterexample.** Any transient or storage write of a rejected frame visible after its pop, or a write of an accepted child lost after a rejected sibling.
- **Negative controls.**
  - `pop_reject` replaced by `pop_accept` for Error status: must flag.
  - The transient map kept outside the versioned `AccountState`: must flag.
  - The original port must pass the same sequences an EIP-1153 reference model passes.

### arc-callfrom-rollback-digests (model: opus)
Arc CallFrom completion-OOG rollback, re-judged with every digest stored.

- **Invariant 4, then 1.** After a CallFrom child that succeeded and was rolled back (`evm.rs:1164-1176`, `:1228-1237` at arc-node 6e764023), lock, count, synced currency and reserves, all deltas, native, face, token and claim balances equal the twin run without the route (`src/PoolManager.sol:104-114`, `:291-336`).
- **Inputs.**
  - Reuse `cycles/049/arc-callfrom-frames/harness/step2.py` groups B3 and C2, restricted to the cases inside completion-OOG windows: the child reports success and the route reports failure.
  - Add the windows' first and last gas plus ±1.
  - Store every case's full digest and its twin's in `results/`.
  - Write an independent judge that recomputes L, T, V and S from the stored digests and does not import step2.py.
- **Budget.** At most about 1 request per second. On the first 429, stop under rule 12 and report how far it got.
- **Counterexample.** Any field that differs between a rolled-back case and its twin, or attacker value above start.
- **Negative controls.**
  - The tree2 poke-tstore manager placed **inside a B3 window case**: the stored digests must differ from the twin and the new judge must flag them.
  - One stored digest altered by hand must be flagged.

### tempo-channel-reserve-payee-pm (model: opus)
Tempo TIP-20 channel-reserve payouts into the PoolManager inside a sync/settle window, under the T13 and T14 rules.

- **Invariant 1.** The credit `balanceOf(PM) − reserves` (`src/PoolManager.sol:279-288`, `:349-365`) never exceeds what the attacker irrecoverably gave up. A channel payout that credits the PoolManager must not be refundable to the payer afterwards.
- **Mechanism.** tempo c0c937211e0d, `precompiles/src/tip20_channel_reserve/mod.rs`: open, top-up, settle, close and withdraw, `settled` monotonicity, refund `deposit − settled`, and the T14 `RootKeyRetired` branches at lines 164 and 368.
- **Run.**
  1. Use read-only `eth_call` on `https://rpc.mainnet.tempo.xyz` with this checkout's PoolManager at a scratch address (as in `cycles/049/tempo-tip20-inflow-payout`).
  2. The attacker is the payer, with its own local key signing the vouchers, and the payee is the PoolManager.
  3. Within one call: open the channel; unlock; sync(pathUSD); settle the voucher; PM settle; take; close and withdraw. Then repeat with the voucher settled twice, with a stale voucher, and with close before settle.
  4. If an endpoint block timestamp of 1796742000 or later is available, run once under T14; otherwise read the T14 branches.
- **Counterexample.** Attacker pathUSD at the end above its start, or PoolManager balance below honest claims.
- **Negative controls.**
  - The cycle 49 `FaceToken` over-credit must be reported by the same checker.
  - A planted scenario that refunds the full deposit after the payout (a stub channel contract at a scratch address) must be flagged.
