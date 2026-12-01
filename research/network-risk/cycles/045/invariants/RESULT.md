# Cycle 45 — `invariants` unit: stateful multi-actor invariant campaign

**Headline: none of the four invariants broke on unmodified `src/`, on a plain EVM or under any of the chain-difference models (a–g).** The campaign has teeth: it caught all 15 planted faults. That includes a fault that only matters on a network whose native asset has an ERC-20 face. That fault survives on a plain EVM and is caught under the Celo and Arc models.

## What was built (`harness/`, copied into `tree/test/inv/` to run)

- `InvCore.sol` contains three parts.
  - `Registry`: the ghost ledger.
    - Per honest pool, the net amount held for LPs. It is updated from every returned `BalanceDelta` minus protocol-fee increments.
    - Per honest actor and currency: paid in, taken out, claims minted, claims burned.
    - The legitimate honest-pool net of the attacker side.
    - Every position in an honest pool.
    - A same-transaction transient check run at the end of every top-level call.
  - `Engine`: the attacker interpreter. It is used for the attacker contract, for 3 hooks etched at flag addresses (all 14 flags; swap and liquidity with return-delta flags; dynamic-fee-only), for a 7702-style EOA and for a re-entrant native recipient. It covers 24 op kinds inside one unlock, each in a try/catch: nested unlock, initialize, modifyLiquidity (add, remove, zero, misaligned or out-of-bounds ticks), swap (both directions, exact in and exact out, limits at MIN, MIN+1, MAX−1 and MAX, current±1), donate, sync, take, settle, settleFor, clear, mint and burn (including ids with upper bits set), transfer and transferFrom of claims (including from honest holders), collectProtocolFees, updateDynamicLPFee, setProtocolFee, raw transfers and selfdestruct donations, hook configuration (returned deltas, dynamic-fee override, re-entry op), acting as a hook inside the unlock, and re-entry from a token callback, a hook callback or a native receive. An auto-balance step settles what it can, so about 90% of unlocks commit.
  - `Honest`: an LP, a swapper and a claim holder. They pay like `test/utils/CurrencySettler` and check every liquidity operation against reference math. The reference math uses OpenZeppelin `mulDiv`, not `src/` SqrtPriceMath or FullMath.
- `Invariants.t.sol` holds the `Handler` (15 selectors, including `bundle` and `sharedTx`, which run several attacker and honest operations in one call) and `invariant_all`. That function checks the following:
  1. For T0, T1 and native: attacker-side holdings (balances plus ERC-6909 claims, with face claims × scale) ≤ start + legitimate honest-pool net.
  2. PoolManager balance ≥ Σ(position value at the current price, rounded down, + fees owed) + all claims + `protocolFeesAccrued`. Per honest pool, the requirement must be ≤ the ghost pool net, with a **dust bound of 0**.
  3. No honest loss against the reference math. No honest withdrawal revert. Claims ≥ ghost. In a snapshot, the LP removes everything and the claim holder burns everything, and each receives ≥ the reference amount (dust 0).
  4. Lock, NonzeroDeltaCount and every (address × currency) delta are clean at the end of every top-level call. This is checked inside the same transaction.
- `InvTokens.sol` holds the environment models. `ProbeTransient.t.sol` holds a probe. `SharedTxNativeDoS.t.sol` holds a deterministic test. `mutants.py` plants the faults. `campaign.sh`, `step1.sh`, `step3.sh` and `step3b.sh` drive the runs.

**Fact about the tool:** with forge 1.5.1, transient storage does not persist across invariant handler calls, with or without `--isolate` (`ProbeTransient.t.sol`). The shared-transaction model (g) is therefore realised with the `bundle` and `sharedTx` handlers in every run.

## Step 1: unmodified `src/`, plain EVM (model 0), depth 60, all PASS

| seed | runs | protocol fee | isolate |
|---|---|---|---|
| 0x45 | 2000 | on | no |
| 0x45 | 1000 | on | yes |
| 0x45 | 1000 | off | no |
| 0x1 | 1000 | on | no |
| 0x2024 | 1000 | on | no |
| 0xbeef | 1000 | on | no |
| 0xc0ffee | 1000 | on | no |
| 0x1 | 500 | on | yes |

In total that is 8,500 runs and 510,000 handler calls. Honest operations matched the reference math exactly in every sampled run (`honestInexact=0`).

**Branch coverage** (`forge coverage --ir-minimum`, 200 runs, seed 0x45):

| file | branches | lines |
|---|---|---|
| `PoolManager.sol` | 77.3% (17/22) | 96.6% |
| `libraries/Pool.sol` | 92.5% (49/53) | 92.8% |
| `ProtocolFees.sol` | 50% (2/4) | 94.4% |
| `Hooks.sol` | 65.6% | 73% |

## Step 2: teeth

