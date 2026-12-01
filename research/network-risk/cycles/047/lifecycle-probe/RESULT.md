# cycle 047 / lifecycle-probe: transient storage, revert and out-of-gas rollback, gas forwarding

No break of an invariant was found on unmodified `src/`. No candidate, no open lead.

Invariant under test (HUNT invariant 4): lock, deltas, nonzero-delta count and synced reserves are intact across
reverted and out-of-gas subcalls and clean at transaction boundaries, and no path lets a failed subcall leave a
credit behind.

Work directory: `/home/user/v4-core/research/network-risk/cycles/047/lifecycle-probe/` (called `$W` below).

## What was rebuilt and what was kept from the stopped earlier run

| file found | verdict |
|---|---|
| `harness/Lifecycle.t.sol` (draft) | Rebuilt. The draft's sweeps did not run to the end (its direct sweep reported "never succeeded" when the true threshold was 0, its sub-frame sweep ran out of test gas), it compared a hand-picked list of storage slots, had no initialize hooks, no zero-amount operations, no refused operations, and no planted faults. |
| `harness/Driver.sol` (draft) | Rebuilt. The draft kept its digest in storage (rolled back with the frames it was meant to observe), returned no marks from inside reverted frames, and never used its `broken` switch. |
| `harness/partb.py` (draft) | Rebuilt (script assembler, calldata programs, field labels, gas parsing). |
| `results/partA_run1..3.log`, `results/partA_sweep.log` (draft logs) | Discarded; superseded by this run's logs. |
| `results/src_sha_project.txt`, `results/src_sha_tree.txt` | Checked and kept: recomputed sha256 of the 46 files of `/home/user/v4-core/src` (without `src/test`), 0 mismatches; `diff -rq /home/user/v4-core/src tree/src` differs only by the absent `src/test`. |
| `src/eip/eip-1153.md` | Checked and kept: fetched again from `https://raw.githubusercontent.com/ethereum/EIPs/master/EIPS/eip-1153.md`, same sha256 `c0e7a2e7…e1c40`. |
| `tree/` (private tree) | Kept after the `diff` above; its `test/` was replaced. |

Everything else in `harness/`, `results/`, `raw/`, `tree2/` was written in this run.

## Part A, local: failure battery around the unmodified PoolManager

Source: `harness/Lifecycle.t.sol` (sha256 `1cfe4842…8740d`), run in `tree/` against `PoolManager.sol:PoolManager`
compiled with the default profile (solc 0.8.26, via_ir, 44444444 runs, cancun). forge 1.5.1-stable (revm).
Fuzz seed `0x4444`, 1000 runs (project `foundry.toml`). The test gas limit was raised with the environment
variable `FOUNDRY_GAS_LIMIT` only; `foundry.toml` is unchanged.

Snapshot compared before and after every failed subcall: 19 transient slots through `exttload` (lock, count,
synced reserves, synced currency, deltas of 5 attacker accounts in 3 currencies), 51 PoolManager storage slots
through `extsload`, native and token balances of 5 accounts and the PoolManager. The storage slot set is every
slot any PoolManager call wrote while the suite seeds itself (recorded with `vm.record`); every failing call is
recorded as well and the test fails if it writes a PoolManager slot outside the set. Each snapshot also requires
`count == number of nonzero deltas`. Each job runs inside a real `unlock` that must end with lock closed, count
zero, every tracked delta zero, `take` outside the lock refused with `ManagerLocked`, attacker value per currency
not higher than before and (when the subject failed) the PoolManager's balances not lower.

Operations (22): sync, settle (token, native, zero), settleFor (native, token), take (token, native, zero),
clear (exact and refused), mint (10, 0), burn (own and with allowance), swap (hooked pool, hookless native pool),
modifyLiquidity add and remove, donate, nested unlock, initialize with hooks.

