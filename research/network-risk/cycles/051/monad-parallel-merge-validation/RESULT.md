# monad-parallel-merge-validation (cycle 051)

**I found no break of an invariant on unmodified src/ through Monad's optimistic execution, can_merge and merge.** There are no candidates and no leads.

## Provenance of this run
- The work directory did not exist when this run started. There was no earlier draft, so every file here was written in this run.
- Monad source: category-labs/monad @ 2690448babbf78f664611aa7c4382446ad1a174e, fetched this cycle.
  - Most files came from raw.githubusercontent.com.
  - The rest came from a blobless `git fetch --depth 1` of that commit. The clone was removed afterwards.
  - The cited files are kept in `src/m/` (see `src/m/SOURCE.txt`). The five files also used by cycle 050 compare byte-identical (`cmp`) with the clone.
- Base port: the VersionStack class from `cycles/050/monad-frame-rollback-pop-reject/harness/monad_state_port.py`. I reread it line by line against `version_stack.hpp:26-112` and kept it. Everything else in the port is new and line-referenced.
- No forge, no RPC, no git history. Python only, run with `python3 -I`.

## Mechanism (read and quoted from the C++)
**can_merge** (`block_state.cpp:156-192`). For every address in `state.original()`:
- If the Account (balance, nonce, code_hash, incarnation) differs from the block state's `.second`, it calls `try_fix_account_mismatch` (BS:167-175).
- Every storage key that was read or written must equal the block value (BS:177-183).
- A key the block state does not know must have original value 0 (BS:184-188).

**merge** (`block_state.cpp:194-251`):
- Writes the recent account and its storage into the block state.
- For an account deleted during the transaction, it clears the account's storage in the block state and records which storage keys it had (BS:238-249).

**Recording in state.cpp:**
- Account reads are recorded at ST:51-60.
- Storage reads are recorded at ST:282-289 and 309-317.
- Storage writes read the original value first and record it (ST:384-397).
- `get_balance` (ST:233-241) calls `set_validate_exact_balance()` (ST:236).
  - BALANCE reaches it through `evmc_host.cpp:83-88`.
  - SELFBALANCE reaches it through `vm/runtime/environment.cpp:55-58`.
  - Sender validation reaches it through `validate_monad_transaction.cpp:49`.

**Relaxed balance validation for value transfers:**
- `execute_message.cpp:48-55` (`sender_has_balance`) calls `record_balance_constraint_for_debit` (ST:712-742), which records:
  - `min_balance = original - (current - debit)` when `current >= debit`;
  - otherwise, a demand for the exact balance.
- `try_fix_account_mismatch` (ST:650-710) refuses the fix when any of these holds:
  - the original or actual account is dead;
  - code hash, incarnation or nonce differ;
  - `!relaxed_validation_` (ST:675-677);
  - an exact balance was demanded (ST:678);
  - `actual < min_balance` (ST:682).
- Otherwise it shifts the recent and original balances by `actual - original`.
- The fields are declared at `account_state.hpp:159-213` (`validate_exact_balance_`, `min_balance_`).

**Production setting:** relaxed merge is off.
- `execute_transaction.cpp:458` and `:484` construct `State state{block_state_, Incarnation{...}}`.
- `state.hpp:97` defaults `relaxed_validation` to false.
- `relaxed_validation` appears nowhere except `state.hpp` and `state.cpp`. No `State` construction passes a third argument (`results/relaxed_callers.txt`).
- Every balance mismatch on a merge-time account therefore leads to a retry.

**Driver** (`execute_transaction.cpp:458-499`):
1. Execute on the shared block state.
2. Wait for the previous transaction (`prev_`).
3. Run `can_merge`, then `execute_final` and `merge`.
4. Otherwise re-execute on the merged state, with `MONAD_ASSERT_THROW(can_merge)` at ET:491.

**src/ side:**
- The PoolManager never reads its own native balance on a native path:
  - `sync(native)` only resets (`PoolManager.sol:281-283`);
  - `_settle` native uses `paid = msg.value` (`:353-354`);
  - `balanceOfSelf` is called only in the ERC-20 branches (`:285`, `:359`).
