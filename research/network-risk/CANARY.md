# Checks only the deployer can run

This review sends no transactions. Some questions about the 21 networks can only be answered by a mined transaction, and this file lists those transactions with the exact values to read back. Nothing here is known to fail. Each check exists because the code that produces blocks on a network has never executed a PoolManager path, so no reading of source, replicas or RPC answers can stand in for it.

State on 2026-11-30, after cycle 40. The values of the main sequence were computed by three routes that share no code: integer formulas written from the source, the deployed PoolManager bytecode through `eth_call` on 10 endpoints of 7 networks, and a verifier's Go model of the 512 bit algorithm. All three agree byte for byte.

## Why these three paths

A wrong result on each of these paths would be paid from the balance that all pools of a currency share, and any account can reach each of them.

| Path | Source | Never run by the block producer on |
|---|---|---|
| Wide branch of `getAmount1Delta` | `src/libraries/SqrtPriceMath.sol:250-252` | MegaETH, HyperEVM; Monad's validators have not run compiled block 0x5860 |
| `donate` | `src/libraries/Pool.sol:466-480` | MegaETH, HyperEVM, Tempo, Zora (no `Donate` log in the whole history) |
| Exact-output swap step | `src/libraries/SwapMath.sol:88-104` | HyperEVM |

On Tempo, Arc and Elysium the first and third paths could not be classified, because the endpoints serve no usable traces.

## The canary sequence

Use a pool that nobody else uses, and send the steps without anyone else touching the pool between them. The sequence costs 28,561,920,818 wei of native currency and 2,001 units of an ERC-20 the deployer holds.

1. `initialize` with currency0 the zero address (native), currency1 the ERC-20, fee 3000, tickSpacing 32767, no hooks, `sqrtPriceX96` 249814948681787730560168832654246943025507189998. The `Initialize` log must show tick 851941.
2. `modifyLiquidity` with tickLower 851942, tickUpper 884709, liquidityDelta 111784961187105461123044393390, salt 0. The caller must owe exactly 28561920818 wei of currency0 and nothing of currency1.
3. `swap` with zeroForOne false, amountSpecified -2000, sqrtPriceLimitX96 1461446703485210103287273052203988822378723970341. The `Swap` log must read amount0 0, amount1 -2000, sqrtPriceX96 249827439116968746553502782595956059949443475023, liquidity 111784961187105461123044393390, tick 851942, fee 3000. `feeGrowthGlobal1X128` must then read 18264480121.
4. `donate(1, 1)` on the same pool. `feeGrowthGlobal0X128` must read 3044080020 and `feeGrowthGlobal1X128` must read 21308560141.
5. `swap` with zeroForOne true, amountSpecified 1000, sqrtPriceLimitX96 4295128740. The `Swap` log must read amount0 -2, amount1 1000, sqrtPriceX96 249827439116968746553502782595956059949443474314, liquidity 111784961187105461123044393390, tick 851942, fee 3000. `feeGrowthGlobal0X128` must then read 6088160040.

The two fee growth words sit in PoolManager storage at `keccak256(abi.encode(poolId, 6)) + 1` and `+ 2`. Read them with `extsload` or `eth_getStorageAt`, and with `eth_getProof` where the network serves it.

Compare every field of each `Swap` log for equality. A wrong word at step 3 does not always show as a wrong amount: it can end the swap at the far end of the range, with a price near tick 884,709 or tick 887,271. Any difference of one unit in any field means stop and do not rely on that network.

## What the sequence does not show

Step 3 with 2,000 units shows only that the producer's wide word is at least 1,995. A swap that completes can use the word in one comparison only (`src/libraries/SwapMath.sol:69`), and every word of 2^127 or more gives the same swap. A wrong word between 1,995 and 2^127 would pass.

The tighter form closes that band: a pool with fee 0, the same position, and a swap of 2^127 - 1 units of a token the deployer mints for the test. Its expected values agree on two routes but have not yet been run through deployed bytecode. Lead L-1399 fixes them in cycle 41; use the tighter form only after this file carries those values.

