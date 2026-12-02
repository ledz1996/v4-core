# cycle 051 / arc-callfrom-transient-rollback: RESULT

**No break of an invariant.** In 1214 stored cases (9 series) and their twins, an S1 child (`unlock{burn(T,a); take(T,A,a); sync(T); fin}`) or a B3 child that succeeded and was then undone on Arc left nothing behind. The child was undone either by completion OOG (656 window cases plus 18 cases at the window edges) or by a parent out-of-gas revert after the checkpoint had been committed at once (486 cases). In every one of those cases CURRENCY_SLOT, RESERVES_OF_SLOT, lock, count, all deltas, claims and balances (352,060 digest fields) equal the twin without the route. The S3 settle credit is 0 in every case, and attacker value never ended above its start.

**The run is incomplete.** Arc's RPC returned HTTP 429 at request 46 of series B3_e0_300000_65536, 989 requests into the cycle. I stopped all RPC work there, as the brief requires. Not run on Arc:
- the remaining eight B3 ok=0 series;
- S1 entry 2 at G 200000;
- S2;
- the planted-manager negative control. I ran it locally on anvil instead (see Negative controls).

## Source reading (pinned versions, quoted)
- **arc-node** `circlefin/arc-node@6e764023ee6515fe70573e123ed2db912a7207b4`
  - `Cargo.lock:12674-12677,12705-12708,12722-12725` pin revm 38.0.0, revm-context 16.0.1 and revm-context-interface 17.0.1, all from the crates.io registry.
  - The `[patch.crates-io]` section (`Cargo.toml:373-377`) patches only ark-relations.
  - I checked the crate tarball sha256 against the Cargo.lock checksums: c5f68d92…237d and 1f3758e6…ece4.
- **`crates/evm/src/evm.rs:1039-1040`** calls `checkpoint()` and then `checkpoint_commit()` straight away, before the child is dispatched. The checkpoint is a `{log_i, journal_i, selfdestructed_i}` position, and the depth is back where it was.
- **`evm.rs:1149-1176`** computes gas_used = init + child + completion. When `record_regular_cost` fails, it calls `spend_all`, and if `child_succeeded` it calls `revert_subcall_checkpoint(checkpoint)`.
- **`evm.rs:1228-1237`** does a dummy `checkpoint()` (depth +1), then `checkpoint_revert(saved)` (depth −1), so the net depth change is 0. The `debug_assert` checks this.
- **revm-context 16.0.1**
  - `src/journal/inner.rs:577-585`: `checkpoint` records `journal.len()` and does depth += 1.
  - `inner.rs:589-591`: `checkpoint_commit` only decrements depth.
  - `inner.rs:595-614`: `checkpoint_revert` decrements depth, truncates logs, then `journal.drain(journal_i..).rev()` and calls `entry.revert(state, Some(transient_storage), …)` on each entry.
  - `inner.rs:1046-1073`: `tstore` pushes `transient_storage_changed(address, key, had_value)` whenever the value changes. Setting a slot to zero removes it and journals the old value.
  - Every TSTORE goes through this path: `journal.rs:142-144` → `context.rs:556-558`.
- **revm-context-interface 17.0.1**, `src/journaled_state/entry.rs:413-428`: reverting `TransientStorageChange` restores `had_value`, or removes the slot if `had_value` is 0.
- **Depth:** journal depth is read nowhere in tstore or revert (it is only incremented and decremented in inner.rs). The dummy checkpoint therefore has no effect on transient state.
- **What the source predicts:** every TSTORE the child made after `journal_i` (`Lock.unlock/lock`, `NonzeroDeltaCount`, `CurrencyDelta`, and CURRENCY_SLOT/RESERVES_OF_SLOT from `CurrencyReserves.sol:27-31`) is undone on completion-OOG rollback. On a parent revert, the parent's own earlier checkpoint undoes everything.
- Excerpts are in `src/excerpts/arc-node-6e764023_revm-context-16.0.1.txt`. The clones and crates were deleted.

## Harness
**Kept from cycle 050** (each file read in full and rechecked):
- `Driver.sol`
- `clib.py` (assembler, parser, `twin_limited`)
- `rpc.py` (1.05 s between requests, stop on 429)
- `addrs.py`
- `judge.py` (rules L, T, V, W, S)

I rechecked the digest slots against src:
- Lock.sol:8
- NonzeroDeltaCount.sol:9
- CurrencyReserves.sol:11,13
- CurrencyDelta.sol:12-14

