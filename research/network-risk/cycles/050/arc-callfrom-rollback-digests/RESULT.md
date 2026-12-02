# cycle 050 / arc-callfrom-rollback-digests — RESULT

**No break of an invariant.** In all 655 cases inside Arc CallFrom completion-OOG windows (the child succeeded, the route failed) and 14 edge cases at ±1 gas, every one of the 29 digest fields was identical to its twin run without the route. This covers lock, count, synced currency, reserves, all eight deltas, and native, face, token and claim balances. Attacker value never ended above its start. The independent judge flagged both negative controls.

## Scope and source
- Arc: chainId 5042, RPC `https://rpc.mainnet.arc.io` (from state/networks.json). All runs at block `0x20ac670` (34260592). Read-only `eth_call` with state overrides only. This checkout's PoolManager runtime sits at a scratch address with its immutable patched. No hash or length of it was computed.
- arc-node `circlefin/arc-node` commit `6e764023ee6515fe70573e123ed2db912a7207b4`. Excerpts are in `src/excerpts/arc-node-6e764023-callfrom.txt` (the clone was deleted).
  - `crates/evm/src/evm.rs:1039-1040` takes a checkpoint and commits it straight away, before the child is dispatched.
  - `evm.rs:1149-1163` computes gas_used = init + child + completion, or max(gas_limit, metered) if the child halted.
  - `evm.rs:1165-1176`: if `record_regular_cost` fails, it calls `spend_all`, and if `child_succeeded` it calls `revert_subcall_checkpoint`. This is the completion-OOG rollback.
  - `evm.rs:1228-1237`: `revert_subcall_checkpoint` calls dummy `checkpoint()` and then `checkpoint_revert(saved)`.
  - `crates/precompiles/src/call_from.rs:67-70` sets completion gas to 100 + 3·ceil(len/32).
  - `crates/execution-config/src/call_from.rs:24,27` names the allowlisted Memo and Multicall3From.
- src/ under test: `src/PoolManager.sol:104-114` (unlock / NonzeroDeltaCount / lock) and `src/PoolManager.sol:291-336` (take, settle, clear, mint, burn).

## How windows were identified (rebuilt, not taken from cycle 049)
- `debug_traceCall` is refused on Arc ("method not supported", `raw/probe.jsonl`). Under rule 12 it was not used again.
- I added one field to the driver's VIA record: the route's gas cost seen from the caller (`gasBefore - gasleft()`).
- Inside the run where the route reports ok=1, success=0, the cost takes exactly two values:
  - **Lower plateau:** the child halted. CallFrom returns (false, "") normally (evm.rs:1155-1159), and Multicall3From decodes 96 bytes.
  - **Upper plateau, 570-573 gas cheaper:** CallFrom halted with spend_all and returned nothing. This is the completion-OOG window: the child succeeded and was rolled back.
- Arithmetic check: window width + retained 1/64 = completion gas for every series. For example, G 400000 / n 81920 gives completion 7786, width 1681 and implied retained 6105, which is about 390k/64.
- Above the window, Multicall3From itself runs out of gas (ok=0). That is ordinary EVM revert semantics and was not judged as a window case.

| series | G | n (bytes) | completion gas | window burnTo | width | plateau cost (lower plateau) | stored (window + outside edges) |
|---|---|---|---|---|---|---|---|
| B3 | 200000 | 49152 | 4714 | 67312-68992 | 1681 | 200847 (201420) | 112 + 2 |
| B3 | 300000 | 65536 | 6250 | 107308-109029 | 1722 | 299284 (299857) | 105 + 2 |
| B3 | 400000 | 81920 | 7786 | 156572-158252 | 1681 | 397722 (398295) | 88 + 2 |
| C2 burn/ok | 420000 | 81920 | 7786 | 156251-157644 | 1394 | 417409 (417982) | 113 + 2 |
| C2 burn/completionOOGsmall | 420000 | 81920 | 7786 | 156245-157638 | 1394 | 417410 (417980) | 89 + 2 |
| C2 mint/completionOOGsmall | **460000** | 81920 | 7786 | 155663-156441 | 779 | 456785 (457355) | 74 + 2 |
| C2 takeB/completionOOGsmall | **460000** | 81920 | 7786 | 155663-156441 | 779 | 456785 (457355) | 74 + 2 |

- **Selection per window:** 25-gas steps across the window, plus burnTo low−1, low, low+1, high−1, high and high+1. Each edge was located by a 1-gas sweep.
- **Deviation from step2.py:** with full digests, the C2 mint and takeB outer child never completes under G 420000 at any burnTo from 100000 to 230000 (`results/pts_C2_{mint,takeB}_completionOOGsmall_0x20ac670.json`, `raw/diag_c2b.jsonl`). The mint path costs about 18k more than burn. Those two series were therefore run at G 460000.
- C2 inner routes are completion-OOG as well (cost 99796 at cap 100000, success=0). They sit inside the outer child, so they are rolled back with it in window cases.

## Judge (`harness/judge.py`, independent)
The judge does not import step2.py, clib.py or window.py. It re-parses the stored raw words with its own parser and recomputes these rules:
- **L:** every failed route or unlock sits between two marks of the same frame with equal digests.
- **T:** the full mark sequence, with all 29 fields, equals the twin's.
- **V:**
  - At the end: lock = 0, count = 0 and all deltas = 0.
  - Attacker native (native + native claims + face claims ×1e12, for A and B) and token (token + token claims) at the end ≤ start.
  - face(A) = native(A)/1e12.
  - Manager native ≥ 1000 units of others' funds + native claims, and manager token ≥ token claims.
