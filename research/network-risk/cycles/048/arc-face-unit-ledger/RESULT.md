# arc-face-unit-ledger (cycle 48)

Lens: two currency ids over one balance. An enumerated model of the settle ledger, then the price and the
entry points of the Arc unit mismatch.

**Invariant break, one sentence.** On Arc (chain 5042) the unmodified `src/PoolManager.sol` (`sync` 279-288,
`_settle` 349-365, `take` 291-297) credits a native push of d < 1e12 wei as one whole unit of the USDC face
`0x3600…0000` (worth 1e12 wei), so each settle can take up to 999,999,999,999 wei (0.000000999999999999 USDC)
out of the balance that backs other users' claims and liquidity (invariants 2 and 3, and invariant 1 before
gas); this is the sequence already known from cycle 47, and this unit shows that it is bounded at less than
one face unit per settle and per push, that the leanest round costs 19,394 gas on Arc, and that at the base
fee floor in force (20 gwei) every round costs at least 387 times what it takes.

No other break was found. With an equal-unit face (u = 1) the attacker's net is at most 0 for sequences of
any length. No over-credit of one unit or more per settle exists for any unit.

Everything below was built and run in this cycle. The work directory was empty at the start: nothing was
inherited from an earlier run of this unit. The two files the brief names
(`cycles/047/verify-precompile-sweep-1/harness/V1ArcFace.t.sol`, sha256 `1300c51b…`, and the `V1Actors.sol` it
imports, sha256 `7ed2c50a…`) were copied unchanged into the private tree and used as the face model; their
own tests were re-run here (12 pass, the one named `NEGCTL` fails as designed).

## 1. Model

`harness/ledger_model.py` has one transition function `step(state, op, u, fault)` used with Python integers
(sequence generation and replay) and with z3 integers (bounded checking and one-step lemmas).

State: manager native balance B (wei); attacker wallet A; synced currency sc (0 native, 1 face); synced
reserves sr; unlocked flag; deltas of two attacker accounts for two ids; ERC-6909 claims of both accounts for
both ids; honest entitlements Hn (wei) and Hf (face units), which stand for claims, liquidity, fees owed and
`protocolFeesAccrued` of both ids (the attacker cannot change them inside its own unlock; collection is
controller-only, `src/ProtocolFees.sol:44-57`). Face of unit u: `balanceOf = floor(B/u)`, `transfer(v)` moves
`v*u` wei.

Ops: OPEN (unlock), CLOSE (end of unlock, needs all deltas zero), SYNC_N, SYNC_F, SETTLE(value, recipient)
(covers `settle` and `settleFor`), TAKE_N(a), TAKE_F(v), FACE_IN(v) (face transfer into the manager), FEED(d)
(d wei forced in with no call), MINT, BURN, CLEAR, NOP. A nested unlock is OPEN while unlocked (refused); a
second unlock is OPEN after CLOSE; a new transaction equals SYNC_N at a locked state (only the currency slot is
read before reserves are rewritten). A reverted call is a no-op and a reverted unlock removes its ops, so the
solver only considers runs in which every op succeeds.

Properties (attacker net = wallet change + claims, a face claim counted as u wei; run ends locked):

| id | statement checked (negation given to z3) |
|----|------------------------------------------|
| P | net > 0 |
| Pbound | net > (u-1) * number of `sync(face)` |
| Ppush | net > (u-1) * number of FEED ops with d > 0 |
| Q | some face settle credits `paid` units with `paid*u - (wei pushed since its sync) >= u` |
| R | at some locked state, all claims (honest + attacker) exceed B by more than (u-1) * number of face settles |

### Bounded checking (z3 4.12.6, integers, two attacker accounts unless stated)

| depth | u | P | Pbound | Ppush | Q | R |
|-------|---|---|--------|-------|---|---|
| 4 | 1 | unsat | unsat | unsat | unsat | unsat |
| 6 | 1 | unsat | unsat | unsat | unsat | unsat |
| **8** | **1** | **unsat** (92 s) | unsat (111 s) | unsat (100 s) | unsat | unsat (96 s) |
| 9, one account | 1 | unsat (65 s) | unsat (64 s) | unsat (57 s) | unsat | unsat (70 s) |
| 4 | 1e12 | unsat | unsat | unsat | unsat | unsat |
| 6 | 1e12 | **sat** | unsat | unsat | unsat | unsat |
| 7 | 1e12 | **sat** | unsat (40 s) | unsat (447 s) | unsat | unsat (43 s) |
| 8 | 1e12 | **sat** | unsat (819 s) | stopped after 9 min, no result | unsat | unsat (650 s) |
| 9, one account | 1e12 | **sat** | unsat (608 s) | unknown (timeout 1500 s) | unsat | unsat (543 s) |