| kind | what fails, how | cases | result |
|---|---|---|---|
| A matrix | a sub frame does the op, then REVERT / INVALID / burn all gas / 300000-byte revert data; the op itself inside STATICCALL and the sub frame inside STATICCALL | 110 | unchanged |
| A sweep | sub frame given every 61st gas allowance from 0 up to its own revert, then every single allowance in the last 2561 | 22 ops, 75,369 attempts | unchanged at every allowance |
| A fuzz | (op, mode, allowance in 0..1,000,000) | 1000 runs | pass |
| B matrix | token `transfer`, token `balanceOf`, native payee, each of the 10 hook callbacks: REVERT, INVALID, burn all gas, revert-data bomb, return-data bomb, SSTORE (static violation for `balanceOf`), `false`, empty return, wrong selector, 31-byte return, "use all gas then return"; with re-entrant take / mint / sync before failing; outer gas 20,000,000, 3,000,000, 400,000 | 735 | every call that must fail fails, state unchanged |
| B fuzz | (op, target, mode, re-entrant action, outer gas 0..3,000,000 or ample) | 1001 runs | pass |
| C sweep | the PoolManager call itself with every 61st allowance from 0 to first success, then every allowance in the last 2561 below the exact threshold | 22 ops, 108,744 attempts | unchanged whenever it fails |
| C fuzz | (op, allowance 0..400,000) | 1001 runs | pass |
| D matrix | `unlockCallback` does the op then: returns without settling, REVERT, INVALID, burn, bombs, settles and returns, settles and returns data, settles and returns with about 60 gas left | 242 | an unlock with an open delta fails with `CurrencyNotSettled` in all 15 delta-leaving ops; failing callbacks leave nothing |
| D sweep | whole unlock (callback settles) at every 61st allowance, then the last 2561 | 22 ops, 73,130 attempts | unchanged whenever it fails, clean when it succeeds |
| D fuzz | (op, callback mode, allowance 0..1,500,000) | 1000 runs | pass |
| H sweep | the external callee returns successfully after using all but about 200 gas, so the PoolManager continues only on what the engine kept back: allowances 0..60,000 step 61, then to 2,000,000 step 1999, for all 17 (op, callee) pairs | 33,235 attempts, 15,987 failed | unchanged in all failed attempts |
| H unlock sweep | the callback settles and returns with about 60 gas left: 0..150,000 step 61, then to 400,000 step 997 | 22 ops, 59,642 attempts, 22,785 failed | unchanged in all failed attempts |
| E | `sync` of a token whose `balanceOf` fails, then `settle` | 5 modes | sync fails, later settle reports 0 |

Total 350,120 gas-sweep attempts, 1,087 matrix cases, 4,002 fuzz runs; 29 of 29 tests pass
(`results/partA_unmodified_full.log`, `results/partA_counts.json`).

Why step 61 covers "before and after each TSTORE and SSTORE": between two consecutive writes of the callee at
least the price of the second write is spent (TSTORE 100, SSTORE at least 100), so each "writes done so far"
state spans at least 100 units of allowance; a step of 61 lands in every one of them.

Trace witnesses that the out-of-gas really lands inside the PoolManager after its external call returned
(`results/traces2/*.txt`, read with `harness/witness.py`):

- `sync`: allowances 1960, 1980, 2000, 2020: `FToken::balanceOf -> [Return]`, then `PoolManager::sync ← [OutOfGas]`.
- `swap`: allowances 19800 and 22600: `beforeSwap -> [Return]`, then `PoolManager::swap ← [OutOfGas]` (at 22600 after the `Swap` event, i.e. after the pool state writes); with a gas-eating `beforeSwap` at 200,000.
- `unlock`: allowances 40000, 46200, 52400, 58600 with a callback that returns with about 60 gas left:
  `CbFailer::unlockCallback -> [Return] 0x`, then `PoolManager::unlock ← [OutOfGas]`.
- `take` (token and native): no allowance produces this state. After the payout returns the PoolManager needs
  under about 100 gas and always has at least that from the 1/64 it kept; near the threshold it is the payee
  that runs out (traces `kind0_op4_tgt0_mode11_8560.txt`, `kind0_op5_tgt2_mode11_9900.txt`).

Observation (not a defect): `settle{value: 10}()` succeeds with explicit gas 0, on the 2300 stipend alone
(`test_F_settleUnderStipend`), as EIP-1153 allows (TSTORE is exempt from the stipend check, EIP text line 16).

### Planted faults (second private copy `tree2/`, `harness/make_mutants.py`)

| fault | where | result of the same 29 tests |
|---|---|---|
| M1b: delta and count TSTOREs moved before the zero-delta check (`if (delta == 0) return;`, the one check in the lifecycle that fails without reverting) | `PoolManager._accountDelta` | Killed: the suite cannot seed, `CurrencyNotSettled()` in `setUp` (the zero-amount operations of the seeding unlock disturb the count, so the unlock cannot end). |
| M2: delta applied, transfer result not checked, revert removed | `PoolManager.take` | Killed: "pm op succeeded although its external call failed op 5 mode 1 tgt 2". |
| M3: lock close skipped when the callback returned data | `PoolManager.unlock` | Killed: "lock left open" in `test_D_callback_matrix` and `testFuzz_D_callbackGas`. |
| M1a: delta TSTORE moved before the exact-amount check that reverts | `PoolManager.clear` | Survives, 29 of 29 pass. This is the expected result, not a gap: on an engine that follows EIP-1153 the revert undoes the moved TSTORE, so the copy behaves identically. A TSTORE before any reverting check is protected only by the engine's rollback, which is what Part B measures. |

