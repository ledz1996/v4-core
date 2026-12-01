# Cycle 48 critic: coverage judgement

Basis: HUNT.md read in full. Read in full: the four RESULT.md files of cycle 48 (arc-face-unit-ledger, verify-arc-face-unit-ledger-1, monad-compiled-guards, pm-pool-paths-on-engines) and the eight cycle 47 files named in my brief. Every file of `src/` outside `src/test` was read by me (46 files; `interfaces/IHooks.sol` as declarations only), plus `lib/solmate/src/auth/Owned.sol`, which is compiled into the PoolManager. I also read two files that the Arc unit saved but did not analyse: `cycles/048/arc-face-unit-ledger/src/arc-node/crates/precompiles/src/call_from.rs` and `crates/evm/src/evm.rs:640-1240` (arc-node @ 6e764023). I ran no forge, no solver and no RPC call, and I reran no unit's check. Statements from my own reading are marked "my reading".

## 1. Verdict

One path is verified on unmodified `src/`, twice and with independent harnesses, against Arc's real face inside `eth_call`: on Arc (5042) `sync`, `_settle` and `take` (`src/PoolManager.sol:279-297`, `:349-365`) credit a native push of less than 1e12 wei as a whole unit of the 6-decimal USDC face `0x3600…0000`, so each settle takes up to 999,999,999,999 wei of other users' backing and the last withdrawers cannot withdraw in full (invariants 2 and 3). It is a loss-making grief: the gain is below one face unit per settle at any depth, a round costs 388 to 406 times its gain at the 20 gwei base-fee floor in force, and no design profits at 10 gwei or more. Invariant 1 therefore holds for an ordinary account, and no profitable path was found.

Beyond that path the machine checks support only this:

- With an equal-unit native face the attacker's net is at most 0 for any sequence of sync, settle, settleFor, take, mint, burn and clear (model checked against the compiled PoolManager, Arc's real face and Celo's real token).
- The pool-state paths of this checkout's runtime return the exact-integer result on the answering RPC backends of all 21 networks.
- A hand port of Monad's emitter at 2690448 lowers every comparison, non-literal shift and BYTE correctly.

Outside every check: block producers, the rest of Monad's emitter, Arc's CallFrom frames and caller substitution, and Tempo's TIP-20 transfer paths.

Whether the Arc path is the planted weakness cannot be decided under rule 1. It needs no line of `src/` to be wrong.

My reading of `src/` (46 files): I found no defect on a conforming EVM. There is no `try`/`catch` and no ignored call result; all five external call sites revert on failure (`Currency.sol:48-53`, `:64-86`, `:94`, `Hooks.sol:131-137`, `PoolManager.sol:110`). `src/` reads no block context (no `block.*`, `tx.origin`, `gasleft`, `extcodesize`). The two NatSpec mismatches the cycle 47 critic listed (`IProtocolFees.sol:40`, `IPoolManager.sol:111`) are still there and still need a privileged caller or give no credit.

## 2. Leads of this cycle, decided

| Lead | Decision |
|---|---|
| Arc face candidate (arc-face-unit-ledger, verify-arc-face-unit-ledger-1) | Real for invariants 2 and 3, bounded and priced. Report it as the verified path. Stop pricing it: the bound "gain below one unit per settle, a settle costs at least 100 gas" does not depend on the round design. |
| Equal-unit faces: Celo CELO, Polygon 0x1010, OP and Zora 0xDead…0000 | Closed by the u = 1 model, its any-depth lemmas, the differential against the compiled PoolManager and the Celo replay. Polygon, Optimism and Zora rest on the model plus read probes (see weak check 1). |
| Monad comparisons, non-literal shifts, BYTE | Closed on the source model. |
| Monad `mul_mod2`, the four layouts excluded in cycle 47 | Closed: unreachable, by two independent derivations from `emitter.cpp:8212-8214` and `:1258-1265`. |
| Monad out-of-gas exit of compiled blocks | Closed on the unit's gas model. The rollback half is source reading (see weak check 6). |
| Pool-state paths of the real runtime on RPC engines (surface-map R-1) | Closed for the answering backends of 21 networks. |
| `eth_estimateGas` reverts at 1,000 rounds while `eth_call` runs them (verify unit) | Dropped: it can only limit the attacker's rounds per transaction. |
| Gas paid by a third party; `minBaseFee` lowered by the controller; a validator paying fees to itself | Dropped under rule 6. |
| Whether the PoolManager is compiled at all on Monad | Cannot be decided without running the compiler (rule 3). It stays a residual. |
| Arc CallFrom precompile, dismissed by the Arc unit as "child value is always 0" | Not decided. Only the value field was read. Caller substitution and the custom rollback were not examined. Goes to lens `arc-callfrom-frames`. |