u = 1e12, P, depth 6 (the expected negative control; replayed through the concrete function, net +1 wei):
`B0 = 1; OPEN; SYNC_F; MINT(face, 2); FEED(1999999999999); SETTLE; CLOSE` (two face claims, worth 2e12 wei, for
1,999,999,999,999 wei). Depth 9: `OPEN; MINT(face,1); SYNC_F; FEED(4000000000001); SETTLE; SETTLE{value 1};
MINT(face,4); CLEAR(native,1); CLOSE`, net +999,999,999,998 wei. These are the known sequence in its mint form.
The four `sat` traces (depths 6, 7, 8, 9) were replayed op by op, with the full state compared after every op,
against the compiled PoolManager with the cycle-47 FaceModel (`results/forge_solver_traces.txt`, pass) and
against Arc's real face inside `eth_call`s at block 0x209221d (`results/live_ledger_live_traces.json`, 4/4 agree).

### One-step lemmas (any state, any op, so any depth)

- phi = attacker wallet + claims + open deltas (in wei) + [sc = face] * max(B - u*sr, 0).
  Every successful op changes phi by at most (u-1) * [op is `sync(face)`].
- psi = same with the pending term u * max(floor(B/u) - sr, 0).
  Every successful op changes psi by at most (u-1) * [op is FEED with d > 0].
- B + A is constant under every op.

All three are `unsat` (negation) for u in {1, 2, 3, 7, 10, 1e6, 1e12, 1e18} (24 checks, each under 0.3 s). At
the start of a transaction phi = psi = A0 and at any locked state with zero deltas phi, psi >= wallet + claims,
so for sequences of any length

    attacker net <= (u - 1) * min(#sync(face), #sub-unit pushes),   and = 0 when u = 1.

This answers three of the brief's questions: no positive net with u = 1; the over-credit per settle is below
u wei (Q, and the psi step for SETTLE is 0); one unlock cannot gain more than u-1 wei per push by combining
`take(native, a)` with the face (Ppush and psi), whatever a is.

### Negative controls for the solver results

Six faults can be planted in `step`: `ceil` (face balance rounded up), `no_reset` (synced currency kept after
a face settle), `stale_reserves`, `value_with_face` (msg.value accepted and credited while the face is synced),
`double_id` (a face settle also credited under the native id), `take_face_1wei` (take(face, v) moves v wei).
`results/z3_controls_7.json`, depth 7: 9 of 13 planned (unit, property, fault) checks turn `sat`
(for example u = 1, P, `no_reset`: `SYNC_F; FEED(2); OPEN; MINT(face,4); SETTLE; SETTLE; CLOSE`, net +2;
u = 1, P, `double_id`; u = 1, P, `value_with_face`; u = 1e12, Q, `stale_reserves`). The 4 that stay `unsat`
are faults the property cannot see by construction (`ceil` equals floor at u = 1; `ceil` keeps the over-credit
below u so Q holds; `take_face_1wei` only hurts the attacker; Q does not look at repeated settles) and are
caught by the differential below instead. Lemmas: phi/psi turn `sat` under `ceil` (u = 1e12), `no_reset`,
`double_id`, `value_with_face`, `stale_reserves` (`results/z3_induct.json`).

### The model against the compiled PoolManager (so the model is not a strawman)

`harness/gen_cases.py` writes op sequences with the model's full state after every op;
`harness/LedgerDriver.sol` replays them against this checkout's `PoolManager` (default profile: solc 0.8.26,
via_ir, 44444444 runs, cancun) through two attacker contracts and compares, after every op: success flag, B,
synced currency, synced reserves, lock, four deltas, four claim balances, the nonzero-delta count (read with
`exttload`) and the attacker wallets. The face is the cycle-47 `FaceModel` etched at `0x3600…0000`.