Logs: `results/partA_mutant_M1a.log`, `…_M1b.log`, `…_M2.log`, `…_M3.log`.

## Part B, on the 21 networks, read-only

Method. The unmodified PoolManager was deployed on local anvil 1.5.1 by a scratch key at nonce 0, a minimal
token at nonce 1 and the driver at nonce 2; their runtime code was read back (`results/codes.json`):

- PoolManager `0x9c4cb33a7cb115b64415e5c7f2823c2603c4bebb`, 24,009 bytes, sha256 `d9fd214a…1cf4`. It equals the
  compiled artifact except 20 bytes at offset 13618: the `NoDelegateCall` immutable, filled with that address.
- token `0x27c3c15628c003d0d243f8620d5240249e4ffe50`, 459 bytes; driver `0x0e3684b1e224b93295edf318dc41ac87807661a3`,
  8,650 bytes (driver and token built with `optimizer_runs = 200` to fit the code-size limit; the PoolManager
  is the default profile).

One `eth_call` per network (`gas` 16,000,000, block = the endpoint's latest, numbers in `results/partB_table.json`)
with a state override that puts the three codes at those addresses, the owner in PoolManager slot 0 and
1e21 native on PoolManager and driver. The driver (`harness/Driver.sol`) interprets a script passed as calldata
(`harness/partb.py`, `program()`) and returns a digest held in memory and carried through return and revert data:
1,039 state words (68 marks of 12 fields: lock, count, synced reserves, synced currency, three deltas, native and
token balances of PoolManager and driver, ERC-6909 claims; plus ok flags and revert selectors) and 157 gas words.

Sequences in the one call: a settle with value inside a subcall that reverts (inside mark: delta +10; after: 0);
the same subcall out of gas at 3,000 / 8,000 / 15,000 / 22,000 / 30,000 / 45,000 / 60,000 / 200,000; settle with
explicit gas 0 / 300 / 700 / 1500 / 5000; take whose native payout reverts after the delta write; take inside a
reverted subcall; take to a payee that burns all gas; six sets of four nested frames reverting or burning
independently (surviving credit 10, 6, 3, 1, 1, 0); settleFor inside a reverted frame; take whose token transfer
reverts after the delta write; sync, reverted settle, three out-of-gas settles, real settle; mint, reverted burn,
reverted mint, real burn; clear inside a reverted frame; sync / take / mint inside STATICCALL (direct and in a
static frame); nested unlock; a second and third unlock in the same call with the slots read in between (the
pending token sync of the previous unlock is still there, `settle` against it pays 0, `settle{value:1}` with a
token synced is refused with `NonzeroNativeValue`); take / settle / mint outside the lock (`ManagerLocked`);
`sync` outside the lock; forwarding probes; an unlock given 7,000,000 gas in which a subcall burns everything
forwarded and the PoolManager steps that follow (sync, settle 3, take 3) still run on what was kept back.

Reference: the same call against local anvil (`results/ref_anvil.json`); its values were checked by hand against
EIP-1153 (line 62: a reverted frame reverts its transient writes including inner calls; line 64: TSTORE inside
STATICCALL is an exception, TLOAD is allowed; line 16: TSTORE is not subject to the stipend check).

Result: all 21 endpoints accepted the override and returned a digest; **all 1,039 state words are identical on
all 21 networks and equal to the local reference** (`results/partB_compare.json`). After the burning subcall the
PoolManager's following steps ran on every network.

| network | chain | client (`web3_clientVersion`) | block | override | state diffs | gas marks vs local | forwarding | gas at first / last mark minus local |
|---|---|---|---|---|---|---|---|---|
| Ethereum | 1 | reth/v2.11.0-b9abbcc | 26535854 | yes | 0 | same | 63/64 | 0 / 0 |
| Optimism | 10 | op-reth/v2.10.0-65e80332 | 160268229 | yes | 0 | same | 63/64 | 0 / 0 |
| Base | 8453 | reth/v2.5.2-9e380dd/base/v1.5.6 | 64724312 | yes | 0 | same | 63/64 | 0 / 0 |
| Unichain | 130 | op-reth/v2.11.0-rc.1-f3c48c1d | 65386879 | yes | 0 | same | 63/64 | 0 / 0 |
| Zora | 7777777 | conduit-op-reth/v2.5.1-8f0ccac | 54720701 | yes | 0 | same | 63/64 | 0 / 0 |
| Worldchain | 480 | world-chain/v2.8.2-9596311 | 38399802 | yes | 0 | same | 63/64 | 0 / 0 |
| Ink | 57073 | op-reth/v2.11.0-rc.1-f3c48c1d | 62636834 | yes | 0 | same | 63/64 | 0 / 0 |
| Soneium | 1868 | op-reth/v2.11.0-rc.1-f3c48c1d | 31500248 | yes | 0 | same | 63/64 | 0 / 0 |
| Celo | 42220 | reth/v2.2.0-74cc8bb | 84234491 | yes | 0 | same | 63/64 | 0 / 0 |
| X Layer | 196 | reth/v2.3.0-f60420a/xlayer/v0.0.7 | 77366217 | yes | 0 | same | 63/64 | 0 / 0 |
| Arbitrum One | 42161 | nitro/v3.13.0-rc.9+b72783f | 529176161 | yes | 0 | differs | 63/64 | -4827 / -4827 |
| Robinhood Chain | 4663 | nitro/v3.13.0-rc.9+b72783f | 127406609 | yes | 0 | differs | 63/64 | -1887 / -1887 |
| Elysium | 99901 | nitro/vlocal+unknown-unknown | 14604264 | yes | 0 | same | 63/64 | 0 / 0 |
| Polygon | 137 | bor/c7de5655ad3b/v2.13.0-beta2 | 98286517 | yes | 0 | differs | 63/64 | -6720 / -13440 |
| BNB Smart Chain | 56 | Geth/v1.8.2 | 136822070 | yes | 0 | same | 63/64 | 0 / 0 |
| Avalanche | 43114 | avalanchego/1.15.3 | 101906475 | yes | 0 | same | 63/64 | 0 / 0 |
| Monad | 143 | Monad/0.16.7 | 127029952 | yes | 0 | differs | 63/64 | -1640 / +146405 |
| MegaETH | 4326 | mega-reth/v2.3.1-4499c42 | 33338257 | yes | 0 | differs | **98/100** | -140080 / -140660 |
| Tempo | 4217 | tempo/v1.19.2-c0c9372 | 51727022 | yes | 0 | differs | 63/64 | -712400 / -950400 |
| Arc | 5042 | arc/v1 | 34108610 | yes | 0 | same | 63/64 | 0 / 0 |
| HyperEVM | 999 | hyperliquid evm Mainnet | 52742838 | yes | 0 | same | 63/64 | 0 / 0 |

`eth_call` exercises the RPC node's engine; the block producer or sequencer of a network may run a different
build. Nothing here proves more than what the answering client does.

Gas differences and what they imply (state is identical in all of them):

- MegaETH: a call keeps back 2/100 instead of 1/64. Gas not forwarded at a CALL: 184,826 of 9,220,980 (0.02004;
  local 0.01567). Left after a callee burned everything: 19,881 of 997,282 (0.01994; local 15,519, 0.01556).
  PoolManager paying a payee that burns everything: caller left with 0.0390 of its gas (local 0.0304).
- Arbitrum One, Robinhood Chain: a constant amount charged before execution (4,827 and 1,887 gas at the top
  frame, scaled by 63/64 per frame below); every later difference is zero.
- Polygon: +3,360 gas at each of the four first reads of a storage slot in the script (the two token balance
  slots, the PoolManager claims slot, driver slot 0), nothing else; consistent with a cold SLOAD priced at 5,460 on that engine.
- Monad: first-touch costs higher (first marks -1,640 … -13,229), then cheaper per frame and per large return
  (+146,405 at the end). Forwarding 63/64.
- Tempo: writing a new storage slot costs about 250,000 (-712,400 after the two token mints and first touches,
  a further -232,200 at the first ERC-6909 claim write). Forwarding 63/64.
- `settle{value:10}` with explicit gas 0, 300, 700, 1500, 5000: succeeded in all five cases on all 21 networks.

The question for every gas difference was whether any PoolManager path treats a callee's failure, seen with the
caller's kept-back gas, as success or leaves state written. Answer from `src/`: no. The five external call sites
all revert on failure: `src/types/Currency.sol:48-53` (native payout), `:64-86` (ERC-20 transfer), the
high-level `balanceOf` at `:94`, `src/libraries/Hooks.sol:131-137` (every hook), `src/PoolManager.sol:110`
(unlock callback). A larger kept-back fraction only gives the PoolManager more gas to finish or to revert.
Part A kinds B and H (735 cases, 33,235 + 59,642 sweep attempts) exercise exactly this on a 63/64 engine, and
fault M2 shows the check would notice a call site that did not revert.

Negative controls for Part B:

1. One expected field changed by hand in the reference (mark 2, `delta(driver,native)` 0 → 1,
   `partb.py compare --perturb`): the comparison reports 1 difference at index 51 for each of the 21 networks
   (`results/partB_compare_perturbed.json`).
2. Broken PoolManager, local only. No EVM write survives a revert, storage included, so "a TSTORE that survives
   a revert" cannot be emulated by writing storage; it was emulated instead by `PoolManagerMB` (unmodified logic
   plus `poke(slot, value)`, a TSTORE backdoor, deployed at the same scratch address on a second anvil) and the
   driver's `POKE` step, which after the first reverted subcall re-writes the two transient values that subcall
   had written (delta +10, count 1). Digest against the reference: 129 differing words, first
   `mark 2 nonzeroDeltaCount 0 → 1` and `mark 2 delta(driver,native) 0 → 10`; at the end of the call the driver
   holds 10 more native and the PoolManager 10 less (`results/partB_compare_broken.json`). That is the shape a
   non-rolling-back engine would give, and the comparison sees it.
