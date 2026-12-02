# monad-frame-rollback-pop-reject (cycle 050)

Lens: Monad's versioned per-transaction state (`State` push / `pop_accept` / `pop_reject`, `VersionStack`,
`AccountState::transient_storage_`) against flash-accounting TSTOREs, including writes a compiled frame makes
after the interpreter's out-of-gas point.

## Outcome

No break of an invariant. Invariant 4 holds in the port on every sequence tried. Writes from a frame that ends
in Revert, Error, OutOfGas, a Monad reserve-balance violation or an insufficient-balance pre-call failure are
gone after its pop. Writes from an accepted child survive a later rejected sibling. The port agrees with an
EIP-1153 journal reference after every event on 5,733,640 programs (exhaustive, PoolManager-shaped and seeded
random), with 0 differences. Each of six planted faults on the port side and one on the reference side is
flagged. No candidates and no leads.

Nothing was run against a network. The Monad side is a hand-written, line-referenced Python port of the C++
at commit `2690448babbf78f664611aa7c4382446ad1a174e` (tag v0.16.7). No RPC call was made: read-only calls
cannot show versioned-state internals, and they interpret rather than compile.

## Provenance: rebuilt, checked and kept

The work directory did not exist when this run started, so there was no earlier draft. Everything here was
written in this cycle.

| Item | Status |
|---|---|
| `cycles/048/monad-compiled-guards/src/.../version_stack.hpp`, `execute_message.cpp` | Re-fetched at the same commit and byte-identical (`cmp`). The copies under `src/` here are the re-fetched ones. |
| Other Monad files (`state.cpp`, `state.hpp`, `account_state.hpp`, `account_substate.hpp`, `block_state.cpp`, `state_deltas.hpp`, `execute_transaction.cpp`, `evmc_host.{hpp,cpp}`, `runtime/{storage.hpp,context.cpp,call.cpp,exit.cpp}`) | Fetched in this cycle at the same commit. sha256 values are in `src/monad@2690448babbf/SOURCE.txt`. |
| The 048 claims that the four sites can run after the interpreter's out-of-gas point and that such a frame always fails (048 P1) | Taken as the premise the brief gives. They were not rerun. The port here treats any write followed by a non-success status, which covers every outcome of those sites. |
| pc to source mapping of the brief's sites | Rechecked. Private tree built (solc 0.8.26, via_ir, default profile), and `harness/tstore_sites.py` decoded the runtime and source map: pc 2783 is `CurrencyReserves.sol:22`, 8969 `Lock.sol:11`, 9128 `Lock.sol:18` and 12704 `NonzeroDeltaCount.sol:29`, all TSTORE (0x5d). There are five more TSTOREs: 2829 and 2863 (`CurrencyReserves.sol:28`), 12597 (`CurrencyDelta.sol:38`), 12785 (`NonzeroDeltaCount.sol:19`) and 13538 (`CurrencyReserves.sol:22`). All nine reach the same host path (`storage.hpp:47-60` -> `evmc_host.cpp:228-241` -> `State::set_transient_storage`, `state.cpp:406-410`), so the port covers every one. No hash or length of the bytecode was computed. |

## Mechanism (source reading)

- **Transient storage is part of the versioned account.** `AccountState::transient_storage_` is an
  `immer::map` member (`account_state.hpp:70`). `set_transient_storage` replaces the map (`:151-154`).
  `State::set_transient_storage` goes through `current_account_state` (`state.cpp:406-410`, `73-86`), which
  marks the address dirty in the current frame (`:82-84`) and returns `VersionStack::current(version_)`. That
  call copies the whole `AccountState` into a new top entry when the frame has not written yet
  (`version_stack.hpp:68-78`). Reads use `recent()` (`state.cpp:62-71`, `322-326`).
- **Frame lifecycle.** `pre_call` pushes (`execute_message.cpp:112`). An insufficient-balance sender pushes and
  then immediately calls `pop_reject` (`:117-121`). `post_call` calls `pop_accept` only for `EVMC_SUCCESS`
  (`:174-176`); every other status, including Error, OutOfGas and `EVMC_MONAD_RESERVE_BALANCE_VIOLATION`, goes
  to `reject_frame -> State::pop_reject` (`:143-162`, `177-179`). The VM's result struct is what reaches the
  branch. A compiled frame that writes and then exits Error or OutOfGas returns `gas_left = 0` with a
  non-success code (`context.cpp:156-176`), so it is rejected.