- `forge test --match-contract LedgerTest`: 16 sequences (units 1e12, 1, 1000, 7, 2, 1e6), 10,166 ops, 9,041
  per-op full-state comparisons outside reverted unlocks, 624 unlocks closed, 81 reverted at their end
  with open deltas, 808 face settles, 16/16 pass
  (`results/forge_ledger_faithful.txt`). Sequence 0 is the known sequence (one round on the existing remainder,
  25 self-generated rounds, the solver's mint shape): attacker +25,776,999,999,977 wei, honest holder cannot
  withdraw its whole claim. Sequence 1 is the same ops with u = 1: net 0, holder whole.
- Negative controls: the same test fed with sequences from each faulty model fails for all six faults
  (`results/forge_ledger_fault_*.txt`; `ceil` and `take_face_1wei` pass only on the u = 1 sequences where they
  change nothing). A mutant PoolManager in a second private tree (`tree2`, `CurrencyReserves.resetCurrency()`
  removed from `_settle`) fails 16/16 (`results/forge_ledger_pm_mutant_no_reset.txt`).
- `LedgerEdgeTest` (ids with dirty upper bytes, repeated settle, value with a synced face, 2^127 amounts):
  2/2 pass on `src/`, 1 fails on the mutant.
- Model against Arc's real face: `harness/live_ledger.py` places `LiveLauncher` at a scratch address by
  state override, deploys this checkout's PoolManager inside one `eth_call` and replays 8 sequences (47 to 65
  ops, 467 in total) with the same per-op comparison; FEED is CREATE + SELFDESTRUCT, FACE_IN and `take(face)`
  use the real `0x3600…0000`. 8/8 agree at block 0x2090495 (`results/live_ledger_live_seq.json`). Controls: sequences from the
  `ceil`, `take_face_1wei` and `double_id` models give `Mismatch` (8 of 9 runs; the ninth never reaches the
  faulty path).
- Model with u = 1 against Celo's real CELO token (`0x471E…a438`): 8/8 agree
  (`results/live_ledger_live_seq_celo_unit1.json`); the 1e12 sequences on Celo give `Mismatch` 3/3.
- Read side of the other equal-unit faces (`results/equal_unit_faces.json`): Polygon `0x…1010`, Optimism and
  Zora `0xDead…0000` return `balanceOf(x) = native(x)` for 4 overridden balances each and 18 decimals. Called
  as the PoolManager, Optimism and Zora revert (`LegacyERC20ETH: transfer is disabled`) and Polygon returns
  false for a transfer of 1 without value, so there `take(face)` never moves funds: those faces give the
  attacker a subset of the model's ops.

## 2. Price on Arc

Base fee rule (circlefin/arc-node @ `6e764023ee6515fe70573e123ed2db912a7207b4`, excerpts in `src/arc-node/`):

- `crates/evm/src/executor.rs:291-349` `compute_gas_values`: EMA of gas used, then
  `arc_calc_next_block_base_fee` (`crates/execution-config/src/gas_fee.rs:69-120`), then clamp to
  `ProtocolConfig.feeParams().minBaseFee / maxBaseFee`
  (`crates/execution-config/src/protocol_config.rs:82-92`; no clamp if maxBaseFee is 0 or below minBaseFee), then
  clamp to the chainspec's absolute bounds.
- Chainspec absolute bounds, mainnet: `absolute_min_base_fee = 1` wei, `absolute_max_base_fee` = 20,000 gwei
  (`crates/execution-config/src/chainspec.rs:336-342`). Only a client release changes them.
- Governance floor: `ProtocolConfig` at `0x3600…0001`, `updateFeeParams` is `onlyController whenNotPaused` and
  requires only `minBaseFee <= maxBaseFee` (`contracts/src/protocol-config/ProtocolConfig.sol:136-147`).
  Live at block 0x209097f: `feeParams() = (alpha 20, kRate 200, inverseElasticity 5000, minBaseFee
  20,000,000,000, maxBaseFee 20,000,000,000,000, blockGasLimit 30,000,000)`; controller
  `0x41fE044f1f71ff69F46F35f41EC93369a0E94733`, owner `0xa5fe…6ed4`, proxy admin `0xbd37…a4ef` (all three have
  no code), not paused (`results/protocol_config.json`).