3. Local transaction boundary (`results/partB_local_txboundary.txt`): inside one call `sync(token)` outside any
   unlock leaves synced currency and reserves set; after the same step mined as a local anvil transaction the next
   call reads lock 0, count 0, reserves 0, currency 0.

### Extension: the network's own native-asset token as the ERC-20 currency (Celo, Polygon)

Same PoolManager code and driver logic, but the token is the chain's real contract, not overridden
(`harness/make_dual_driver.py`, `harness/partb_dual.py`, raw answers in `raw/dual/`).

- Celo, `0x471EcE3750Da237f93B8E339c536989b8978a438` (`symbol()` = "CELO", "Celo native asset"), block 0x50556cf,
  reth/v2.2.0-74cc8bb: `balanceOf` equals the native balance at all 24 marks. A token payment and settle, a token
  take, a native take and a native settle, each inside a reverted or out-of-gas subcall, leave every field as
  before (6 equalities). `settle{value:1}` while the CELO token is synced is refused (`NonzeroNativeValue`).
  One native payment of 9 followed by `sync(CELO)` and `settle()` credits 9 once (token delta 0). `sync(CELO)`,
  native take of 5, `settle()` reverts (balance below synced reserves). Balances at the end equal the start.
- Polygon, `0x0000000000000000000000000000000000001010` (`symbol()` = "POL"), block 0x5dbbf99, bor v2.13.0-beta2:
  `balanceOf` equals the native balance at all marks; `transfer` without value returns `false`, so a payment
  through the token interface moves nothing and `take` of that currency reverts (`WrappedError`). Same
  equalities, same refusals, no credit.