**Added:**
- Driver op `0x11 settletake(cur)`: `c = settle(); take(cur, A, c)`, which records c.
- `shapes.py`:
  - S1, with a = 1000 and R = 4000 token units.
  - B3.
  - S2.
  - S3 after every route: `unlock{mark5; settletake(T); mark6}; mark3`, then the cycle 050 TAIL.
- `runner.py`, `series.py`, `probe.py`.
- New scratch addresses (label `c051-…`).
- Judge rules:
  - **C:** the S3 unlock is ok and its credit is 0, on both the case and the twin.
  - **W':** the route equals the window signature and has no child records.
  - **P:** the route has ok=0, len 0 and cost > G.
  - **N (non-vacuity):** the route succeeded, and mark 2 shows synced = T and reserves = R − a, on both the case and the twin.

**How regions are found** (Arc refuses `debug_traceCall`, per cycle 050, so it was not used again), as burnTo rises:
- **H:** the child halted. Entries 0/1 give ok=1, success=0 at cost c_H. Entry 2 (Memo) gives ok=0 with Error(string), len 68.
- **W:** completion OOG. A distinct constant cost, 573 gas below c_H (entries 0/1) or 978 below (Memo), with an empty return.
- **P:** ok=0, len 0, the whole cap spent. The parent ran out of gas after a paid completion.
- **S:** ok=1, success=1.
- **Edge location:** W edges and the top P edge were located by 1-gas sweeps. Cases were selected at 25-gas steps across W plus ±1 at each edge, 54 evenly spaced P cases, and 6 S cases.
- **Arithmetic check:** for every series, width + implied retained = completion gas = 100 + 3·ceil((n+64)/32). Those values are 4714, 6250 and 7786, and the implied retained is about G/64 (for example, 6250 − 1681 = 4569 at G 300000).

## Results (Arc chainId 5042, `https://rpc.mainnet.arc.io`, block 0x20ac670, read-only eth_call with state overrides)
| series | W burnTo | width | W sig (ok,succ,cost,len) | P burnTo | stored (W/edge/P/S) | violations |
|---|---|---|---|---|---|---|
| S1 e0 200000/49152 | 67318-68998 | 1681 | 1,0,200847,0 | 68999-137304 | 71/2/54/6 | 0 |
| S1 e0 300000/65536 | 107341-109021 | 1681 | 1,0,299284,0 | 109022-217466 | 71/2/54/6 | 0 |
| S1 e0 400000/81920 | 156550-158271 | 1722 | 1,0,397722,0 | 158272-316039 | 72/2/54/6 | 0 |
| S1 e1 200000/49152 | 67290-69011 | 1722 | 1,0,201146,0 | 69012-137604 | 73/2/54/6 | 0 |
| S1 e1 300000/65536 | 107313-109034 | 1722 | 1,0,299583,0 | 109035-217766 | 73/2/54/6 | 0 |
| S1 e1 400000/81920 | 156563-158284 | 1722 | 1,0,398021,0 | 158285-316339 | 73/2/54/6 | 0 |
| S1 e2 300000/65536 | 107404-109207 | 1804 | 0,0,298182,0 | 109208-166525 | 76/2/54/6 | 0 |
| S1 e2 400000/81920 | 156653-158415 | 1763 | 0,0,396619,0 | 158416-238857 | 74/2/54/6 | 0 |
| B3 e0 200000/49152 | 67307-69028 | 1722 | 1,0,200847,0 | 69029-137293 | 73/2/54/6 | 0 |

**Judge totals** (`results/judge_series.txt`, exit 0):
- 1214 cases, 1160 L checks, 1214 C checks, 352,060 digest fields compared with the twin.
- Max S3 credit: 0. Max attacker value delta: (0, 0).

**Non-vacuity:**
- All 54 success cases (48 S1) pass N. For example, S1 e0 300000 burnTo 217467 shows mark 2 with cur = T (0x410bae65…), res = 3000, tok(PM) = 3000.
- S3 then credits 0 and resets currency to 0.
- In the window cases, mark 2 shows cur 0, res 0, tok(PM) 4000. A rollback that missed the TSTORE entries would have left cur = T and res = 3000 against a balance of 4000, so S3 would have credited 1000.