## 3. Uncovered pairings

1. **Caller identity against Arc's CallFrom precompile.** Claims, allowances, operators, position ownership and deltas are keyed on `msg.sender` (`ERC6909.sol:25-63`, `ERC6909Claims.sol:13-22`, `PoolManager.sol:110`, `:161`, `:294`, `:311`, `:326`, `:334`). On Arc an allowlisted contract can call `0x1800…0003` and name the child's caller (`call_from.rs:127-141`). The EVM accepts a substituted caller when it equals `tx.origin` (`evm.rs:946-955`). No unit read which contracts are on the allowlist or which sender they pass. A relay that passes `tx.origin`, or a caller-supplied sender, would let attacker code reached by a victim-signed transaction move that victim's ERC-6909 claims (invariants 1 to 3).
2. **Flash-accounting rollback against Arc's two-phase subcall frames.** `PoolManager.sol:112` relies on a failed frame undoing every take, mint and delta write. A CallFrom child that succeeded is rolled back later through a checkpoint that was already committed (`evm.rs:1039-1040`, `:1164-1176`, `:1203-1207`, `:1228-1237`) when the completion step runs out of gas. An ordinary account can drive this: completion gas is 100 plus 3 per word of return data (`call_from.rs:64-70`), and `unlock` returns the callback's bytes (`PoolManager.sol:104-114`). Continuations are keyed by depth (`evm.rs:737-756`). Lifecycle-probe ran direct calls only on Arc. A rollback that restores transient storage but not storage or balances, or the reverse, leaves a credit, a claim or a payout behind (invariant 4, then 1).
3. **Delta and claim arithmetic against Monad's x86 compiler.** ADD, SUB, AND, OR, XOR, NOT, memory access, KECCAK256 argument passing, CALL argument marshalling and the TLOAD/TSTORE/SLOAD/SSTORE runtime calls were not ported. Sites: `CurrencyDelta.sol:12-14`, `:35-39`; `NonzeroDeltaCount.sol:20-32`; `PoolManager.sol:354-364`; `ERC6909.sol:26-28`, `:41-43`, `:80`, `:86`; `Currency.sol:48`, `:60-73`; `Pool.sol:373-405`, `:499-508`. Blocks run this path and `eth_call` never does. A wrong carry, slot key or call value breaks invariants 1 to 4.
4. **Monad frame rollback after the four late TSTOREs.** That `State::pop_reject` drops a write made after the interpreter's out-of-gas point (pc 2783, 8969, 9128, 12704) is source reading with no control (invariant 4).
5. **Block producers and sequencers that differ from the RPC node.** Unchanged from cycle 47: nitro b72783f, Elysium, the unpublished bor and bsc builds, Celo's and the OP-stack sequencers, HyperEVM and MegaETH producers, Ethereum clients other than reth, the evm2 JIT. This includes bor's MULMOD memo and KECCAK256 caches under parallel execution (`FullMath.sol:24`, `:48`, `:112`; `CurrencyDelta.sol:14`). Not coverable read-only (invariants 2, 4).
6. **Pool-path digest on minority backends.** Polygon builds ac523db4cc40 and 10da891d4169 and Celo op-geth were never shown to have answered the pool-path call. The lifecycle digest of cycle 47 has the same gap (invariants 2, 4).
7. **`sync` without the lock (`PoolManager.sol:279-288`) against transient clearing between transactions.** Still checked on local anvil only. The allowed RPC methods cannot run two transactions in one simulation. My reading: a stale synced currency can make an honest native settle revert (`:356`) but cannot credit anyone, because every later token credit needs a fresh `sync` (invariant 4, liveness part of 3).
8. **Balance-difference credit (`PoolManager.sol:358-360`) and transfer payout (`Currency.sol:64-74`) against Tempo's TIP-20 precompile.** Open since cycle 47 and nothing was run. Named mechanisms: TIP-1022 virtual-address deposit forwarding, receive policies, reward accrual. A transfer that returns true without moving exactly `amount`, or a balance that an ordinary account can raise for another address without a transfer, breaks invariants 1 and 2.
9. **`paid = msg.value` (`PoolManager.sol:353-354`) against value-carrying relays.** Only Arc's CallFrom was looked at (value rejected at `evm.rs:915-924`, by reading, no live call). The cycle 47 sweep called system contracts as the PoolManager, not into it. No unit asked whether any network has a system contract or transaction type that produces a frame whose call value exceeds the wei that arrived (invariants 1, 2).
10. **Hook return-delta and fee-override paths of the compiled runtime on network engines** (`Hooks.sol:159-168`, `:248-315`; `BalanceDelta.sol:20-46`; `Pool.sol:303-307`). They are in neither the pool-path script nor the lifecycle battery. The SAR and SIGNEXTEND packing was checked through SrcProbe only. Deltas are global per currency, so a wrong hook delta in the attacker's own pool would be a credit usable against any pool (invariant 1).

