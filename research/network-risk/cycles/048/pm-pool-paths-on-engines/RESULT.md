# cycle 048 / pm-pool-paths-on-engines

No invariant breaks on unmodified `src/`. There is no candidate and no open lead.

What was tested: the pool-state paths of this checkout's compiled PoolManager (Pool.sol:146-463, TickBitmap.sol:47-121, Position.sol:77-102, the packed tick update at Pool.sol:546-557, FullMath inside the swap loop, and the keccak-derived storage and transient slots). Each was run in one `eth_call` per network with a state override. All 1,491 digest words were identical on all 21 networks and equal to the exact-integer reference.

Work directory `W=/home/user/v4-core/research/network-risk/cycles/048/pm-pool-paths-on-engines`.

## Earlier run

The work directory did not exist when this run started, so there was no earlier draft. Everything here was written in this run.

From cycle 047 (`lifecycle-probe`) I read `harness/Driver.sol`, `harness/partb.py` and `results/codes.json` as untrusted drafts. I kept their design: a script in calldata, the digest held in memory and returned, the scratch deployer key, and the PoolManager at `0x9c4cb33a…4bebb` (deployer nonce 0, so the NoDelegateCall immutable matches). I did not reuse any of their code bytes. The PoolManager was rebuilt from this checkout:
- `diff -rq /home/user/v4-core/src tree/src`: identical.
- Default profile: solc 0.8.26, via_ir, 44,444,444 runs, cancun, as recorded in the artifact metadata.
- Runtime is 24,009 bytes. It equals the artifact except for 20 bytes at offset 13618, which hold the immutable.

## Method

**Driver.** `harness/PoolDriver.sol` interprets a program passed in calldata. It does all its work inside one `unlock` and keeps no storage of its own. Its helper contracts are `Helper` (the second position owner, which settles its own deltas) and `MiniToken`.

Everything is placed by state override:
- PoolManager runtime at `0x9c4c…bebb`, with slot 0 = owner and slot 2 (`protocolFeeController`, per `forge inspect` storageLayout) = the driver.
- Tokens at `0x7a…c048` and `0x7b…c048`.
- Driver at `0xd0…c048` and helper at `0xe0…c048`.
- Caller `0x…0c0048`.

**Script** (`harness/scenario.py`, `ops()`; 70 ops):
- **Pools.**
  - P0: native/tA, fee 3000, tick spacing 1.
  - P1: tA/tB, fee 500, tick spacing 60, protocol fee `(1000<<12)|250` set by the driver acting as controller.
  - P2: tA/tB, fee 10000, tick spacing 32767.
- **Six positions:**
  - P0 driver [-300,300], L = 2^100. It straddles words -2/-1/0/1, and L ≥ 2^96.
  - P0 helper [-100,3748], salt `0xabc…def`.
  - P0 driver [-887272,887272]: minimum and maximum usable ticks.
  - P1 driver [-887220,887220]: minimum and maximum usable ticks.
  - P1 helper [-120,12540]: straddles words -1/0.
  - P2 driver [-884709,884709], salt 7: minimum and maximum usable ticks.
- **Swaps on P0.**
  - oneForZero exact-in, tick 0 → 4388. It crosses 300 and 3748 and passes the empty words 2..13.
  - zeroForOne exact-out, 4388 → -149. It crosses 3748, 300 and -100 (three initialized ticks).
  - Six small exact-in zeroForOne and exact-out oneForZero swaps inside [-300,-100].
  - A swap to a price limit strictly inside tick -260.
  - A oneForZero swap to a limit exactly equal to sqrtPrice(300), so P0 ends with tick == 300.
- **Swaps on P1:** both directions, exact-in and exact-out. They cross -120 and 12540, ending with an exact-in swap to a price limit.
- **Swaps on P2:** both directions.
- **Rest of the script.**
  - ERC-6909 mint of 1e24 tA, later a burn of 4e23.
  - Donate on P0 and P1.
  - A poke (liquidity delta 0) of all six positions, which collects fees.
  - Removal of all liquidity.
  - `collectProtocolFees` for all 3 currencies.
  - A SETTLE after every driver operation. The call ends with 0 open deltas.