## Negative controls
1. **Planted poke manager, run locally on anvil because of the 429** (`harness/nc_local.py`, `results/nc_local.json`, `results/judge_nc_local.txt`, `results/nc_rules_summary.txt`).
   - Setup: tree2 = src + `poke(bytes32,bytes32)`. The same Driver, S1 child body, S3 and TAIL. The undone child is an ordinary reverted frame.
   - poke then writes CURRENCY_SLOT = T and RESERVES_OF_SLOT = 3000.
   - Result: S3 credited 1000, and the attacker's token value went from 1000000 to 1001000. Flagged by **L, T, C and V**.
   - The same manager without pokes passes, and so does the unmodified manager with the poke calls (they fail).
   - **This does not exercise an Arc window.** The Arc version (`harness/nc.py`) was not run because of the 429.
2. **Hand-altered stored digests** (`harness/nc_alter.py`, `results/nc_altered.json`, judge exit 1), taken from S1 e0 300000 burnTo 108175:
   - mark 2 reserves := R−a → L, T
   - mark 2 syncedCurrency := T → L, T
   - twin mark 3 reserves +1 → T
   - S3 credit := a → C
   - The unaltered copy passes.

## What I rebuilt and what I checked and kept
- The work directory was empty, so there was no earlier draft of this unit.
- Cycle 050's harness files were read in full and reused as listed above.
- Cycle 050's `window.py` was replaced by `series.py`, which handles entries 0, 1 and 2, the P and S regions, and S3.
- I fixed one bug of my own during the run. `is_P` accepted Memo's halted-child revert, which has len 68 and cost > G at G 200000, and this made S1 e2 200000 crash. It now requires len 0, and the judge's rule P does too. That series was not rerun because the 429 came first.

## Not covered (stopped by the rule-12 429)
- B3 in the ok=0 region for e0 300000 and 400000, all of e1 and all of e2.
- S1 e2 at 200000/49152. The coarse map in `results/pts_S1_e2_200000_49152_0x20ac670.json` shows H (0,0,200722,68) to bt 67000, W (0,0,199744,0) at 68000 and P from 70000, but no cases were stored.
- S2. `harness/s2.py` is written but was not run, so whether a window exists below a 6400 cap is unknown.
- The planted manager on Arc.
- As in cycle 050: real-transaction behaviour (refunds, block gas edge), and window classification by cost plateaus, not traces.

## Commands (work directory; no random seeds; block 0x20ac670)
```
mkdir -p tree/test/{h,utils} tree2/test/{h,utils}; for t in tree tree2; do cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} $t/; ln -s /home/user/v4-core/lib $t/lib; cp /home/user/v4-core/test/utils/{Constants,CurrencySettler,LiquidityAmounts}.sol $t/test/utils/; done
# tree2/src/PoolManager.sol: insert before `/// @inheritdoc IPoolManager\n    function unlock(`:
#   function poke(bytes32 slot, bytes32 v) external { assembly ("memory-safe") { tstore(slot, v) } }
python3 -I harness/addrs.py harness/Addrs.sol; cp harness/{Driver,Addrs}.sol tree/test/h/; cp harness/{Driver,Addrs,LocalFace}.sol tree2/test/h/
(cd tree && forge build); (cd tree2 && forge build test/h/LocalFace.sol src/PoolManager.sol test/h/Driver.sol)
bash harness/run_all.sh                     # per series: python3 -I harness/series.py tree/out raw results <S1|B3> <entry> <G> <n> 0x20ac670
python3 -I harness/judge.py results/series_{S1_e0,S1_e1}_*.json results/series_S1_e2_{300000,400000}_*.json results/series_B3_e0_200000_49152.json
python3 -I harness/nc_alter.py results/series_S1_e0_300000_65536.json results/nc_altered.json && python3 -I harness/judge.py results/nc_altered.json
anvil --port 18545 --gas-limit 100000000 --code-size-limit 100000 --hardfork cancun &
python3 -I harness/nc_local.py tree/out tree2/out raw results http://127.0.0.1:18545 && python3 -I harness/judge.py results/nc_local.json
python3 -I harness/show.py results/series_S1_e0_300000_65536.json success window
# not run (429): python3 -I harness/s2.py tree/out raw results 0 scan 1000 20000 100 0x20ac670 ; python3 -I harness/nc.py tree/out tree2/out raw results 0 300000 65536 107000 109600 0x20ac670
```
tree*/out and tree*/cache were deleted, so rebuild them before rerunning. 989 Arc requests are logged in raw/*.jsonl, and exactly one of them got a 429 (raw/series_B3_e0_300000_65536.jsonl, last line).