## 4. Weak checks

1. **arc-face-unit-ledger, "equal-unit faces on live networks".** The control listed (wrong-unit sequences on Celo give Mismatch) is a control for the Celo replay. Polygon, Optimism and Zora rest on four `balanceOf` values and one `transfer` call each, with no planted reference and no sequence.
2. **arc-face-unit-ledger, model scope.** Two attacker accounts, no swap, modifyLiquidity or donate, honest entitlements frozen. "Attacker net at most 0 at u = 1 for any depth" is a statement about the settle ledger only. A pool that pairs native with its face was not modelled.
3. **arc-face-unit-ledger, price.** The control (the formula reports "profitable" at 1 wei) tests arithmetic, not inputs. The fee rule was read at arc-node main HEAD 6e764023 while the live node reports only `arc/v1`. History is a 25% sample. Gas was measured inside `eth_call`, never in a mined transaction. The part with real support is the design-independent bound: the Q and psi results plus a measured settle of 3,118 to 3,762 gas against 50 gas per unit at 20 gwei.
4. **arc-face-unit-ledger, entry points.** The control shows that the sweep finds the SELFDESTRUCT path, not that it would find another. CallFrom was set aside on one source line (`call_from.rs:134`) with no live call and no control.
5. **monad-compiled-guards, all z3 and simulation results.** Every negative control plants a fault in the unit's own port. None can detect a port that departs from `emitter.cpp`; the cycle 47 `mul_mod2` episode is that failure mode. `flag_inventory.py` is the only check that reads the C++ mechanically. The comparison controls ran on the `--quick` sample.
6. **monad-compiled-guards, out-of-gas exit.** P1 to P3 compare the unit's model of compiled charging with plain per-instruction charging, not with Monad's interpreter. "The write is dropped" (`pop_reject`) and the compile rule are source reading with no control.
7. **monad-compiled-guards, unpinned guards.** `PoolManager.sol:314`, the SafeCast `y != x` checks, `LiquidityMath.sol:13` and `TickBitmap.sol:57` were not located in the bytecode. My reading: each compiles to a proven family (EQ, SIGNEXTEND by literal, SHR by literal plus a plain-word JUMPI, SMOD runtime call plus a plain-word JUMPI). That is asserted, not shown.
8. **pm-pool-paths-on-engines, "identical on all 21 networks".** True for the mixture of backends that answered. The two mutant controls ran on local anvil; they show the digest sees a faulty PoolManager. No planted fault shows it would see a wrong KECCAK256 slot or a transient-storage fault (the cycle 47 TSTORE backdoor was not rerun). Branch tags come from the unit's transcription of uint256; its self-check validates quotients, not tags. The support is that its add-back tick count (18,629) equals arith-go's independent count.
9. **verify-arc-face-unit-ledger-1, bound.** 1,000 fuzz runs of at most 4 rounds; the any-depth lemma was not re-derived (the unit says so). Not material to the verdict.
10. **Carried over from cycle 47, still open.** The precompile-sweep hook classifier has no planted target that returns its selector. Lifecycle Part A has no return-delta hooks and no dynamic-fee pools. The Barrett `r += m` step and the `Reciprocal` final decrement have no control with teeth. The FullMath composition at W = 256 is a hand argument.
11. **Conduct, pm-pool-paths-on-engines.** After HTTP 429 from the Avalanche endpoint in `state/networks.json`, the unit used another provider that is not in that file. Rule 2 says not to work around a refusal. The digest is valid data; whether it counts is the coordinator's call.
12. **Process, for the coordinator.** `state/networks.json`, which units open for endpoints, also carries code fingerprints of the deployed PoolManagers (`codeSha256`, `maskedSha256`). monad-compiled-guards prints the sha256 of its own build (RESULT.md line 30). Read side by side, the two make the comparison that rule 1 forbids. I noticed the fields while reading the endpoint list and use nothing from them. Removing the fields from the address book, or telling units not to print build hashes, would close this.