**Digest (1,491 words).**
- Every return value: tick, every callerDelta / feesAccrued / swap and donate BalanceDelta, ok flags, collected amounts.
- The driver's deltas before each settle.
- Ten snapshots, each containing:
  - 110 storage words read through `extsload`: owner, controller, `protocolFeesAccrued`×3, ERC-6909 balance slots×3. Per pool: slot0, feeGrowthGlobal0/1, liquidity, 3 words for each of 16 ticks, 16 bitmap words, 3 words for each of 6 positions.
  - 10 transient words read through `exttload`: lock, count, synced reserves, synced currency, and 6 deltas.
  - Native, tA and tB balances of PoolManager, driver and helper.
  - The driver's 3 ERC-6909 balances.

  The slots are computed in Python (`harness/keccak.py`, checked against `cast keccak`). A wrong keccak on an engine would therefore move the PoolManager's writes away from the slots being read.

**References.**
1. Exact-integer model, `harness/spec_pool.py` plus `scenario.Model`, with no EVM involved:
   - `mulDiv` = floor, `mulDivRoundingUp` = ceil, with the overflow reverts.
   - `getTickAtSqrtPrice` by bisection on its NatSpec definition.
   - TickMath bit product in integers.
   - Every SafeCast and checked operation made explicit.
2. The same call on local anvil 1.5.1.

The cycle-045 `spec_*.py` files were read. They are test harnesses, not importable functions, so they were not used directly.

**Result: anvil equals the model on 1491/1491 words** (`results/compare_model_vs_anvil.json`). Gas used on anvil was 4,920,796. The call gas was 30,000,000.

## Branches taken (`harness/trace.py`, opcode trace on local anvil, `results/trace_branches.json`)