- Native payouts are only `CALL` with value (`Currency.sol:45-53`).
- Claims, allowances, pool slots and `protocolFeesAccrued` are ordinary storage. They are checked by the same BS:177-189 loop, which has no per-key or per-address exemption.

## Harness (`harness/`)
- **`monad_merge_port.py`** is the port. It covers:
  - Account values;
  - OriginalAccountState with `validate_exact_balance_` and `min_balance_`;
  - VersionStack;
  - State: original/current/recent, get/set storage, get_balance, add/subtract balance, transient storage, push/pop, destruct_touched_dead, try_fix, record_balance_constraint_for_debit;
  - BlockState: read_account, read_storage, can_merge, merge;
  - call frames per EM:108-180;
  - the ET:438-500 driver.
  - Every branch goes through `trace(tag, outcome)` against the table `BRANCHES`, which holds the C++ line and condition text.
- **`pm_programs.py`** holds PoolManager-shaped bodies written from src/:
  - unlock with the NonzeroDeltaCount check;
  - burn via `_burnFrom` with allowance/operator;
  - mint, take (native CALL and ERC-20 transfer), settle{value};
  - ERC-6909 transfer and transferFrom;
  - `_accountDelta` in transient storage.
  - It also has an independent serial reference host (whole-world snapshot per frame).
- **`enumerate_blocks.py`** is the schedule model. For every BlockState read made during the first execution of transaction i, it picks the number p (0..i) of earlier transactions already merged, with p nondecreasing within the transaction. It explores all such vectors by DFS. p = 0 everywhere is "execute on the block-start state"; the other vectors cover executions that span merges.
  - It then runs can_merge, merge and retry exactly as in ET, and compares the merged world (all balances, nonces and storage) and the receipt statuses with serial execution.
- **`transcription_check.py`** is the mechanical cross-check:
  - It extracts every `if (...)` condition, with its line, and every called identifier from the C++ bodies of `BlockState::can_merge`, `BlockState::merge`, `State::try_fix_account_mismatch` and `State::record_balance_constraint_for_debit`.
  - It compares them with the port's `BRANCHES` and `CALLS`.
  - It records one case for each outcome (taken and not taken) of every branch.
- **`unit_branches.py`** covers branch outcomes that no PoolManager-shaped block reaches: original or actual account absent, code or incarnation changed, recent account deleted, a storage key unknown to the block state, merge of a deleted account. Each case checks the port's return value against the value the C++ text gives.
- **`make_cpp_mutants.py`** writes C++ copies with one branch deleted.
- **`targeted.py`** runs named single cases.
- **`run_all.sh`** runs everything. Run it from the unit directory: `sh harness/run_all.sh`. It is deterministic and uses no seeds; it took 7m37s.

**Genesis (identical for both sides):**
- EOAs EA, EB, EC: 100 each.
- Routers RA, RB, RC.
- PM native balance 15; claims are RA 10 native and RB 5 native, so the balance exactly covers them.
- RA holds 7 token claims; TOK balance of PM is 7.
- Allowance RA→RB of native claims: 6.
- Wallet W: 6. Coinbase: 1.
- Gas price 0.

**Transaction menu (main):**

| Name | What it does |
|---|---|
| btA_N6, btA_N5 | burn+take of RA's native claim, the same claim (6+5 > 10) |
| btA_T7 | burn+take of a different claim (the token claim) |
| btB_N5 | the second account's native burn+take |
| btB_fromA_N6 | RB burns RA's claim through the allowance, then takes |
| trA_N8 | ERC-6909 transfer |
| tfB_A_N6 | ERC-6909 transferFrom of the same balance |
| mintB_N4 | settle{4} then mint |
| stC_N3 | settle{3} then take native to EB |

The aux menu adds:
- obs: a contract stores BALANCE(PM);
- payA5 and payB5: wallet W pays 5 twice out of 6, with the same CALL-with-value shape as Currency.sol:48;
- plus mintB_N4, btA_N6 and stC_N3.

## Results