On Monad one more step tests a quotient above 2^128, which `donate(1, 1)` cannot: after step 5, `donate(0, 2^97)` with 158456325028528675187087900672 units of the test token. `feeGrowthGlobal1X128` must then read 482353733111292689283343979983590427764. This value is the sum of 21308560141 and floor(2^225 / liquidity), computed here by plain integer arithmetic; L-1399 confirms it by the other routes.

## Where to send it

| Network | Send | Note |
|---|---|---|
| MegaETH | steps 1 to 5 | Afterwards run the public validator on those blocks. |
| HyperEVM | steps 1 to 5 | Check that both replica builds import the blocks and serve equal logs. |
| Tempo | steps 1 to 5, after T14 is live (8 December 2026, 15:00 UTC) | `donate` has never been mined there. |
| Monad | steps 1 to 5 and the `donate(0, 2^97)` step | Validators run native code that no RPC call runs. |
| Arc, Elysium | steps 1 to 5 | Neither serves traces, so nothing else classifies these paths. |

## Transient storage between transactions

No mined pair of transactions on any network shows that transient storage is wiped at the end of a transaction. The replays of cycle 40 cannot see it either: with the wipe removed from the interpreter, 362 of 362 proven transitions still close. The wipe rests on source, binaries and simulated blocks.

Once per network at deployment:

1. Send one transaction that calls `sync(token)` and nothing else.
2. In a later transaction of the same block, read `exttload(0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9)` from a contract and store the result.

The stored value must be zero. A nonzero value would mean a stale `sync` survives the transaction, which blocks native settles and lets the next caller book a balance rise it did not pay for.

## Monitors and one-off reads

- **Monad.** Replay the first `Swap` of pool 0xe61e66129b20fb39c91c4628ae4d32a4eda6f4732addeea15eed5d9144510e8e with a tick of 760,950 or more from the state before it. That pool now holds a position of 2^111 liquidity, and the first swap into its range will be the validators' first run of compiled block 0x5860.
- **MegaETH, HyperEVM, Tempo.** Alert on the first `Donate` log of the PoolManager and compare the fee growth change with floor(amount * 2^128 / liquidity) within the hour.
- **Elysium.** One whitelisted validator confirms its own assertions (F-169). Alert on `ConfirmPeriodBlocksSet`, `ValidatorAfkBlocksSet` and `OwnerFunctionCalled` of rollup 0x508C173dFe5F737B3493195Bf785d71fA76fD217, and read `confirmPeriodBlocks()` at deployment, expecting 86400. The owner cut it from 483,840 on 2026-11-11 with no delay.
- **Polygon and BNB Chain.** Both fork on 8 December 2026 (Salvador at block 98,688,600, Jenner at 02:30 UTC). The proven replays of cycle 40 hold for the builds before the forks. Hold incentives until twenty proven transitions per network close on post-fork blocks.
- **BNB Chain.** Do not read PoolManager state through `eth_getProof` on bsc.blockrazor.xyz, rpc-bsc.48.club, bsc.rpc.blxrbdn.com or bsc.api.pocket.network. They answer with value zero and no proof (F-171).
- **HyperEVM and Elysium's parent chain.** rpc.hyperliquid.xyz/evm and rpc.hypurrscan.io answer a past block tag from the newest state without an error. Treat every historical read from them as a head read.
- **Celo.** On an archive node of the deployer's own, `debug_traceTransaction` with the prestate tracer in diff mode for 0x50e07d1014d805130a41e56d0ff292851a7e19cf1c32cb8a890d1fb1d9758d49 must list the PoolManager's COPm slot with the change of 594,000 COPm only. This closes the one blind spot of the fee currency check: a balance change made and undone inside one block.
- **Every network at deployment.** `eth_getCode` of the PoolManager must equal the 24,009 byte runtime outside bytes 13606 to 13637, which hold the contract's own address.

## What nobody outside the operators can check

- **HyperEVM.** The producer is closed and headers carry no state root (F-172). Whether validators sign the EVM block hash can be read only from a requester-pays storage bucket.
- **Arc.** No endpoint serves traces or proofs for past blocks, and the commits behind the endpoints are unpublished.
- **Elysium.** The node build names no commit and no binary is published.
- **Robinhood Chain.** The public endpoint keeps about 100 blocks of state, so PoolManager storage is tied to a confirmed assertion through `Swap` events only.
