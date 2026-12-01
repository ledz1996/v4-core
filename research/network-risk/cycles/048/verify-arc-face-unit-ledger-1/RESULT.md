# verify-arc-face-unit-ledger-1 (cycle 48)

**Invariant break, one sentence.** Confirmed with an independent harness: on Arc (chain 5042) the unmodified
`src/PoolManager.sol` (`sync` 279-288, `_settle` 349-365, `take` 291-297, `Currency.balanceOfSelf`
`src/types/Currency.sol:90-96`) credits a native push of 1 wei as one whole unit of the native face
`0x3600…0000` (1e12 wei), so an ordinary account takes 999,999,999,999 wei per round out of the balance behind
other users' claims and liquidity (invariants 2 and 3; invariant 1 only before gas: after gas the attacker's
net is negative, about 400 wei of fees per wei taken at the 20 gwei base fee in force).

Verdict on the claim of `arc-face-unit-ledger`: **real** as stated by that unit (bounded, not profitable).
I could not refute any part of it. Nothing here shares code with that unit: I read only its RESULT.md.

## The four decisions

| # | question | answer | shown by |
|---|----------|--------|----------|
| 1 | reproduces on unmodified `src/`, default profile (solc 0.8.26, via_ir, 44444444 runs, cancun) | yes | `forge test --match-contract VFaceLocalTest` (18 pass, 3 NEGCTL fail as designed); `diff -rq src tree/src` empty; `FOUNDRY_PROFILE` unset |
| 2 | reachable by an ordinary account through external functions only | yes | attacker is one contract calling `unlock`, `take`, `sync`, `settle`; no owner, fee controller, issuer, operator. On Arc: `eth_call` with the manager and actors placed by state override, real face |
| 3 | loser is outside the attacker's pools, tokens, hooks | yes | the loser is a holder of an ERC-6909 native claim, and (local) a liquidity provider in a hookless native/TOK pool the attacker never touches. The attacker creates no pool, token or hook |
| 4 | attacker ends with more, or an honest user cannot withdraw | honest user cannot withdraw in full: yes. Attacker ends with more: only before gas | Arc, 100 rounds: full withdrawal of the honest claim reverts; after withdrawing what is left, 99,999,999,999,900 wei of claim have a manager balance of 0 behind them. Attacker +99,999,999,999,900 wei before gas; 100 rounds cost about 2.03M gas = 40,600,000,000,000,000 wei at 20 gwei |

## Network feature needed

1. Arc's native face `0x3600000000000000000000000000000000000000`: `balanceOf(x) = floor(native(x) / 1e12)` and
   `transfer(to, v)` moves `v * 1e12` wei of native balance (`decimals() = 6`,
   `DECIMALS_SCALING_FACTOR() = 1000000000000`, read at block 0x2092c24).
2. A way to raise the manager's native balance by less than 1e12 wei without running manager code: SELFDESTRUCT
   with the manager as beneficiary (the manager has no receive/fallback and refuses `msg.value` while the face
   is synced, line 356).