## 5. Next lenses (three)

Depth stays on Arc, the one network where `src/` met a break, then on Monad's compiler. The third lens decides a pairing that has been open since cycle 47.

### arc-callfrom-frames (model: mythos)
Arc CallFrom precompile: caller substitution and custom rollback against the PoolManager's msg.sender authority and flash accounting.

- **Invariants.** Claims, allowances and operators move only on the holder's own call (`src/ERC6909.sol:25-63`, `src/ERC6909Claims.sol:13-22`). A frame that fails leaves lock, deltas, count, synced reserves, storage and balances as before (`src/PoolManager.sol:104-114`, `:291-336`; invariant 4).
- **Mechanism.** circlefin/arc-node @ 6e764023: `crates/precompiles/src/call_from.rs`, `crates/precompiles/src/subcall.rs`, `crates/evm/src/evm.rs:652-773` and `:884-1237`, `ArcEvmFactory::build_subcall_registry` (the allowlist), and the Memo and Multicall3From contracts. `call_from.rs` and `evm.rs` are already in `cycles/048/arc-face-unit-ledger/src/arc-node/`; fetch the rest.
- **Step 1, identity.**
  - Read the allowlist. `eth_getCode` each allowlisted address on `https://rpc.mainnet.arc.io` and compare it byte for byte with the arc-node artifact, as `face_code.py` did for the face.
  - List every function that reaches a CALL to `0x1800…0003` and the expression it passes as `sender`.
  - Run `eth_call` with `from` = a victim EOA V and a state override: this checkout's PoolManager runtime at a scratch address (immutable patched as in `cycles/048/verify-arc-face-unit-ledger-1/harness/v_live.py`), V's ERC-6909 balance slot set, an attacker contract X, and a recorder contract that returns the `msg.sender` it sees.
  - V calls X. X tries every entry point of every allowlisted contract (direct, nested through itself, with `sender` = V, X and the allowlisted contract) to reach `transfer`, `approve`, `setOperator`, `transferFrom`, `burn` and `unlock` on the PoolManager.
- **Step 2, rollback.** Route PoolManager calls through an allowlisted contract and CallFrom.
  - A child that succeeds while the completion step runs out of gas. Use `sync(token)` with warmed accounts and a gas allowance whose retained 1/64 is below 100. Use `unlock` from a caller with code (state override at `from`; on chain an EIP-7702 delegated EOA) whose callback takes native, face and ERC-20, mints, burns, settles fully and returns N bytes, with N and gas swept across the threshold.
  - An `unlock` that ends in `CurrencyNotSettled`.
  - A child that runs out of gas.
  - CallFrom nested inside the callback, in every succeed/fail combination.
  - ERC-6909 `transfer` with a completion failure.
  - After each case take the cycle 47 lifecycle digest (lock, count, synced currency and reserves, deltas, native, face, token and claim balances of PoolManager and attacker). Then keep using the PoolManager in the same call: a second unlock must work and `take` outside the lock must revert `ManagerLocked`.
- **Step 3, static and value.** CallFrom reached inside the PoolManager's `balanceOf` STATICCALL (currency contract, then allowlisted contract, then `0x1800…0003`) must fail (`evm.rs:905-913`). CallFrom with value must fail (`evm.rs:915-924`).
- **Counterexample.** V's claim balance, allowance or operator flag changes in a call where V only called X. Any PoolManager frame whose caller neither issued the call nor is `tx.origin` calling the allowlisted contract directly. Any digest field that differs after a CallFrom that reported failure. Any attacker value above its start. A state change inside the STATICCALL.
- **Negative controls.**
  - Override the code at one allowlisted address with a forwarder that passes `tx.origin` as sender: the identity run must report V's claims moved.
  - Place the cycle 47 `PoolManagerMB` (TSTORE backdoor) at the scratch address and re-write a delta after a failed frame: the digest must differ.
  - The same CallFrom outside static context, and without value, must succeed.
- **Stop rule.** If the allowlist is empty or CallFrom is unreachable from an ordinary account on mainnet, record the evidence and stop.