- Control: the same comparison does report a difference where state really changes (mark 7 against mark 6, mark
  20 against mark 11, both networks).

## Candidates

None.

## Leads

None open. Every observed difference between networks was a gas quantity; each was checked against the question
above and closed.

## What this unit could not cover

- Clearing of transient storage at a transaction boundary on the networks: one `eth_call` is one transaction.
  It would need two transactions in one simulation (`eth_simulateV1`, not in the allowed method list) or sent
  transactions (forbidden). Checked on local anvil only.
- Block producers and sequencers: only the RPC node's engine answered (one endpoint per network; no state
  difference arose, so no second endpoint was used).
- Part A runs on revm only. Hooks with return-delta permissions and dynamic-fee pools are not in the battery.
- Between the fine windows the gas sweeps step by 61 (argument above); `take` cannot be made to run out of gas
  inside the PoolManager after its payout returned.
- Native-asset token contracts other than Celo's and Polygon's (Arc, Tempo, X Layer, HyperEVM and others) were
  not used as currency.
- `results/traces/` holds trace files from an earlier state of the test file; a relative-path removal was refused
  by the tool's safety check and they were left in place. `results/traces2/` is the set to read.

## Commands

```
W=/home/user/v4-core/research/network-risk/cycles/047/lifecycle-probe

# private trees (out and cache were deleted at the end)
mkdir -p $W/tree/test && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} $W/tree/ && ln -s /home/user/v4-core/lib $W/tree/lib
cp $W/harness/Lifecycle.t.sol $W/harness/Driver.sol $W/tree/test/
mkdir -p $W/tree2/test && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} $W/tree2/ && ln -s /home/user/v4-core/lib $W/tree2/lib
python3 -I $W/harness/make_mutants.py /home/user/v4-core/src/PoolManager.sol $W/tree2/src && cp $W/harness/Lifecycle.t.sol $W/tree2/test/

# Part A (fuzz seed 0x4444, 1000 runs, from foundry.toml)
cd $W/tree  && FOUNDRY_GAS_LIMIT=9000000000000000 forge test -j 3 -vv --match-contract LifecycleTest
cd $W/tree2 && for m in M1a M1b M2 M3; do FOUNDRY_GAS_LIMIT=9000000000000000 PM_ARTIFACT=PoolManager$m.sol:PoolManager$m forge test -j 3 -vv --match-contract LifecycleTest; done
# trace witness, example
cd $W/tree && FOUNDRY_GAS_LIMIT=9000000000000000 G_KIND=1 G_OP=2 G_MODE=12 G_FROM=40000 G_TO=58700 G_STEP=6200 forge test --match-test test_G_traceWitness -vvvv > t.txt && python3 -I $W/harness/witness.py t.txt unlock
#   kind 0: G_OP=0 G_TGT=1 G_MODE=0 G_FROM=1960 G_TO=2020 G_STEP=20 (sync); G_OP=9 G_FROM=17000 G_TO=25400 G_STEP=2800 (swap)

# Part B (the reference must be taken on a fresh anvil, before the transaction-boundary step)
cd $W/tree && forge build && FOUNDRY_OPTIMIZER_RUNS=200 forge build test/Driver.sol --out out_driver --cache-path cache_driver
anvil --port 8571 --silent &
python3 -I $W/harness/partb.py deploy http://127.0.0.1:8571 $W/tree/out $W/tree/out_driver PoolManager $W/results/codes.json
python3 -I $W/harness/partb.py run   $W/results/codes.json http://127.0.0.1:8571 $W/results/ref_anvil.json anvil-local
python3 -I $W/harness/partb.py nets  $W/results/codes.json /home/user/v4-core/research/network-risk/state/networks.json $W/raw/nets16
python3 -I $W/harness/partb.py compare $W/results/ref_anvil.json $W/raw/nets16 --json $W/results/partB_compare.json
python3 -I $W/harness/partb.py compare $W/results/ref_anvil.json $W/raw/nets16 --perturb --json $W/results/partB_compare_perturbed.json
python3 -I $W/harness/partb.py show  $W/results/ref_anvil.json
# broken PoolManager (second anvil, same scratch address)
cd $W/tree2 && forge build && anvil --port 8572 --silent &
python3 -I $W/harness/partb.py deploy http://127.0.0.1:8572 $W/tree2/out $W/tree/out_driver PoolManagerMB $W/results/codes_broken.json
python3 -I $W/harness/partb.py run $W/results/codes.json http://127.0.0.1:8571 $W/results/broken_anvil.json BROKEN --broken $W/results/codes_broken.json
# native-asset token extension (runtime code of the two driver variants is saved in results/)
python3 -I $W/harness/make_dual_driver.py $W/harness/Driver.sol $W/tree/test/DriverCelo.sol DriverCelo 0x471EcE3750Da237f93B8E339c536989b8978a438
python3 -I $W/harness/partb_dual.py $W/results/codes.json $W/results/DriverCelo.runtime.json https://forno.celo.org $W/raw/dual/42220_celo.json Celo-CELO
python3 -I $W/harness/partb_dual.py $W/results/codes.json $W/results/DriverPol.runtime.json https://polygon-bor-rpc.publicnode.com $W/raw/dual/137_polygon.json Polygon-POL
```

Network calls can be repeated from the saved `results/codes.json` without rebuilding. Scratch deployer key
(local anvil only): `0x4c…4c47` (31 bytes `4c`, then `47`), address `0xd7e9511fe7bd2D1939bfE04F71dab2B43dBecB9C`.
RPC methods sent to networks: `web3_clientVersion`, `eth_chainId`, `eth_blockNumber`, `eth_call` with state
override, and `eth_getCode` plus plain `eth_call` (`symbol`, `name`, `decimals`) for the two native-asset token
contracts. No endpoint refused a method.
