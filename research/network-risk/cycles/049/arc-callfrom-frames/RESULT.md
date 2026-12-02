# arc-callfrom-frames (cycle 49)

**No invariant break was found on this lens.** Arc's CallFrom precompile cannot give a PoolManager frame a
`msg.sender` that is not the account that made the call. A CallFrom child that fails, or that succeeds and is
then rolled back by a completion out-of-gas, leaves the lifecycle digest exactly as it was. CallFrom inside the
manager's `balanceOf` STATICCALL fails, and so does CallFrom with value.

The one verified path on Arc is still cycle 48's sub-unit face credit. Its severity is explained at the end
(section "User question"), because that is what the triggering request asked.

## Provenance: what was rebuilt, what was checked and kept

The work directory already held a stopped run of this unit (harness, raw logs, results, no RESULT.md). This
session did the following:

- **Re-read and kept (source):** `src/arc-node/` excerpts at circlefin/arc-node `6e764023ee6515fe70573e123ed2db912a7207b4`.
  I read `crates/execution-config/src/call_from.rs` (allowlist addresses), `crates/precompiles/src/call_from.rs`
  (all of it), `crates/evm/src/evm.rs:652-773`, `:884-1237` and `:1660-1680`, `contracts/src/memo/Memo.sol`
  and `contracts/src/batch/Multicall3From.sol` myself. The claims below are from my reading.
- **Rebuilt:** `tree/` (unmodified `src/`; `diff -rq` against `/home/user/v4-core/src` shows only `src/test`
  missing). Ran `forge build` again under the default profile. Re-checked the storage layout with `forge inspect`:
  `balanceOf` is slot 4, `allowance` is slot 5 and `isOperator` is slot 3, which matches the harness. `tree2`
  differs from `src/` only by an added `poke(bytes32,bytes32)` that runs `tstore`. That is the broken manager
  used as the negative control.
- **Rerun live (this session):** `harness/step1.py` against `https://rpc.mainnet.arc.io`, at block `0x20a9a64`
  Before the 65th call the endpoint answered **HTTP 429**. Under HUNT rule 12 I
  stopped `eth_call` on Arc there and switched to no other provider. The rerun log is in `raw/rerun/step1.jsonl`.
  The completed rerun calls cover the whole identity run, the whole "victim batches X" run, the whole
  "no victim call" run, and 4 of 11 negative-control chunks.