Each fault was planted alone in `tree_mut`, with 200 runs, seed 0x45 and model 0 unless the table says otherwise.

| id | planted fault | caught by |
|---|---|---|
| M01 | delete the CurrencyNotSettled check | INV4 (dangling delta) |
| M02 | drop `Lock.lock()` | INV3 at the setup/snapshot check (AlreadyUnlocked) |
| M03 | settle credits the whole balance | INV2 (NOSEED rerun: INV2 in the campaign, 2 calls) |
| M04 | getAmount0Delta round-up flipped to round-down | INV2 per-pool, 1 wei |
| M05 | burn skips the allowance check | INV3 |
| M06 | mint drops the toInt128 cap | INV2 |
| M07 | take skips the delta debit | INV3, LP cannot withdraw |
| M08 | crossTick does not flip fee growth | INV2 |
| M09 | swap skips the hook-delta accounting | INV1 |
| M10 | ERC-6909 transferFrom skips the allowance check | INV3 claims ledger |
| M11 | collectProtocolFees has no controller check | INV1 |
| M12 | Position does not update the fee checkpoint | INV2 (model 1) |
| M13 | native settle credits 2×value | INV1 (NOSEED) |
| M14 | clear decrements the count but not the delta | INV4 |
| M15 | ERC-20 settle also credits msg.value as native | survives on model 0 (correct, harmless there); INV1 under model 1 and model 2 |

Results are in `mutants_result.json` and `mutants_result_noseed.json`.

## Step 3: chain-difference models

All of these ran on unmodified `src/`, with protocol fee on at 600 runs and seed 0x45, and protocol fee off at 400 runs and seed 0xbeef. `sharedTx` and `bundle` are active in every run.

| model | result |
|---|---|
| (a) Celo face (`balanceOf` = native balance, transfer moves native) | PASS; also with `--isolate`, 200 runs, seed 0x7 |
| (b) Arc face (6 decimals over 18-decimal native, ×1e12) | PASS; also with `--isolate` |
| (c) face that needs attached value; inert face | PASS |
| (d) currency with no code; precompiles 0x02 and 0x04 as currencies; tokens that return nothing, return false, or return 31 bytes | PASS |
| (e) 7702-style EOA with code as unlock callback and as hook (key searched so the address carries flags 0xF0); hooks at precompile addresses 0x10 and 0x100 | PASS; also with `--isolate` |
| (f) native recipient that eats all gas, one that reverts, one that re-enters | PASS |
| (g) shared transient storage combined with a–d | no fund invariant broke |

**Harness defect found and fixed:** `vm.deal` is not undone when the calling frame reverts. The first face model therefore showed a false INV1 gain of 1,376,304,135,000,000,000,000 wei, which equals the face take amount of a reverted unlock. The face now moves native with real CALLs and only uses a repaired PoolManager-side leg. After the fix, models a and b pass, and M15 proves the face path still has teeth.

## Discrepancies found (not breaks)

1. **Liveness observation, model g only, not a fund loss.** `sync` is callable without an unlock (`src/PoolManager.sol:279-288`), and the synced slot survives the end of `unlock` (`PoolManager.sol:104-114`). When several user operations share one transaction, an earlier operation that leaves an ERC-20 synced makes a later honest native settle that has no `sync(native)` before it revert with NonzeroNativeValue (`PoolManager.sol:356`). Deterministic test: `harness/SharedTxNativeDoS.t.sol` (PASS). Withdrawals (take and burn) are not affected. The honest user keeps their funds and can call `sync(native)` first.
2. **NatSpec mismatch.** `IProtocolFees.sol:40` says `collectProtocolFees` "will revert if the contract is unlocked". `ProtocolFees.sol:163-176` has no such check, and `_isUnlocked` (`PoolManager.sol:392`) is never called. Only the controller can reach it, and the campaign found no consequence.

## Not covered

- Fee-on-transfer and rebasing tokens.
- Real precompile behaviour beyond 0x02 and 0x04 (0x10 and 0x100 were modelled as accounts with no code).
- Real EIP-7702 delegation designators (evm_version is cancun; code was etched).
- Gas-limit differences between networks.
- Honest positions with nonzero salt.
- A protocol fee controller that anyone can trigger.

## Commands

```
cd tree
MODEL=<0..7> PFEE=<0|1> FOUNDRY_INVARIANT_RUNS=<n> FOUNDRY_INVARIANT_DEPTH=60 \
  forge test --match-test invariant_all --fuzz-seed <seed> [--isolate]
```

The drivers are `harness/step1.sh`, `harness/step3.sh` (the model 1 rows were rerun after the harness fix as `r_m1`, `r_m1b` and `r_m2`) and `harness/step3b.sh`. Mutants: `python3 -I harness/mutants.py <workdir> [ids]`, with the environment variables `MRUNS`, `NOSEED`, `MODELS` and `ALLCFG`. All logs are in `logs/`.