- **W:** the route under test reports ok=1, success=0, has no child records, and its cost equals the stored plateau.
- **S:**
  - The tail unlock (burn + take) works, on the case and on the twin.
  - take outside the lock reverts with ManagerLocked (0x54e3ca0d).
  - Marks 902 and 903 are equal.

Result (`results/judge_windows.txt`, exit 0):

| | count |
|---|---|
| cases | 669 (655 in window, 14 outside edges) |
| L checks | 669 |
| marks compared with twin | 4683 |
| digest fields compared | 135,807 |
| violations | 0 |
| max attacker value delta (native, token) | (0, 0) |

## Negative controls
1. **Planted poke-tstore manager** (`results/nc_poke.json`, `results/judge_nc_poke.txt`, exit 1).
   - This is my own tree2, not cycle 049's: PoolManager plus `poke(bytes32,bytes32)` that tstores any slot.
   - B3 G 300000 / n 65536 at burnTo 108200, inside the planted manager's window (step-100 scan 107400-109000, the same plateau 299284). The route reported ok=1, success=0.
   - After it, poke writes delta(A,native) = 1e14 and count = 1.
   - The judge flags L (count 0→1, delta 0→1e14), T (mark ids differ), V (deltas not clean at end) and S.
   - Two cases in the same file pass, as they should: the same manager without pokes, and the unmodified manager where the poke calls fail.
2. **Hand-altered stored digests** (`results/nc_altered.json`, built by `harness/nc_alter.py` from window_B3_300000_65536 case burnTo108225).
   - ALT1, case mark 2 count +1: flagged by L and T.
   - ALT2, twin mark 903 native(A) +1: flagged by T (and S on the twin, since 902≠903).
   - ALT3, case mark 903 claim(A,native) +1e15: flagged by T, V (value above start, coverage) and S.
   - The unaltered copy passes.

## What I rebuilt and what I checked and kept
- **Work directory:** it was empty at the start, so there was no earlier draft of this unit. Everything here was written in this run.
- **Kept after review:**
  - From cycle 049 `harness/step2.py`, read in full: the B3/C2 program shapes, SETUP/TAIL, INNER and twin_limited.
  - From its imported `lib.py`: the assembler and parser logic.
  - Its `Driver.sol`, read in full, copied to `harness/Driver.sol` with one change: the VIA record gains its cost.
  - I checked the driver's digest slots against src: Lock.sol:8, NonzeroDeltaCount.sol:9, CurrencyReserves.sol:11,13 and CurrencyDelta.sol:12-14.
- **Rebuilt or changed:**
  - Own scratch addresses.
  - Full digests instead of compact hashes.
  - RPC throttled to 1.05 s between requests, stopping on 429; step2's rpc.py slept only 0.3 s.
  - Window detection by route cost plateaus, since step2 had no way to tell a halted child from a succeeded one.
  - Independent judge.
  - Planted manager.
- **Not used:** cycle 049's RESULT.md, results and tree2.

## Requests
743 RPC requests in total, all logged in `raw/*.jsonl`. No 429 and no refusal apart from `debug_traceCall` (unsupported).

## Commands (from the work directory, block 0x20ac670; no random seeds)
```
mkdir -p tree/test/h tree/test/utils && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib
cp /home/user/v4-core/test/utils/{Constants,CurrencySettler,LiquidityAmounts}.sol tree/test/utils/
python3 -I harness/addrs.py harness/Addrs.sol && cp harness/Driver.sol harness/Addrs.sol tree/test/h/ && (cd tree && forge build)
# tree2: same, plus poke() inserted before unlock() in tree2/src/PoolManager.sol (see harness/nc.py docstring); (cd tree2 && forge build src/PoolManager.sol)
for s in B3:200000:49152 B3:300000:65536 B3:400000:81920 C2:burn:ok C2:burn:completionOOGsmall C2:mint:completionOOGsmall:460000 C2:takeB:completionOOGsmall:460000; do python3 -I harness/window.py tree/out raw results $s 0x20ac670; done
python3 -I harness/judge.py results/window_*.json
python3 -I harness/nc.py tree/out tree2/out raw results 0x20ac670 && python3 -I harness/judge.py results/nc_poke.json
python3 -I harness/nc_alter.py results/window_B3_300000_65536.json results/nc_altered.json && python3 -I harness/judge.py results/nc_altered.json
python3 -I harness/diag_c2.py tree/out raw 0x20ac670 ; python3 -I harness/diag_c2b.py tree/out raw 0x20ac670
```
tree/out, tree/cache, tree2/out and tree2/cache were deleted at the end, so rebuild them before rerunning.

## Residual (not covered)
- The ok=0 region above each window (Multicall3From itself out of gas after a paid completion). That is ordinary EVM frame revert, not the evm.rs:1165 path.
- Entries 1-5 (aggregate3, Memo and the others) were not covered.
- Completion-OOG via the `completion_failure` branch (evm.rs:1199-1216) is unreachable for CallFrom, whose complete_subcall always returns success=true.
- Behaviour inside a real transaction, as opposed to eth_call, was not checked: refunds and the gas-limit edge at the block level. Read-only access cannot reach it.
- The window classification rests on cost plateaus and arithmetic, not on traces, because Arc offers no debug_traceCall.