- All fees (base fee included) are paid to the block's beneficiary, not burned
  (`crates/evm/src/handler.rs:85-118`). No fee exemption exists in the handler; the minimum priority fee is a
  node txpool setting (`crates/execution-txpool/src/pool.rs:90`).

So the floor in force is 20 gwei, set by a governance key; the protocol's hard floor is 1 wei.

History from the public RPC (`harness/fee_scan.py`, `raw/feehist_scan.jsonl`): the endpoint serves headers,
`eth_feeHistory` (capped at 1024 blocks per call) and historical state back to block 0. 8,486 windows of 1,024 blocks were fetched without a failed request: every
fourth window on an absolute grid from block 0 to block 34,149,375 (8,338 windows; the largest gap between two
sampled windows is 3,072 blocks, about 26 minutes) plus 148 windows from a first partial run; 8,546,598
distinct blocks, 25.0% of the chain.
Block 0 has base fee 1,000,000,000, block 1 has 980,000,000 (0 gas used), every block from 2 on in the
sample has at least 20,000,000,000; the highest seen is 1,024.26 gwei (window ending at block 21,201,919; 42 windows contain a base
fee above the floor). `feeParams()` read at the newest block of
every sampled window returned the same six values every time. **Lowest base fee seen: 0.98 gwei at block 1;
20 gwei everywhere else.** Average block time over the last 100,000 blocks: 0.508 s.

Leanest attacker round (`harness/Lean.sol`, measured by `harness/live_lean.py` inside one `eth_call` each on
Arc at block 0x2090413, this checkout's PoolManager deployed inside the call, real face):

| variant | what a round is | marginal gas per round on Arc | local EVM with FaceModel |
|---------|-----------------|-------------------------------|--------------------------|
| A | take(native,1); sync(face); CREATE+SELFDESTRUCT 1 wei; settle (cycle-47 shape) | 52,512 | 50,503 |
| B | same with a pre-existing 3-byte forwarder `5f35ff` called with 1 wei | 26,219 | 24,211 |
| C | `take(native, C, 1)` whose payment runs C's `receive()`: `sync(face)` then SELFDESTRUCT to the manager; then `settle()` | **19,394** | 17,386 |

All three end with `take(face, n)` and `settle{value: n}`; gain is exactly n * (1e12 - 1) wei, the manager loses
the same, and the honest holder's full withdrawal reverts (1, 100, 200 rounds each;
`results/live_lean.json`). C needs no capital and no new contract per round: under EIP-6780 a contract that
existed before the transaction keeps its code and SELFDESTRUCT just forwards its balance; Arc's SELFDESTRUCT
(`crates/evm/src/opcode.rs:64-170`) allows it for a non-zero, non-blocklisted target other than itself. Fixed
execution gas per transaction is about 31,000 plus 21,000 intrinsic; about 1,540 rounds fit in one 30M block.
Controls: forwarder code `00` (no forward) makes the attack revert and leaves the holder whole; 0 rounds gain
0; with unit 1 locally all three variants gain 0 (`results/forge_lean_local.txt`, 9/9 pass).

Exact arithmetic (`harness/price.py`, `results/price.json`), gain bound 999,999,999,999 wei per round:

| base fee | cost of one C round | net per round | cost / gain |
|----------|---------------------|---------------|-------------|
| 20 gwei (floor in force) | 387,880,000,000,000 wei | -386,880,000,000,001 wei | 387.9 |
| 0.98 gwei (block 1, lowest seen) | 19,006,120,000,000 wei | -18,006,120,000,001 wei | 19.0 |
| 1 wei (chainspec hard floor) | 19,394 wei | +999,999,980,605 wei | 0.00000002 |

Break-even base fee for C: 51,562,338 wei (0.0516 gwei), 388 times below the floor in force. Independent of
the attacker's design: a credited unit needs its own call to `settle`/`settleFor` (at least 100 gas for the
warm call), so no round can profit at a base fee of 10 gwei or more; the floor in force is twice that.

Answer to "attacker net above 0 after gas at the protocol's floor": **no** at the floor in force (20 gwei) and
at every base fee observed; **yes** only at a base fee below 0.0516 gwei, which requires the ProtocolConfig
controller to lower `minBaseFee` by a factor of 388 (the hard floor of 1 wei would allow it). That needs a
governance key, so it is not an ordinary-account path. Even then the take is at most 1e-6 USDC per 19,394 gas,
about 0.0015 USDC per full block.