- **Top-level frame.** `execute_call_message` with `depth == 0` uses the same `post_call` (`:321-335`).
  Reserve-balance violation turns success into rejection (`:322-331`). After the top-level pop, `BlockState::merge`
  asserts every stack is size 1 at version 0 and copies only `account_` and `storage_`
  (`block_state.cpp:194-250`). Transient storage is never merged. Every transaction, and every retry, builds a
  fresh `State` (`execute_transaction.cpp:458`, `484`) whose accounts load from block state with empty
  transient maps (`state.cpp:51-60`).
- **Why `pop_reject` cannot miss or over-drop.** Within frame v every dirty address has its top entry at
  version v: `current(v)` creates it, and a child v+1 leaves it at v whether it is accepted (merged or relabelled
  to v, `version_stack.hpp:87-95`) or rejected (only a v+1 top is popped, `:106-108`). `pop_accept` re-marks
  each address dirty in the parent (`state.cpp:145-147`), which keeps this invariant one level up. So
  `pop_reject(v)` removes exactly frame v's entry, and the entry below it holds the parent's view, accepted
  children included. If the stack becomes empty the account is erased and reads fall back to `original_`,
  which is the transaction-start state: every earlier write would still have an entry at a lower version
  (`state.cpp:155-181`). The `vs_reject_always` row below backs this up empirically: making `pop_reject` pop
  even when the top version differs changes no outcome in 1.5M cases, so that branch is never reached.

## Port and reference (`harness/monad_state_port.py`)

- `VersionStack` (`version_stack.hpp:26-112`), `AccountState` with balance, `storage_` and
  `transient_storage_` (`account_state.hpp:49-155`, with copy-on-insert semantics), and `State` (`original_`,
  `current_`, `dirty_`, `version_`, `push` / `pop_accept` / `pop_reject`, `current_account_state`,
  `recent_account_state`, transient and persistent storage, balances; `state.cpp:51-181`, `322-410`).
- `MonadHost`: `pre_call` with value transfer and the insufficient-balance reject, `post_call` / `reject_frame`,
  the reserve-balance violation at depth 0, and the end-of-transaction merge assertions and merge content
  (`block_state.cpp:200-201`).
- `RefHost`: the EIP-1153 reference. One journal holds transient writes, storage writes and balance changes.
  Any non-success frame rolls back to its entry snapshot, and transient storage is discarded at the end of the
  transaction.
