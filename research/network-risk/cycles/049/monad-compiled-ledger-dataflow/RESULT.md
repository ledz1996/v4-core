# Cycle 49, unit monad-compiled-ledger-dataflow: the relayed user question takes priority

**Invariants 2 and 3 break on Arc (chainId 5042) through unmodified `src/PoolManager.sol` L279-288 / L349-365 / L291-297. On each round an ordinary account takes 999,999,999,999 wei (just under 1e-6 USDC) of native that backs honest native claims or liquidity. Invariant 1 does not break: each round costs about 1,336 times its gain in gas at the 20 gwei base fee.**

The relayed user request ("Arc: sub-unit native forced in is credited as a full face unit, severity? explain?") overrides the computed Monad brief where the two conflict. This run answers that question. The Monad compiler work was not redone in this run: see "Draft files" below.

## What actually happens (from the `src/` text)
- `sync(face)` (PoolManager.sol L285) snapshots `face.balanceOf(PM)`. On Arc, `0x3600...0000` (`decimals()` = 6, read at block 0x20a9a3e) returns `floor(native wei / 1e12)`. At that block the PM address had native 2728747209619607796931303 wei and face 2728747209619 = floor(native/1e12); remainder 607796931303.
- `_settle` (L358-360) credits `reservesNow - reservesBefore` in face units. A push of fewer than 1e12 wei counts as one face unit when it makes the floor cross a 1e12 boundary.
- `take(face, 1)` (L295, Currency.sol L60-73 CALL `transfer`) moves 1e12 wei of the PM's single native balance.
- Root cause: native (`address(0)`, accounted in wei) and the face (accounted in 1e12-wei units) are two currencies in PoolManager accounting but one balance on Arc. The extra wei that completes the face unit is not created from nothing. It is the sub-unit remainder of native that the PM owes to native-currency holders. The face cannot see that remainder, so the face side takes it over.
- How the push gets in: the PM has no `receive`/`fallback` (grep shows none), and `settle{value}` reverts `NonzeroNativeValue` while the face is synced (L357). Native therefore has to arrive without running PM code. A `SELFDESTRUCT` beneficiary transfer is the route that cycle 47 observed live on Arc. I did not re-observe it in this run.

## Rounds (exact arithmetic, `harness/arc_round_general.py`)
From any starting PM native N0 with r = N0 mod 1e12, the round runs inside one `unlock`:
1. `take(native, r+1)`
2. `sync(face)`
3. push 1 wei
4. `settle()` returns 1
5. `take(face, 1)`
6. `sync(native)`, then `settle{value: r+1}`

All deltas close. In each of 6 cases, including the live PM balance, credit = 1, PM native loss = 999,999,999,999 wei and attacker net before gas = 999,999,999,999 wei. The rounds repeat without limit.

Negative controls: with no push the credit is 0. With a push one wei short the credit is 0 (`results/arc_face_arith.json`). The arithmetic does not rely on any honest remainder: the attacker creates the remainder itself.

## Severity
- Solvency: real but dust-sized per round. Honest native entitlement goes unbacked by about 1e12 wei per round. Whoever withdraws native last cannot withdraw in full (invariant 3), and coverage fails (invariant 2).
- Economics: about 66,776 gas per round (cycle-47 forge figure, not rerun here) x 20 gwei base fee (block 34249278, fetched in this run) = 1.3355e15 wei per round, against a gain of 1e12 - 1. Cost/gain is about 1,336. Break-even is about 0.015 gwei per gas. A 30M-gas block fits 449 rounds, so at most about 4.49e14 wei (0.00045 USDC) of shortfall per full block. Each block of it costs the attacker about 0.6 USDC.
- Rating: low. It is a griefing bug, not theft: someone burning about 1,336 USDC of gas creates about 1 USDC of shortfall in the native-USDC claims pool. It would become profitable only if the Arc base fee fell below about 0.015 gwei, or if the face's rounding unit or the gas cost changed.

## Not covered
- The `eth_call` of `balanceOf` for further addresses: the Arc RPC returned HTTP 429 on the 5th request, so that method was dropped for this endpoint (HUNT rules 2 and 12). Recorded in `raw/arc_rpc.jsonl`.
- `SELFDESTRUCT` from a contract created in an earlier transaction, which plain EIP-6780 semantics would still allow to transfer balance. Not checked on Arc.
- The deployed Arc PoolManager (rule 1).
- The gas per round was not re-measured (no forge run).

## Draft files (Monad brief)
`harness/*.py` other than `arc_*`, `results/z3_*`, `results/block_replay*`, `results/cites*`, `results/ledger_sites.json`, `results/operand_listing.txt`, `src/monad@2690448babbf` and `tree/`: these come from an earlier stopped run of this unit. I did NOT check them in this run. They are untrusted and support no statement here. `tree/out` and `tree/cache` were deleted.

## Commands
```
W=/home/user/v4-core/research/network-risk/cycles/049/monad-compiled-ledger-dataflow
python3 -I $W/harness/arc_face_probe.py $W/raw/arc_rpc.jsonl   # read-only; stopped at 429
python3 -I $W/harness/arc_round_general.py                     # exact arithmetic, no seed
```