Grief, stated plainly: yes, the rounds leave honest entitlements permanently uncovered (the shortfall stays
until someone donates), but only at a cost the attacker bears in full. To leave the manager 1 USDC short:
1,000,001 rounds, 19.39e9 gas (646 full blocks), 387.88 USDC of fees at 20 gwei, of which the attacker gets
1.000001 USDC back: net cost 386.88 USDC per USDC of shortfall. A given honest withdrawal fails only when it
asks for more than the manager's whole native balance (2,749,344.37 USDC at block 0x208fd36), that is, for
the last withdrawers. One free item exists: the live manager's balance ends in 863,201,075,096 wei
(block 0x208fd36), so a single round today takes 0.00000086 USDC for roughly 0.002 USDC of gas (one transaction of about
100,000 gas at 20 gwei).

## 3. Entry points on Arc

- Face runtime code (`harness/face_code.py`, `results/face_code.json`): proxy 1,798 bytes (sha256
  `d0640542…`), implementation `0xc6ad664ac6679f4ce74e10e91449c93ec1ae3ca6`, 23,659 bytes, byte-identical to
  `assets/artifacts/stablecoin-contracts/NativeFiatTokenV2_2.json` of arc-node after masking the two library
  link slots. 58 dispatch selectors = the artifact's 58 functions; none payable; no receive or fallback. Every
  state-changing function that moves balance takes an amount in face units (`transfer`, `transferFrom`,
  `transferWithAuthorization`, `receiveWithAuthorization`, `mint`, `burn`); `DECIMALS_SCALING_FACTOR() = 1e12`.
  `balanceOf(x) = floor(native(x)/1e12)` for 40 overridden balances (0, 1, 1e12 ± 1, …, 2^128-1, 27 random);
  the planted reference `ceil` agrees on 4 of 40 (`results/entry_points.json`).
- Native coin authority precompile `0x1800…0000`
  (`crates/precompiles/src/native_coin_authority.rs:44, 120, 212, 300`): `mint`, `burn`, `transfer` require
  `caller == 0x3600…0000`. Live, from an ordinary address: `Not enabled native coin minter`, `… burner`,
  `Not enabled for native coin transfers`.
- CallFrom `0x1800…0003` (batch / memo): the child call always carries value 0
  (`crates/precompiles/src/call_from.rs:134`). Value sent to the face itself: `Blocked address`.
- This checkout's PoolManager: payable functions are `settle` and `settleFor` only, no receive or fallback
  (compiled ABI), and a value sent while the face is synced reverts (`NonzeroNativeValue`, 356).
- Fees go to the block beneficiary at the end of each transaction (validator-chosen). Gas refunds go to the
  transaction sender. The only opcode Arc overrides is SELFDESTRUCT (`crates/evm/src/evm.rs:109-128`).

Result: the only way an ordinary account raises the manager's native balance by less than 1e12 wei without
running manager code is SELFDESTRUCT with the manager as beneficiary. It can be done without a new contract
per round (variants B, C) and from inside `take(native)`'s own payment (C), which cuts the round from 52,512
to 19,394 gas. Nothing steps `balanceOf(PoolManager)` by more than `floor((B+d)/u) - floor(B/u)`, and nothing
credits more than u-1 wei above what was pushed.

## What this unit could not cover

- Fee history is a 25% sample (every fourth 1,024-block window), not every block; a `minBaseFee` change that
  was made and undone inside one 3,072-block gap would not be seen.
- Ppush with u = 1e12 has a bounded result to depth 7 only (depth 8 was stopped, depth 9 with one account
  timed out at 1500 s); the psi lemma covers it for any depth.
- The model has two attacker accounts and no pool operations (swap, modifyLiquidity, donate): those move
  value between the caller's deltas and the pools at pool prices and are other units' lens.
- The live manager's surplus (balance minus all entitlements) was not measured, so how many rounds it takes
  before a real shortfall appears on Arc is not known.
- Polygon, Optimism and Zora faces were probed for `balanceOf` and `transfer` as the manager only; no
  sequence was replayed there.
- A validator pays the base fee to itself (fees go to the beneficiary); that needs an operator and was not
  pursued.

## Commands