**Main menu: every ordered block of 2 and 3 transactions.**
- 810 blocks and 91,206 schedules per mode.
- `relaxed=0` (production): 0 divergent, 93,519 retries.
- `relaxed=1` (hypothetical): 0 divergent, 71,753 retries. The fix path was taken on the accepted merges.
- No `ET:491` assert was hit.
- `results/main_relaxed{0,1}.json`

**Aux menu: 252 blocks and 11,388 schedules per mode.**
- 0 divergent in both modes.
- `results/aux_relaxed{0,1}.json`

**Targeted cases** (`results/targeted.json`), all equal to serial in both statuses and world:
- the same claim burned twice is retried, and the second transaction fails as in serial;
- transferFrom 6 then transfer 8 of 10: retried, and the second fails;
- two native takes by two accounts with relaxed on: merged without retry, PM ends at 4 = claims 4;
- mint{4} then a native take with relaxed on: PM ends at 13 = claims 13;
- the BALANCE observer is retried;
- wallet double pay: the second is retried and fails as in serial.

**Transcription:**
- All 24 branch conditions with their line numbers, and all called identifiers, match in the four functions (`results/transcription.json`).
- Branch coverage, combining 2-transaction enumeration and `unit_branches.py` (15/15 cases ok): both outcomes of every branch except BS:212 False. That branch is the code-hash-found path of merge's code loop, which the port does not model because the programs create no code.

## Negative controls (each must flag)

| Fault | Where | Result |
|---|---|---|
| storage left out of can_merge (`cm_no_storage`) | BS:177-189 skipped | relaxed=0: 207/810 blocks, 6,055 schedules diverge. relaxed=1: 341 blocks, 9,835 schedules. Targeted, relaxed=1: RA's claim burned twice, PM native 3 vs claims 9 (serial 9/9), EB +6 paid from a stale claim. Targeted, relaxed=0: tf 6 + tr 8 both succeed, claims total 21 vs PM native 15. |
| BALANCE/SELFBALANCE read treated as relaxed (`opcode_balance_relaxed`, ST:236 skipped for opcode reads only, relaxed=1) | MonadHost.balance | 30/252 blocks, 708 schedules diverge. Targeted: [btA_N6, obs] stores 15 where serial stores 9. |
| same, ST:236 skipped for every read (`balance_read_relaxed`) | State.get_balance | 32 blocks, 808 schedules |
| min_balance check removed (`no_min_balance`) | ST:682 | 29 blocks, 103 schedules. [payA5, payB5] stops on the `ST:698` assert, an overdraft the C++ asserts against. |
| one branch deleted from a C++ copy | `src/mutants/block_state.del_BS185.cpp` and `src/mutants/state.del_ST678.cpp` | transcription_check exits 1 and reports the missing BS:185 / ST:678 branch, plus the shifted line tags (`results/negctl_transcription_*.log`) |

## What this does not cover
- Gas fees are zero. Upfront cost, refund and coinbase reward are added at 0, so sender and coinbase balance conflicts from gas are not modelled. Their reads are exact-validated anyway (ST:236 via validate, ET:344).
- Monad reserve-balance checks (`category/execution/monad/reserve_balance.cpp`) are not modelled. They read through `get_original_balance` / `get_balance` and are therefore exact-validated.
- The PoolManager's own accounts are contracts, not EOAs with delegation. Hooks, swaps and protocolFeesAccrued writes are not enumerated as transaction types; they are storage under the same loop.
- The code map is not modelled: BS:209-216, State::code_, and contract creation and selfdestruct inside a transaction.
- The schedule model assumes that the block state changes only at merges. That holds for `state_`, which merge alone writes, apart from read-emplacing the block-start value.
- The search for relaxed callers covered `category/execution`, `category/rpc`, `cmd/monad`, `category/vm/runtime` and `zkvm/guest` at this commit. Other directories were not checked out.
- The live Monad node was not probed; this is analysis only, with no RPC.

## Commands
```
cd /home/user/v4-core/research/network-risk/cycles/051/monad-parallel-merge-validation
sh harness/run_all.sh
python3 -I harness/targeted.py results/targeted.json
python3 -I harness/enumerate_blocks.py main --len 23 --relaxed 0 --out results/main_relaxed0.json
```