- **Checked against the earlier run:** `harness/recheck_step1.py` decodes the rows that fit in the logged 6000-char
  answer prefixes: 108 rows in each of the three runs. Every one of them equals the earlier run's row for the same
  attempt id (block-number fields masked), and none is a counterexample. Its own judge re-judges all 706 earlier
  identity rows and finds 0 counterexamples. Of the 24 decoded negative-control rows, 7 are flagged (4 with the
  victim's state moved). A planted change in one earlier row and in one rerun row is flagged both times.
  Result: `results/recheck_step1.json`.
- **Not rerun (because of the 429), checked offline and kept:** step 2 (all groups), step 3 and the gas model. These
  rest on the earlier run's `eth_call`s at blocks `0x2094905` to `0x2094c25`. None of those calls had a transport
  error, which I checked in every `raw/*.jsonl`. `harness/recheck_step2.py` re-reads every stored case. Across
  the 7 groups and 7,418 non-control cases: 0 have a recorded violation and 0 end with attacker value above its
  start. The NC group (broken manager) has 1 case with violations L, T and V, as designed
  (`results/recheck_step2.json`). The per-case digests were not stored, so I could not re-judge rules L and T
  myself. For those two rules I am relying on the earlier run's judge, which I read (`harness/step2.py:204-` `check_case`).

## Step 1: identity

**Allowlist** (`evm.rs:1665-1680`, `execution-config/src/call_from.rs`): CallFrom `0x1800…0003` is registered
only when the Zero7 hardfork is active. Its allowed callers are exactly
`Memo 0x5294E9927c3306DcBaDb03fe70b92e01cCede505` and `Multicall3From 0x522fAf9A91c41c443c66765030741e4AaCe147D0`.
The allowlist check is on the immediate caller (`evm.rs:661-669`, "unauthorized caller"). The precompile is live
on mainnet: an EOA calling it directly gets `execution reverted: unauthorized caller`, and the designed use works
(positive controls below).

**Live code = artifact:** `eth_getCode` of both addresses is byte-identical to the localdev genesis alloc of
arc-node at the same commit (Memo 1,228 bytes, Multicall3From 3,180 bytes;
`results/allowlist_code_compare.json`, earlier run).

**Rule for the substituted caller (corrects the critic):** `evm.rs:946-955` accepts the child's caller when it
**equals the precompile's caller (the allowlisted contract itself, i.e. no substitution) or equals `tx.origin`**.
Any other sender reverts with "sender spoofing requires tx.origin as sender". The critic's reading ("accepted when
it equals tx.origin") is right but leaves out the first branch. The live measurement with a forwarder at the
Multicall3From address agrees. The accepted (sender, scheme, value) triples are {(Multicall3From, CALL, 0),
(tx.origin, CALL, 0)} plus VICTIM when VICTIM is the origin. Everything else is rejected: DELEGATECALL, CALLCODE
and STATICCALL ("only support CALL scheme"), value ("do not support value transfers"), and the other senders
(`results/step1.json` `ruleAccepted`).

**Every path to CallFrom in the allowlisted contracts, and the sender it passes:**

| contract | function | sender passed |
|---|---|---|
| Memo | `memo(target,data,memoId,memoData)` | `msg.sender` |
| Multicall3From | `aggregate`, `aggregate3`, `tryAggregate`, `blockAndAggregate` (via `tryAggregate`), `tryBlockAndAggregate` (via `_tryBlockAndAggregate`) | `msg.sender` (all go through `_callFrom(msg.sender, …)`) |

The other Multicall3From functions are views that never call CallFrom. Neither contract has a
`delegatecall`, `tx.origin`, or a sender taken from calldata. So a substituted frame is accepted only when
`msg.sender` of Memo or Multicall3From equals `tx.origin`: the signing EOA calling the allowlisted contract
directly, or through a chain of CallFrom frames that all carry that same EOA. In both cases the PoolManager sees
exactly the account that signed.

**Live identity run** (`eth_call`, earlier run at block `0x2094bc4`, partly reproduced this session):
the PoolManager runtime is placed at scratch `0x2d35…80f6` with its immutable patched, V's native claim is 1000,
X is `IdentityX`, the recorder is `Rec`, and V is `0x3dd5…b291`. There are 706 attempts. 432 go through all
9 entry variants × 6 reach modes (CALL, DELEGATECALL, CALLCODE, STATICCALL, nested through the same contract,
nested through the other contract) × 8 payloads (recorder, `transfer`, `approve`, `setOperator`,
`transferFrom(V,…)`, `burn(V)`+`take`, `unlock`, `mint`). 256 call the precompile directly (8 senders,
including V, tx.origin, X, Memo, Multicall3From and the manager, × 4 schemes × 8 payloads). 18 send value.

| run | rows | counterexamples |
|---|---|---|
| V calls X | 706 | 0 |
| V calls `Multicall3From.aggregate([(X, run)])` (X runs with msg.sender = tx.origin = V) | 706 | 0 |
| no victim call (attacker EOA is tx.origin) | 706 | 0 |

The outcomes are "sender spoofing requires tx.origin" (168), "unauthorized caller" (224), empty or burnt
(157, the STATICCALL/CALLCODE/DELEGATECALL legs), "cannot be in static context" (40), and 117 legs that
return ok only because `tryAggregate(false)` or `aggregate3(allowFailure)` swallowed a rejected child.

**Reverse question:** with no victim call, can an ordinary attacker make a frame whose `msg.sender` is an account
it does not control? No. The only substitutable sender is `tx.origin`, which is the attacker's own EOA, and
Memo and Multicall3From pass their own `msg.sender`, so a contract caller is refused.

**Can V's transaction to an honest contract reach a substituted frame?** No. A router, token or pool that V calls
and that then calls Memo or Multicall3From is `msg.sender` there, is not `tx.origin`, and is refused. A
substituted frame exists only when V's EOA itself calls Memo or Multicall3From, and then it is V's own intended
call. Any counterexample would need an allowlisted contract that passes `tx.origin`, and none exists.

**Negative control:** with `EvilMC` (passes `tx.origin` as sender) placed at the Multicall3From address, the same
identity run flags 119 of 432 rows: V's claims moved, allowance set, operator set, `burn(V)`+`take` to X, and
the recorder saw V (17 rows per payload, except a bare `unlock`, which has no callback at V). With the attacker
as origin, 0 rows show V's state moved and 17 show the recorder seeing the attacker EOA. The rerun this session
reproduced 7 flagged rows of 24 decoded before the 429.

**Positive controls (the same CallFrom outside static context, without value, must succeed):**
V → `Multicall3From.aggregate([rec.who, pm.transfer(X,0,7), balanceOf(V), balanceOf(X)])` returns
`rec.who = V`, `transfer` true, V 993 and X 7. V → `Memo.memo(pm.transfer)` succeeds. V → `Memo.memo{value:1}`
and V → `aggregate{value:1}` revert (non-payable). An EOA calling CallFrom directly reverts with
"unauthorized caller".

## Step 2: rollback

**Mechanism (my reading):**

1. `init_subcall` takes a journal checkpoint and commits it at once (`evm.rs:1036-1040`).
2. After the child returns, `complete_subcall` meters init + child + completion (`100 + 3·words(returndata)`).
3. If that metered total exceeds the precompile's gas limit and the child succeeded, the checkpoint is reverted
   (`revert_subcall_checkpoint`: a dummy `checkpoint()`, then `checkpoint_revert(saved)`) and an OOG halt is
   returned (`evm.rs:1164-1176`, `:1228-1237`). An explicit completion failure follows the same path
   (`:1203-1207`).
4. The revert unwinds the journal to the saved index. That covers storage, transient storage, balances and logs
   written by the child.
5. Continuations are keyed by the precompile's depth and looked up only for a frame that actually finished
   (`:737-756`).

**Live cases (earlier run, offline re-check above):**

- **A:** top-level routed ops. 104 cases.
- **B1:** a wrapper child with byte-count and gas sweeps. 497 cases.
- **B2:** direct `transfer`, `burn` and `mint` children with 1-gas sweeps. 3,336 cases. The first gas at which
  the route returns equals the first gas at which the child reports success (9,978, 10,925 and 10,328). So a
  small return gives no window where the child succeeds and is then rolled back.
- **B3:** `unlock` as the child, returning n = 49,152, 65,536 or 81,920 bytes of callback output, so completion
  costs 4,714 to 7,786 gas against 3,076 to 6,152 retained. 1,779 cases.
  - A completion-OOG window exists, for example burn-to 69,025 to 137,000 at G = 200,000. There the child's
    `unlock` succeeded and the route reports failure.
  - In every case of that window the digest after equals the digest before, and equals the twin without the
    route.
- **C:** CallFrom nested inside the callback, the full succeed/fail matrix. 150 cases.
- **C2:** nested, plus an outer completion sweep. 1,552 cases.

After every case the same `eth_call` ran a second `unlock` (burn + take), which succeeded, and a `take` outside
the lock, which reverted `ManagerLocked` with the digest unchanged.

**Totals:** 7,418 cases. 0 violations of L (failed route between equal digests), T (equal to the twin), V (no
attacker value above start; the manager covers others' funds plus claims) or S (second unlock works; locked take
reverts).

**Negative control:** with `tree2`'s manager (`poke` = tstore) at the scratch address, a delta written after a
failed frame is flagged by L (count 0→1, delta(A,native) 0→1e14), by T, and twice by V (attacker value up; the
manager is below others' funds plus claims). The same program on the unmodified manager has no violation.

## Step 3: static context and value

**Static context:** the attacker EOA with code is used as a currency, so `pm.sync(ATT)` STATICCALLs
`ATT.balanceOf`. Inside that call ATT calls Multicall3From and Memo directly (msg.sender == tx.origin).
- Every route fails: "subcall precompiles cannot be in static context", or a rejected call returned inside a
  swallowing aggregate.
- The digest is unchanged (`S3.digestUnchanged = true`).

**Control:** the same routes outside the static frame succeed and change the digest: claim(A) −7e12,
claim(B) +7e12, allowance 11, operator 1, recorder 5 calls (`CTL_not_static`, `CTL_not_static_unlocked`,
`controlPassed: true`).

**Value:** CallFrom with value is rejected ("subcall precompiles do not support value transfers", 16 of 16
forwarder legs with value 1). The real Memo and Multicall3From are non-payable. The child's `value` is hard-coded
to 0 (`call_from.rs:134`), so CallFrom cannot create a frame whose `msg.value` exceeds the wei that arrived
(`PoolManager.sol:353-354`).

## What this unit could not cover

- After the HTTP 429 this session could not re-execute step 2, step 3 or the remaining 7 negative-control chunks
  of step 1. Those rest on the earlier run's live calls plus my offline re-check of the stored per-case outcomes.
  Rules L and T were not re-judged because the per-case digests are not stored.
- All checks are `eth_call` simulations on the RPC node. Block building, txpool and inclusion rules are not
  covered.
- A future allowlisted contract that passes `tx.origin`, or a caller-chosen sender, would break invariant 1 for
  any victim who calls attacker code (the negative control shows it). Adding one needs a client release.
- Deployment through EIP-7702: an EOA delegated to wallet code acts with its own authority when it calls
  Multicall3From. That is not a substitution, and it was not tested as a separate case.

## User question: "Arc: sub-unit native forced in is credited as a full face unit — severity?"

This answer comes from cycle 48's two RESULT.md files (`cycles/048/arc-face-unit-ledger`,
`cycles/048/verify-arc-face-unit-ledger-1`) and my reading of `src/`. I did not rerun them this cycle.

**Mechanism**

1. On Arc the native coin (USDC, 18-decimal wei) also has an ERC-20 face at `0x3600…0000` with 6 decimals:
   `balanceOf(x) = floor(native(x)/1e12)`, and `transfer(v)` moves `v·1e12` wei.
2. The PoolManager treats `address(0)` and the face as two currencies, but both are backed by one native
   balance B.
3. `sync(face)` stores `floor(B/1e12)`. `_settle` then credits `floor(B'/1e12) - reserves` face units
   (`src/PoolManager.sol:279-288`, `:349-365`).
4. An ordinary account first takes 1 wei native (`take`, `:291-297`), which leaves `B mod 1e12 = 1e12-1`.
5. It then forces in d < 1e12 wei (as little as 1 wei) with SELFDESTRUCT to the manager. No manager code runs,
   and the manager refuses `msg.value` while the face is synced.
6. That push crosses a unit boundary, so `settle()` credits one whole face unit, worth 1e12 wei.
7. The attacker withdraws that unit. Net per round: +999,999,999,999 wei, which is less than 1e-6 USDC.

**Severity:** a real accounting defect, but a bounded, loss-making grief, not a theft.

- **Invariants 2 and 3 break.** The manager's native balance ends below what honest accounts are owed. After
  enough rounds, the last withdrawers cannot withdraw in full. This was reproduced against Arc's real face in
  `eth_call`, for example 100 rounds leave 99,999,999,999,900 wei of claims unbacked.
- **The gain is bounded.** It is at most `u-1` wei per settle (u = 1e12). Cycle 48 proved this for any sequence
  length with one-step z3 lemmas. With an equal-unit face the gain is 0.
- **Invariant 1 holds after gas.**
  - The leanest round costs 19,394 gas. At Arc's base-fee floor in force (20 gwei, set in ProtocolConfig) that is
    3.9e14 wei, about 388 times the gain.
  - No design profits at 10 gwei or more, because every credited unit needs its own `settle` call (≥100 gas).
  - It becomes profitable only below 0.0516 gwei. That needs the governance controller to lower `minBaseFee`,
    which is outside the threat model.
- **Grief price:** leaving the manager 1 USDC short costs about 387 USDC in fees, and the attacker gets back
  1 USDC.
- **One free item:** the dust already above unit boundaries in the live manager's balance (about 8.6e-7 USDC)
  can be taken once.

Rating: **low to medium.** It is a provable shortfall in custody accounting (unbacked claims, the last
withdrawers short), but the damage is tiny per round and it costs the attacker hundreds of times more than it
does to the victims. The only lever that would make it profitable is held by governance.

## Commands (from this work directory)

    # private tree (already present; rebuilt outputs this session)
    (cd tree && forge build) ; (cd tree && forge inspect src/PoolManager.sol:PoolManager storageLayout)
    # tree2 = src + PoolManager.poke (negative control); build with (cd tree2 && forge build) when needed
    python3 -I harness/addrs.py harness/Addrs.sol
    # live, read-only (Arc rate-limited this session at call 65: HTTP 429; stopped per rule 12)
    python3 -I harness/step1.py harness tree/out raw/rerun results
    python3 -I harness/step2.py harness tree/out raw results <A|B1|B2|B3|C|C2>
    python3 -I harness/step2.py harness tree/out raw results NC tree2/out
    python3 -I harness/step3.py harness tree/out raw results
    python3 -I harness/gasmodel.py harness tree/out raw results ; python3 -I harness/summarize.py results
    # offline re-checks written this session
    python3 -I harness/recheck_step1.py .
    python3 -I harness/recheck_step2.py .

Seeds: none (all case lists are enumerated). Scratch addresses are `sha256("arc-callfrom-frames/<label>")[:20]`
(`harness/addrs.py`). arc-node commit `6e764023ee6515fe70573e123ed2db912a7207b4`. RPC
`https://rpc.mainnet.arc.io`: `eth_chainId`, `eth_getBlockByNumber`, `eth_getCode`, `eth_call` with state
overrides. Nothing was sent to any network. `tree*/out` and `tree*/cache` were deleted.