All from the work directory `research/network-risk/cycles/048/arc-face-unit-ledger/`.

    # private trees (tree = src unchanged, tree2 = one mutated line in _settle)
    mkdir tree && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib
    mkdir -p tree/test/utils && cp /home/user/v4-core/test/utils/{Constants,CurrencySettler,LiquidityAmounts}.sol tree/test/utils/
    cp ../../047/verify-precompile-sweep-1/harness/{V1ArcFace.t.sol,V1Actors.sol} tree/test/
    cp harness/{LedgerDriver.sol,Ledger.t.sol,LedgerEdge.t.sol,Live.sol,Lean.sol,LeanLocal.t.sol} tree/test/

    # model
    python3 -I harness/run_model.py induct
    python3 -I harness/run_model.py bmc 6 ; python3 -I harness/run_model.py bmc 8 1 ; python3 -I harness/run_model.py bmc 8 1000000000000
    python3 -I harness/run_model.py bmc 7 1000000000000 ; python3 -I harness/run_model.py bmc1 9 ; python3 -I harness/run_model.py controls 7
    python3 -I harness/run_one.py 8 1000000000000 Q 60 ; python3 -I harness/run_one.py 8 1000000000000 R 1200
    python3 -I harness/gen_trace.py tree/test/bin/traces        # solver traces -> sequences
    (cd tree && LEDGER_TRACES=4 forge test --match-contract LedgerTest --match-test test_solver_traces -vv)
    cp tree/test/bin/traces/seq_*.bin results/live_traces/ && python3 -I harness/live_ledger.py results/live_traces

    # model against the compiled PoolManager (seed 48, 700 ops per random sequence)
    python3 -I harness/gen_cases.py tree/test/bin/ledger --seed 48 --ops 700
    (cd tree && forge test --match-contract LedgerTest -vv)
    for f in ceil no_reset stale_reserves value_with_face double_id take_face_1wei; do
      python3 -I harness/gen_cases.py tree/test/bin/fault_$f --seed 48 --ops 700 --fault $f
      (cd tree && LEDGER_DIR=test/bin/fault_$f forge test --match-contract LedgerTest); done      # must fail
    (cd tree2 && forge test --match-contract LedgerTest)                                          # must fail
    (cd tree && forge test --match-contract 'LedgerEdgeTest|LeanLocalTest|V1ArcFaceTest' -vv)

    # live, read-only (after forge build in tree)
    python3 -I harness/gen_cases.py results/live_seq --live --seed 4801 --ops 60 --nseq 8
    python3 -I harness/live_ledger.py results/live_seq
    python3 -I harness/gen_cases.py results/live_seq_celo_unit1 --live --unit 1 --seed 4803 --ops 60 --nseq 8
    python3 -I harness/live_ledger.py results/live_seq_celo_unit1 --net celo
    python3 -I harness/live_lean.py ; python3 -I harness/entry_points.py ; python3 -I harness/face_code.py
    python3 -I harness/equal_unit_faces.py
    for ph in 0 32 16 48 8 40 24 56 4 36 20 52 12 44 28 60; do python3 -I harness/fee_scan.py 64 $ph; done
    python3 -I harness/price.py ; python3 -I harness/make_result_json.py

The generated sequence files (`tree*/test/bin/`), `tree*/out` and `tree*/cache` were deleted at the end; the
sequences are reproduced by the commands above (summaries in `results/cases_summary_*.json`; the small live
sequences are kept in `results/live_*`). `tree2` differs from `tree` in one line of `src/PoolManager.sol`
(`CurrencyReserves.resetCurrency();` removed from `_settle`).

Seeds: 48 (forge sequences), 4801 (Arc live), 4803 (Celo live), 4802 (random balances in entry_points.py).
arc-node commit `6e764023ee6515fe70573e123ed2db912a7207b4`. RPC: `https://rpc.mainnet.arc.io`,
`https://forno.celo.org`, and the Polygon, Optimism and Zora endpoints of `state/networks.json`; methods used:
`eth_chainId`, `eth_blockNumber`, `eth_getBlockByNumber`, `eth_gasPrice`, `eth_maxPriorityFeePerGas`,
`web3_clientVersion`, `eth_feeHistory`, `eth_getCode`, `eth_getStorageAt`, `eth_getBalance`, `eth_call` (with
state overrides). No endpoint refused a method. Nothing was sent to any network.