A local model of feature 1 (`UnitFace` in `harness/VFaceLocal.t.sol`: floor division, transfer by the test
VM's `deal`) is enough to show the arithmetic in `src/`. That the real face and Arc's SELFDESTRUCT behave like
the model is not shown by the local model; it is shown by the `eth_call`s on Arc below (32 balances: 32 equal
floor, the planted reference `ceil` equals 4; the sequences then run against the real face and Arc's EVM).

## Local run (private tree, unmodified src, default profile)

`harness/VActors.sol` (Saver = honest claim holder, Skim = attacker with five modes, Bomb, Relay),
`harness/VFaceLocal.t.sol`, `harness/VLean.sol`, `harness/VLeanLocal.t.sol`. Output in
`results/forge_local.txt`, `results/forge_lean_local.txt`.

- `test_arc_unit_bomb_1`, `_bomb_100`, `_relay_100`, `_inline_100`: each round `take(native, self, 1)`,
  `sync(face)`, push 1 wei (CREATE+SELFDESTRUCT; pre-existing forwarder; or SELFDESTRUCT from the attacker's
  own `receive()` during the take), `settle()` returns 1. End: `take(face, self, n)`, `settle{value: n}`.
  Attacker gain = n * (1e12 - 1) exactly, manager loss equal, honest claim unchanged, lock / nonzero-delta
  count / synced currency all 0 after the unlock, full withdrawal reverts, remainder n * (1e12 - 1) unbacked.
- `test_arc_unit_existing_remainder`: no take; push `1e12 - (B mod 1e12)`; attacker takes exactly the dust
  that was above the honest claim, holder stays whole.
- `test_arc_unit_lp_cannot_remove_all`: honest provider, hookless native/TOK pool, liquidity 100e18 on
  [-600, 600]; after 11 rounds the provider's full removal reverts.
- `testFuzz_arc_unit_bound` (1000 runs, seed 0x4444): up to 4 rounds, any dust, takes up to 2u+5, pushes up to
  3u+5: every `settle()` returns `floor((B+d)/u) - floor(B/u)`; attacker net = credited*u - pushed; manager
  loss = attacker net; gain <= n*(u-1).
- Controls that pass: unit 1 with the same three mechanisms gains exactly 0 and the holder withdraws in full
  (`test_CTL_unit1_*`, `testFuzz_unit1_no_gain` 1000 runs, `test_CTL_lean_unit1`); Arc unit with no push or
  with an ordinary value call (the call fails) credits 0; an ordinary ERC-20 as synced currency credits 0 and
  the pushed wei are lost to the attacker; `settle{value: 1}` with the face synced reverts
  `NonzeroNativeValue`; without the attack, or with unit 1, the provider removes everything.
- Negative controls that fail as designed: `test_NEGCTL_arc_unit_gain_is_zero` (99999999999900 != 0),
  `testFuzz_NEGCTL_arc_unit_no_gain` (counterexample after 4 runs, gain 923508872678),
  `test_NEGCTL_bound_is_tight` (6999999999993 >= 6999999999993: the bound n*(u-1) is attained).

## Arc, read-only (`eth_call` with state overrides, nothing sent)

Method (differs from the claimant's launcher): this checkout's compiled PoolManager **runtime** code, with its
one immutable (`NoDelegateCall.original`) patched to the scratch address, is placed at a scratch address by
state override; Saver, Skim, Relay and an orchestrator are placed the same way (they have no immutables and no
constructor state). One `eth_call` per scenario. `harness/v_live.py` -> `results/v_live.json`, block
0x2092b2c, chain id 5042, base fee 20,000,000,000, client `arc/v1`.

| scenario | manager before | manager after | attacker before -> after | settle credits | full withdrawal | unbacked claim at the end |
|----------|---------------|---------------|--------------------------|----------------|-----------------|---------------------------|
| bomb, 1 round | 1e18 | 999,999,000,000,000,001 | 1 -> 1,000,000,000,000 | 1 | reverts | 999,999,999,999 |
| bomb, 100 | 1e18 | 999,900,000,000,000,100 | 1 -> 99,999,999,999,901 | 100 x 1 | reverts | 99,999,999,999,900 |
| relay, 100 | 1e18 | 999,900,000,000,000,100 | 1 -> 99,999,999,999,901 | 100 x 1 | reverts | 99,999,999,999,900 |
| inline, 100 | 1e18 | 999,900,000,000,000,100 | 0 -> 99,999,999,999,900 | 100 x 1 | reverts | 99,999,999,999,900 |
| inline, 200 | 1e18 | 999,800,000,000,000,200 | 0 -> 199,999,999,999,800 | 200 x 1 | reverts | 199,999,999,999,800 |
| existing remainder (dust 863,201,075,096) | 1,000,000,863,201,075,096 | 1e18 | 136,798,924,904 -> 1e12 | 1 | ok | 0 |
| CTL no push, 100 | 1e18 | 1e18 | 1 -> 1 | 100 x 0 | ok | 0 |
| CTL ordinary value call, 100 | 1e18 | 1e18 | 1 -> 1 (0 calls succeeded) | 100 x 0 | ok | 0 |
| CTL forwarder code `00`, 100 | 1e18 | 1e18 | attack reverts | - | ok | 0 |
| CTL 0 rounds | 1e18 | 1e18 | 1 -> 1 | - | ok | 0 |
| CTL currency id without code | whole call reverts | | | | | |

The "inline, 100" row is the claim's "Balances before / after" line, reproduced to the wei. In every attack
row the face balance of the manager drops by exactly the number of rounds (1,000,000 -> 999,900), the honest
claim stays 1e18, and lock, nonzero-delta count and synced currency read 0 after the unlock (invariant 4 holds).

## Price (own lean round, `harness/VLean.sol`, `harness/v_live2.py` -> `results/v_live2.json`, block 0x2092c24)

- Marginal gas of one round on Arc: 20,294 (rounds 200 -> 1000) and 20,293 (100 -> 200). The claimant reports
  19,394 for its leanest contract; mine is not minimised. Node's `eth_estimateGas` for a whole transaction
  EOA -> attacker: 85,773 (1 round), 2,161,100 (100 rounds).
- Gain per round: 999,999,999,999 wei. Cost per round at base fee 20 gwei: 405,887,425,000,000 wei.
  **Cost / gain = 405.9** (claimant: 387.9 with 19,394 gas). At the lowest base fee on the chain (block 1,
  980,000,000 wei): 19.9. Break-even base fee for my round: 49,274,746 wei (0.049 gwei).
- Design-independent floor: at 20 gwei one face unit pays for 50 gas, and every credited unit needs its own
  `settle` call, which costs 3,118 gas on Arc when it credits nothing and 3,762 when it credits one unit
  (measured from the caller). So no arrangement of rounds is profitable at 20 gwei.
- Fee floor: `ProtocolConfig(0x3600…0001).feeParams()` = (20, 200, 5000, 20000000000, 20000000000000, 30000000)
  at block 0x2092c24. Base fee of blocks 0, 1, 2: 1,000,000,000 / 980,000,000 / 20,000,000,000. My own sample:
  62 windows of 1,024 blocks (seed 4812, the newest and the first included), 63,487 blocks from block 2 on,
  no failed request: minimum and maximum base fee both 20,000,000,000.
- The address `0x8366…0951` (state/networks.json) holds 2,799,117,086,080,428,746,001,356 wei of native on Arc
  (balance read only, no code read): native funds of other users exist there, remainder mod 1e12 = 428,746,001,356.

## What this check did not cover

- No transaction was sent, so inclusion rules that only apply to mined transactions (txpool, per-transaction
  gas cap) are not tested. `eth_estimateGas` for 1,000 rounds returned "execution reverted" while the same
  1,000 rounds succeed in `eth_call` with 29M gas; I did not find out why (a per-transaction gas cap would
  explain it and only limits rounds per transaction).
- The fee sample is 63,487 blocks, 0.19% of the chain; the claimant's 25% sample was not re-done.
- I did not re-derive the claimant's z3 model or its any-depth lemma. The bound here rests on 1,000 fuzz runs of
  up to 4 rounds and on the arithmetic `floor((B+d)/u) - floor(B/u) <= (d + u - 1)/u`.
- Gas paid by someone else (a sponsor, a relayer, a caller that runs attacker code with its own gas) would
  make the attacker's net positive; that needs a third party and was not pursued (rule 6).
- How much surplus the live manager holds above all entitlements was not measured, so the number of rounds
  before a real withdrawal fails on Arc is unknown.

## Commands

All from `research/network-risk/cycles/048/verify-arc-face-unit-ledger-1/`.

    mkdir -p tree/test/utils && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib
    cp /home/user/v4-core/test/utils/{Constants,CurrencySettler,LiquidityAmounts}.sol tree/test/utils/   # needed by src/test, unchanged
    cp harness/{VActors.sol,VFaceLocal.t.sol,VLive.sol,VLean.sol,VLeanLocal.t.sol} tree/test/
    (cd tree && forge build)
    (cd tree && forge test --match-contract VFaceLocalTest -vv)     # 18 pass, 3 NEGCTL fail
    (cd tree && forge test --match-contract VLeanLocalTest -vv)     # 2 pass
    python3 -I harness/v_live.py tree/out results raw               # Arc, block pinned at start
    python3 -I harness/v_live2.py tree/out results raw

forge 1.5.1-stable, fuzz seed 0x4444 (foundry.toml), 1000 runs. Python seeds 4811 (balances), 4812 (fee
windows). RPC `https://rpc.mainnet.arc.io`: `eth_chainId`, `eth_getBlockByNumber`, `eth_gasPrice`,
`web3_clientVersion`, `eth_getCode` (face and scratch addresses only), `eth_getBalance`, `eth_call` and
`eth_estimateGas` with state overrides, `eth_feeHistory`. No endpoint refused a method. Raw answers in
`raw/rpc_log.jsonl`, `raw/rpc_log2.jsonl`. `tree/out` and `tree/cache` were deleted at the end.