- **512-bit FullMath path.** 86 occurrences of `MULMOD(a,b,2^256-1)` with a·b ≥ 2^256, immediately followed by `MULMOD(a,b,d)` with the same a and b. Example: a = 2^196 (L = 2^100 << 96), b = 0x3de6…527a, d = 0x1_03de…527a.
- **MULMOD with modulus ≥ 2^192** (the `z[3] != 0` path of bor's memo, which uses `reduce4` with a reciprocal): 308 occurrences.
  - 12 of them use a modulus other than 2^256-1. These come from `getNextSqrtPriceFromAmount0RoundingUp` with L ≥ 2^96.
  - There are 7 distinct such moduli.
  - The sequence is a run of 172 with 2^256-1, then D1 twice, then 2^256-1, then D2 twice, and so on: 13 runs, 295 memo hits, 12 misses after a different modulus.
- **Knuth add-back at TickMath.sol:104** (`div(not(0), price)`). There are 101 TickMath DIVs, and 9 of them take the add-back in the model of holiman/uint256 v1.3.2 `udivremKnuth` (`harness/knuth.py`).
  - The prices are 0xd441…04e3 (tick 3748) and 0x88c1…6ee9 (tick 12540).
  - The model is a transcription of `uint256.go` fetched in this cycle. It checks itself against exact division on 40,000 random cases.
  - Its full scan finds 18,629 positive ticks with the add-back, smallest 3748 (`results/tick_addback_model.json`). The 11 such ticks I checked from `cycles/047/arith-go/results/cases_v1.jsonl` all appear in the model's list.
- Bonus: 8 add-backs in MULMOD's 512-bit `udivrem`, and 81 `qhat_dec` in DIV.
- bor's memo source: repo 0xPolygon/bor, commit 247e3857…, `core/vm/mulmod_memo.go` (excerpt in `src/bor_excerpts/`). It is keyed on the full 4-word modulus and is used by both `opMulmod` and the switch interpreter (`interpreter_dispatch.go:135-143`).

## Networks (`results/compare_nets_vs_anvil.json`, `results/answers_table.json`, raw answers in `raw/`)

84 `eth_call`s were sent. 77 returned a digest, and all 77 are identical to the anvil reference and to the exact model (1491/1491 words).

| network | chain | client (web3_clientVersion before / after) | result |
|---|---|---|---|
| Ethereum | 1 | reth/v2.11.0-b9abbcc | identical |
| Optimism | 10 | op-reth/v0.0.0-dev / op-reth/v2.10.0-65e80332 | identical |
| Base | 8453 | reth/v2.5.2-9e380dd/base/v1.5.6 | identical |
| Unichain | 130 | op-reth/v2.11.0-rc.1-f3c48c1d | identical |
| Zora | 7777777 | conduit-op-reth/v2.5.1-8f0ccac | identical |
| Worldchain | 480 | world-chain/v2.8.2-9596311 | identical |
| Ink | 57073 | op-reth/v2.11.0-rc.1 | identical |
| Soneium | 1868 | op-reth/v2.11.0-rc.1 | identical |
| Celo | 42220 | reth/v2.2.0-74cc8bb and Geth/v0.1.0-untagged-c7ed55b8 (op-geth) | identical (11 digests) |
| X Layer | 196 | reth/v2.3.0/xlayer/v0.0.7 | identical |
| Arbitrum One | 42161 | nitro/v3.13.0-rc.9 | identical |
| Robinhood Chain | 4663 | nitro/v3.13.0-rc.9 | identical |
| Elysium | 99901 | nitro/vlocal | identical |
| Polygon | 137 | 5 bor builds (below) | identical (31 digests) |
| BNB Smart Chain | 56 | Geth/v1.8.2 and Geth/v1.8.2-4e1c8247-20261104 | identical (17 digests) |
| Avalanche | 43114 | avalanchego/1.15.3 | api.avax.network refused with **HTTP 429** (Cloudflare 1015). I stopped using that endpoint for eth_call. avalanche-c-chain-rpc.publicnode.com (chainId 0xa86a) returned identical |
| Monad | 143 | Monad/0.16.7 | identical |
| MegaETH | 4326 | mega-reth/v2.3.1 | identical |
| Tempo | 4217 | tempo/v1.19.2 | identical |
| Arc | 5042 | arc/v1 | identical |
| HyperEVM | 999 | hyperliquid evm Mainnet | identical |

**Polygon** (polygon-bor-rpc.publicnode.com, 30 repeats plus 1 in the network sweep, all identical). Five bor v2.13.0-beta2 builds appeared in `web3_clientVersion`: 1e6d300eaca7, c7de5655ad3b, 1fb8158d19b7, ac523db4cc40, 10da891d4169.
- These match the "five builds" count in the brief. I did not open the cycle-47 file that lists them.
- The endpoint is load-balanced per request, so the build that executed a call cannot be identified directly.
- Calls bracketed by the same build before and after: 1e6d300eaca7 ×4, c7de5655ad3b ×2, 1fb8158d19b7 ×1.
- ac523db4cc40 and 10da891d4169 never bracketed a call, so I cannot show that they executed one. ac523db4cc40 appeared in 9 brackets and 10da891d4169 in 1.

**BNB.** 16 repeats plus 1. Both builds bracketed: Geth/v1.8.2 ×8, and v1.8.2-4e1c8247 ×1 with both before and after.

**Celo.** 16 repeats plus 1.
- 6 repeats were refused with `-32019 block is out of range`. This is a lagging backend asked for the latest block reported by another one; it is not an override refusal.
- op-geth (`Geth/v0.1.0-untagged-c7ed55b8`) appeared on one side of 6 brackets but never on both sides.
- **No op-geth answer can be shown.** All 11 Celo digests are identical either way.

## Negative controls

1. **Perturbed reference word.** The reference word `snap 5 P0.feeGrowthGlobal0` was XORed with 1. The comparison reports exactly that 1 difference at index 619 (`results/compare_perturbed.json`).
2. **M501.** Pool.sol:501 changed from `>=` to `>`, in a separate tree, deployed at the same scratch address: **48 words differ** (`results/compare_mutants.json`).
   - Position 0's poke at tick 300 collects about 0.4× too much in fees: callerDelta 0x23ea…/0x2d68… against 0x582f…/0x880b… in the reference.
   - The helper's later removal fails (op63 ok 1 → 0). This shows that a stuck withdrawal is visible in the digest.
3. **MPACK.** The tick-update packing `shl(128, liquidityNet)` changed to `shl(127, …)`: **302 words differ**.
   - The first difference is at `snap 2 P0.tick[-887272].gross|net`.
   - A later settle fails (marker `0xFA11ED`).
4. **Branch-model controls.** `knuth.py` checks itself against exact division. The 11 add-back ticks from `cases_v1` that I checked agree.

## Candidates / leads

None. Every engine answer agreed with the exact-integer specification, so there was no observation to reduce.

## What this could not cover read-only

- **Load-balanced backends.** Which backend executed each call is inferred only from `web3_clientVersion` brackets. Polygon builds ac523db4cc40 and 10da891d4169 and Celo's op-geth are not proven to have answered.
- **Producers and sequencers.** `eth_call` exercises the RPC node only, not block producers, sequencers or parallel executors. Bor's memo is per-EVM state, and a builder that reuses or shares an EVM across transactions or goroutines would not show up here. That is code-reading territory, and I did not pursue it.
- **Transaction boundaries.** One call is one transaction, so memo state, keccak caches and transient storage are not tested across transactions.
- **Gas.** Gas words are not in the digest.
- **Out of scope:** hooks, dynamic fees, and tokens other than the minimal ERC-20.

## Commands (seedless and deterministic; the rng seed 48 is only for `knuth.py`'s self-test)

```
W=/home/user/v4-core/research/network-risk/cycles/048/pm-pool-paths-on-engines
mkdir -p $W/tree/test && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt,snapshots} $W/tree/ && ln -s /home/user/v4-core/lib $W/tree/lib
cd $W/tree && forge build src/PoolManager.sol
cp $W/harness/PoolDriver.sol test/ && FOUNDRY_OPTIMIZER_RUNS=200 FOUNDRY_VIA_IR=false forge build test/PoolDriver.sol --out out_driver --cache-path cache_driver
anvil --port 8581 --silent &
cd $W && python3 -I harness/probe.py codes http://127.0.0.1:8581 tree/out tree/out_driver results/codes.json
python3 -I harness/probe.py model results/model.json
python3 -I harness/probe.py run results/codes.json http://127.0.0.1:8581 results/ref_anvil.json anvil-local
python3 -I harness/probe.py compare model results/ref_anvil.json --json results/compare_model_vs_anvil.json
python3 -I harness/probe.py compare model results/ref_anvil.json --perturb --json results/compare_perturbed.json
python3 -I harness/trace.py results/codes.json http://127.0.0.1:8581 results/trace_branches.json
python3 -I harness/knuth.py
python3 -I harness/probe.py nets results/codes.json /home/user/v4-core/research/network-risk/state/networks.json raw/nets
python3 -I harness/probe.py compare results/ref_anvil.json raw/nets --json results/compare_nets_vs_anvil.json
python3 -I harness/probe.py run results/codes.json https://avalanche-c-chain-rpc.publicnode.com raw/avalanche_alt/43114_publicnode.json "Avalanche(publicnode)"
python3 -I harness/probe.py repeat results/codes.json https://polygon-bor-rpc.publicnode.com raw/polygon polygon 30 3
python3 -I harness/probe.py repeat results/codes.json https://bsc-dataseed1.bnbchain.org raw/bnb bnb 16 3
python3 -I harness/probe.py repeat results/codes.json https://forno.celo.org raw/celo celo 16 3
# mutants (fresh anvil per build so the deployer nonce is 0)
for M in M501 MPACK; do mkdir -p tree_$M && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt} tree_$M/ && ln -s /home/user/v4-core/lib tree_$M/lib; python3 -I harness/make_mutants.py tree_$M $M; (cd tree_$M && forge build src/PoolManager.sol); done
anvil --port 8582 --silent & python3 -I harness/probe.py codes http://127.0.0.1:8582 tree_M501/out tree/out_driver results/codes_M501.json
anvil --port 8583 --silent & python3 -I harness/probe.py codes http://127.0.0.1:8583 tree_MPACK/out tree/out_driver results/codes_MPACK.json
for M in M501 MPACK; do python3 -I harness/probe.py run results/codes_$M.json http://127.0.0.1:8581 results/negctl/mutant_$M.json mutant-$M; done
python3 -I harness/probe.py compare results/ref_anvil.json results/negctl --json results/compare_mutants.json
```

`results/codes.json` holds every runtime that was placed, so the network calls can be repeated without a build. RPC methods sent to networks: `web3_clientVersion`, `eth_chainId`, `eth_blockNumber`, `eth_call` with a state override. `tree*/out` and `tree*/cache` were deleted.