- The differential (`harness/enumerate_frames.py`) runs the same program on both. It compares the full visible
  state (TLOAD and SLOAD of every address and key, plus every balance) after frame entry, after every op, after
  every child return and after the top-level pop. It then compares the merged post-transaction state. Finally
  it checks that a fresh `State` for the next transaction reads 0 from every transient slot. A port assertion
  (for example the merge's `size()==1 && version()==0`) counts as a flag, and the first diverging observation
  before it is reported.

## Results (no faults)

| Run | Space | Cases | Differences |
|---|---|---|---|
| `exhaustive` | Every ordered tree of 1-3 frames. Per frame: address in {PM, X}; status in {Success, Revert, Error, OutOfGas}, plus reserve-balance violation at top level; one of {none, tstore k0, increment k0, tstore k1} in every gap before, between and after child calls | 1,315,880 | 0 |
| `exhaustive4` | Every ordered tree of exactly 4 frames (depth up to 4), with gap ops {none, increment k0} | 3,276,800 | 0 |
| `pmflow` | `EOA -> C(top) -> PM.unlock -> C.unlockCallback -> PM.op (x1 or x2 siblings) -> {none, token T, hook H}`. PM.op writes CurrencyDelta, NonzeroDeltaCount, CurrencyReserves and RESERVES, calls the leaf, then optionally makes late writes (CurrencyReserves reset and NonzeroDeltaCount). unlock writes Lock before the callback and optionally after it (pc 9128). Every status at every level | 840,960 | 0 |
| `random` (seed 50) | Up to 8 frames, depth up to 5. Addresses {C, PM, T, H}, keys {k0, k1}, ops tstore / increment / sstore, call value 0 or 1 (insufficient-balance path), preset storage | 300,000 | 0 |
| `targeted_cases.py` | Seven named cases: late tstore then Error, and then OOG, as the top-level call; a nested late tstore whose Error the callback catches; accepted then rejected sibling; rejected then accepted sibling; depth-4 hook Error; top-level reserve-balance violation | 7 | 0 |

Coverage counted by `classify()` (in the JSON files): in `exhaustive4`, 2,170,880 programs have a write after the
last call in a frame that ends in Error or OutOfGas (655,360 of them in the top-level frame), and 614,400 have
an accepted child followed by a rejected sibling. In `pmflow` the corresponding counts are 811,728 (336,384 at
top level) and 155,520, and 829,440 programs reach depth 4 below the top-level frame.

## Negative controls

| Fault (switch) | What it plants | exhaustive | pmflow (first 200,000) | random (seed 50, 20,000) |
|---|---|---|---|---|
| `error_accept` | `post_call` calls `pop_accept` for Error (the brief's control) | 627,742 of 1,315,880 | 160,088 | 11,606 |
| `transient_outside` | Transient map kept in `State`, not in the versioned `AccountState` (the brief's control) | 1,269,408 | 199,916 | 16,966 |
| `vs_nomerge` | `VersionStack::pop_accept` always relabels and never merges | 211,320 | 43,940 | 5,359 |
| `dirty_noprop` | `State::pop_accept` does not re-mark dirty addresses in the parent | 258,510 | 167,492 | 8,085 |
| `accept_norelabel` | `pop_accept` leaves a single child entry at version v+1 (accepted write lost after a rejected sibling) | 493,650 | 200,000 | 10,397 |
| `ref_keep_oog` (reference side) | Reference keeps the writes of an OutOfGas frame | 627,742 | 156,656 | 11,547 |
| `vs_reject_always` | `pop_reject` pops even when the top version is not v | 0 (inert, see Mechanism) | 0 | 0 |

The two counterexample shapes the brief names were each produced by a planted fault:

- **A rejected frame's write visible after its pop.** With `error_accept`, the first flagged exhaustive case is
  a top-level PM frame `tstore k0` -> Error. After the pop the port reads `PM.k0 = 1` and the reference reads 0.
- **An accepted child's write lost after a rejected sibling.** With `accept_norelabel`, the
  `accepted_then_rejected_sibling` targeted case flags (`diff_then_assert`). After the OutOfGas sibling returns,
  the port reads `PM.delta = 0` and `PM.count = 0`, while the reference keeps the accepted child's `delta = 2`
  and `count = 1`.

Agreement with the EIP-1153 reference is checked on the same sequences in every row above. The reference
itself is shown to be sensitive by `ref_keep_oog`.

## Not covered

- A running Monad node. No RPC was used. Whether this PoolManager is compiled on Monad at all, and the
  compiled-gas claims of cycle 048, were not re-derived.
- C++ behaviour beyond the port: immer map semantics are assumed persistent (copy on insert), and exceptions in
  host callbacks (`MONAD_CATCH` -> `stack_unwind`) abort the block rather than return a status. Neither path was
  modelled.
- `execute_create_message` (`execute_message.cpp:182-292`) was read but not ported: the PoolManager never
  CREATEs. Its pushes and pops follow the same pattern (`push` at `:246`, then accept or `reject_frame`).
- Precompile frames (`check_call_precompile`) and DELEGATECALL value semantics were not modelled. TSTORE
  under STATICCALL exits Error (`storage.hpp:51-53`) and is covered as an Error status.
- The parallel-execution layer: `can_merge` / retry (`execute_transaction.cpp:471-497`) re-executes with a new
  `State`, so transient storage cannot cross that boundary. Validation of the optimistic read set was not
  ported.
- Monad revisions other than this commit.

## Commands

Run from `research/network-risk/cycles/050/monad-frame-rollback-pop-reject/`:

```
mkdir tree && cp -r /home/user/v4-core/{src,test,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib
rm -rf tree/test tree/src/test && mkdir tree/test && (cd tree && forge build --offline)
python3 -I harness/tstore_sites.py tree/out > results/tstore_sites.txt
sh harness/run_all.sh      # exhaustive, exhaustive4, pmflow, random seed 50 300000; controls error_accept,
                           # transient_outside, vs_nomerge, dirty_noprop, ref_keep_oog
sh harness/run_final.sh    # reruns the unfaulted sweeps with the final harness; controls accept_norelabel,
                           # vs_reject_always; targeted_cases.py
python3 -I harness/enumerate_frames.py <exhaustive|exhaustive4|pmflow|random> [--fault F] [--seed 50] [--n N] [--out FILE]
python3 -I harness/targeted_cases.py
```

Seeds: `random` uses `random.Random(50)`. Everything else is deterministic enumeration. Python 3 standard
library only. Monad commit `2690448babbf78f664611aa7c4382446ad1a174e`. `tree/out` and `tree/cache` were deleted
at the end.

Note on ordering: the five controls in `run_all.sh` ran before two later harness edits. Those edits added the
`accept_norelabel` / `vs_reject_always` switches and reported the first divergence before a port assertion.
Neither edit changes the code paths of those five faults. The unfaulted sweeps were rerun with the final
harness by `run_final.sh`, and the figures above come from that rerun.