### monad-compiled-ledger-dataflow (model: mythos)
Monad x86 compiler: add, subtract, bitwise, memory and call marshalling at the PoolManager's delta, count and claim sites.

- **Invariant.** A delta, count, claim balance or payout amount written or passed by compiled code equals the EVM value (invariants 1 to 4). Sites: `src/libraries/CurrencyDelta.sol:12-14`, `:35-39`; `NonzeroDeltaCount.sol:20-32`; `src/PoolManager.sol:354-364`; `src/ERC6909.sol:26-28`, `:41-43`, `:80`, `:86`; `src/ProtocolFees.sol:55`; `src/types/Currency.sol:48`, `:60-73`; `src/libraries/Pool.sol:373-405`, `:499-508`; `Position.sol:55-60`, `:94`.
- **Mechanism.** category-labs/monad @ 2690448babbf, `category/vm/compiler/ir/x86/emitter.cpp`: the ADD, SUB, AND, OR, XOR and NOT entry points and the `general_bin_instr` (5771) and `avx_or_general_bin_instr` (6111) paths they share with the comparisons; MLOAD, MSTORE and MCOPY; and the runtime-call ABI for KECCAK256, CALL, STATICCALL, TLOAD, TSTORE, SLOAD, SSTORE, CALLVALUE, CALLER and RETURNDATACOPY (`call.cpp`, `storage.hpp`, `storage.cpp`, `context.cpp`).
- **Build.**
  - Extend `cycles/048/monad-compiled-guards/harness/` (the symbolic x86 machine of `z3_cmp.py`, `sites.py`).
  - List which emitter function each such opcode site of the 24,009-byte runtime takes.
  - Prove, for all operands and every operand layout (general register, stack offset, AVX register, literal in all limb classes, live or dead), that the result or the marshalled argument equals the EVM value: carry and borrow chains, literal-limb skipping, byte order of memory words, argument order and limb order of gas, address, value, key and offsets.
- **Transcription check.** For every ported function, extract the `as_.<mnemonic>` call sequence from the C++ text mechanically, as `flag_inventory.py` does, and compare it with the instruction trace the port emits on a concrete layout of each branch.
- **Counterexample.** An operand and layout where the emitted code differs from the EVM at a named site, or a marshalled argument that reads the wrong slot or limb.
- **Negative controls.** Each must return SAT: `adc` replaced by `add` in one limb; one borrow dropped; a zero literal limb skipped mid-chain; AVX NOT without the mask; value and gas swapped in CALL marshalling; key limbs reversed in TSTORE; one mnemonic deleted from the C++ copy for the transcription check.

### tempo-tip20-inflow-payout (model: opus)
Tempo TIP-20 precompile transfer paths against the balance-difference credit and the transfer payout.

- **Invariant.** The credit `balanceOf now minus synced reserves` equals what the PoolManager can later pay out, and `take` moves exactly `amount` (`src/PoolManager.sol:279-297`, `:349-365`; `src/types/Currency.sol:55-96`; invariants 1 and 2).
- **Mechanism.** tempoxyz/tempo at the commit behind `tempo/v1.19.2-c0c9372`: the TIP-20 precompile (`transfer`, `transferFrom`, `transferWithMemo`, the TIP-1022 virtual-address forwarding branch, receive-policy checks, reward accrual, fee-token debit and credit).
- **Read.** Every branch in which `transfer(to, amount)` returns true without moving exactly `amount` from the caller's `balanceOf` to `to`'s. Every way an ordinary account changes `balanceOf(X)` for another address X without a transfer to X. Drop anything only an issuer or policy admin can do.
- **Run.** `eth_call` on `https://rpc.mainnet.tempo.xyz` with this checkout's PoolManager runtime at a scratch address (cycle 47 showed the override is accepted) and the real pathUSD `0x20c0…0000`. For each ordinary-account feature found:
  - sync, feature-specific inflow, settle, take;
  - take to a virtual address, to an address whose receive policy holds or rejects, and to the PoolManager itself;
  - reward opt-in and distribution between sync and settle.
  - Compare the credit with the tokens that left the attacker, and the debit with the PoolManager's balance drop.
- **Counterexample.** Credit above the attacker's net outflow. A PoolManager balance drop above the debit. A balance the sender can reclaim after it was credited.
- **Negative controls.** The cycle 47 `FaceModel` (unit 1e12) at a scratch address must be reported with its known over-credit. The same script on Arc's real face must report it too.
