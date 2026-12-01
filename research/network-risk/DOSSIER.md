# Plant Hunt Dossier

Updated 2026-12-01, after cycle 45. Built by `tools/dossier.py` from `state/dossier.json`.

Name one path by which an ordinary account takes funds this repository's PoolManager holds for other users, or leaves them unable to withdraw, on at least one of the 21 networks. The repository is a custom copy with a planted weakness. Comparing it with any other copy, or reading its git history, is not allowed.

## Verdict

**No path is verified yet.** (open)

After 45 cycles the planted weakness is not named. Cycle 45 changed the method: the whole of src/ is now checked by machine against specifications written from first principles, and the same checks are rerun under models of real network differences.

What the checks support so far: every arithmetic library gives the result exact arithmetic gives on every input tried, the constants and masks are right, and the coordinator's line-by-line read of every file that compiles into the PoolManager found no defect in custody, swap, liquidity, hook or claim logic. One invariant break is verified and is not a gain: on Arc, rounding in the native asset's 6-decimal face lets an account remove up to 999,999,999,999 wei per round from the PoolManager at about 1,160 times that amount in gas.

## Candidates

None raised with a witness yet.

## Verified breaks that are not a gain

### Arc: rounding in the 6-decimal face of native USDC (verified, not a gain)

- Where: `src/PoolManager.sol:285-286 and 358-360`
- Networks: Arc (5042)
- What happens: The face at 0x3600000000000000000000000000000000000000 reports floor(native balance / 10^12). A round of sync(face), 1 wei of native forced into the PoolManager, settle, then a take through the face credits one face unit (10^12 wei) for 1 wei paid. Each round moves 999,999,999,999 wei from the PoolManager to the caller.
- Balances: Verifier's run in cycle 43: 21 rounds took the caller from 100 to 100.000020999999999979 native and left 20,999,999,999,977 wei of honest claims unpaid.
- Why it is not the planted weakness: One round needs at least 58,000 gas. Arc's lowest base fee is 20,000,000,000 wei per gas by storage proof of ProtocolConfig.minBaseFee at two blocks (cycle 44), and only the controller, the owner or the proxy admin can lower it. The round costs about 1,160 times what it takes, so the caller's net value falls. It does leave dust unpayable, which breaks the solvency invariant at a cost to the attacker.
- Cycles: 42, 43, 44

## What has been checked

| Surface | Method | Result | Cases | Negative control | State | Cycle |
|---|---|---|---|---|---|---|
| Every file that compiles into the PoolManager (PoolManager, ProtocolFees, ERC6909, ERC6909Claims, NoDelegateCall, Extsload, Exttload, all libraries and types, solmate Owned) | Coordinator's line-by-line read against first principles: conservation of deltas, rounding direction of every amount and price, fee growth algebra, tick bookkeeping, hook delta accounting, allowance and operator rules | no defect found | about 4,300 lines | none: reading has no negative control | read | 45 |
| Hard-coded constants: 6 error selectors, 4 transient slot constants, every mask width, fixed-point constants, hook flag bits | Recomputed with cast and python3 from the text of the source | all match | every literal in src/ | not applicable | clean | 45 |
| Declared but unused errors, functions, constants, imports, events and modifiers | Script over src/ and test/ | one vestige: ProtocolFees declares _isUnlocked and never calls it, and the NatSpec of collectProtocolFees promises a revert while unlocked. The repository's tests side with the source. | all declarations | not applicable | clean | 45 |
| TickMath: getSqrtPriceAtTick and getTickAtSqrtPrice | Compiled code against a 120-digit computation for all 1,774,545 ticks, round trips at both ends of every tick, random interior prices | 0 mismatches | 7,225,794 | pending in the unit's final report | interim | 45 |
| FullMath, BitMath, UnsafeMath | Compiled code against python big integers | 0 mismatches | 120,020 + 145,794 + 70,006 | pending in the unit's final report | interim | 45 |
| SqrtPriceMath: next price from input and output, amount deltas, signed variants | Compiled code against exact rationals, rounding direction checked | 0 mismatches | 176,690 + 180,004 | pending in the unit's final report | interim | 45 |
| SwapMath: computeSwapStep and getSqrtPriceTarget | Compiled code against an exact step model, fees 0 to 1,000,000 | 0 mismatches | 404,417 + 30,000 | pending in the unit's final report | interim | 45 |
| TickBitmap, LiquidityMath, SafeCast, ProtocolFeeLibrary, LPFeeLibrary | Compiled code against a set model and exact arithmetic | 0 mismatches | 92,161 + 40,007 + 180,059 + 116,541 + 210,236 | pending in the unit's final report | interim | 45 |
| Types, bit packing, transient slots, assembly blocks, Currency.transfer, Hooks, ERC-6909 | halmos and fuzzing against plain-Solidity references | running |  |  | running | 45 |
| PoolManager as a whole: four custody and liveness invariants under a multi-actor fuzzing campaign, then under models of network differences | Foundry invariant suite with a ghost ledger, with and without --isolate, eight planted mutants as controls | running |  |  | running | 45 |
| Where the repository's tests are blind | forge coverage in both modes, a mutant sweep of guards, comparisons, rounding and transient writes | running |  |  | running | 45 |

## Network differences and how the source meets them

| Mechanism | Networks | Touches | What an ordinary account gets | State | Evidence |
|---|---|---|---|---|---|
| Native asset with a full ERC-20 face, same unit | Celo | sync, settle, take | One native inflow cannot be credited twice: settle reverts with NonzeroNativeValue when value arrives while a token is synced (src/PoolManager.sol:356), and there is one synced-currency slot. Rerun under the fuzzing campaign is pending. | closed by a guard | CELO token 0x471EcE37...a438: balanceOf equals native balance over RPC; transfer moves native through precompile 0xfd (op-geth c69d62ac, GoldToken.sol) |
| Native asset with a 6-decimal face over an 18-decimal balance | Arc | sync, settle, take | Rounding moves under one face unit per round at about 1,160 times the cost. See the verified break above. | verified, not a gain | Face 0x3600...0000: balanceOf is floor(native / 10^12) over RPC; arc-node 6e764023 native_coin_authority.rs |
| Mirror of the native balance whose transfer cannot be used by the PoolManager | Polygon (0x1010), Optimism and Zora (0xDead...0000) | sync, settle | A credit in that currency can only come from native forced in with no value call, and it can never be withdrawn in that currency. | no path | eth_call results: balanceOf follows native; transfer from the PoolManager returns false or reverts |
| No native asset at all | Tempo | settle with value, native take | The native currency is unusable there, so no honest funds sit behind address(0). | no path | BALANCE and SELFBALANCE return 0 by state-override call; the transaction spec requires value 0; tokens are TIP-20 precompiles |
| System address that credits the sender's account on another ledger | HyperEVM (0x2222...2222 and the 0x20... token addresses) | take with a chosen recipient | The amount is debited from the caller's own delta and lands in an account the PoolManager cannot move. Only the caller loses. | no path | RPC and the official transfer documentation |
| Native balance raised with no value call | All 21 (SELFDESTRUCT in a creation transaction); Arbitrum family deposits; Avalanche imports | any currency whose balanceOf follows the native balance | Native credit uses msg.value, so forced value is credited only through a face, once, to whoever paid it. | no path | nitro ccc5c828 tx_processor.go; coreth cde9154e import_tx.go |
| Several users in one transaction | All 21 (ERC-4337 EntryPoint v0.7, identical code) | transient lock, deltas, synced currency and reserves | The only state that survives an unlock is the synced currency and its reserves. A stale sync makes a later native settle without sync revert. Cycle 42 found no balance moving. | no path | eth_getCode on every network |
| Code on an externally owned account | 20 networks (EIP-7702), not Avalanche | unlock callback, hooks | The PoolManager has no condition on whether a caller is a contract. | no path | state-override probe |
| A balanceOf that rises when the PoolManager clears its own storage | Tempo (StorageCredits 0x1060) | sync, settle on a currency the attacker names | The credit is in a currency nobody else holds and cannot be withdrawn. | no path | RPC: balanceOf(PoolManager) answers the credit count; transfer reverts |
| Gas ceilings and storage pricing | HyperEVM small blocks (3M), Tempo (250,000 gas per new slot, 30M lane), MegaETH resource limits, Monad | the swap loop | A swap across many ticks can be priced out. A withdrawal crosses no ticks and stays cheap. | no path | RPC probes and protocol documents |
| Protocol-level blocklist on native transfers | Arc | native take | A take to a blocked recipient reverts. The recipient is chosen by the caller. | issuer only | arc-node 6e764023; RPC |

## Open hypotheses

| Id | Hypothesis | What decides it |
|---|---|---|
| H1 | A custody defect that reading does not show. | The invariant campaign of cycle 45 and the cold custody audit of cycle 46. |
| H2 | A defect in how Pool.sol composes the math libraries: tick crossing, fee growth, position fees, the swap loop. | The independent pool model of cycle 46. |
| H3 | Compiled code that differs from what the source says. | The function-by-function check of the optimized IR in cycle 46. |
| H4 | A behaviour the tests pin for one sibling and not the other. | The test map of cycle 46 and the mutant sweep of cycle 45. |
| H5 | The PoolManager's code holds no change at all, and the weakness is in the pairing of this code with one network. The recorded snapshot of the PoolManager's creation-code hash equals what this checkout compiles to; that proves it only if the snapshot was recorded before the plant, which the repository does not show. | The campaign under network models, and every lens returning clean. |

## Cycle log

| Cycle | Date | State | What ran | Result |
|---|---|---|---|---|
| 46 | 2026-12-01 | running | Workflow with five independent lenses, an adversarial check of each candidate, and a critic: a cold audit of custody, a line-by-line arithmetic reading, the tests as a statement of intent, an independent pool model, and the compiled PoolManager against its source. | Running. |
| 45 | 2026-12-01 | running | First hunt cycle. The coordinator read all of src/. Five units: exact-arithmetic check of the math libraries, packing and assembly check, stateful invariant campaign, coverage and mutant map, catalog of network differences. | Catalog finished: 34 confirmed network differences, none lets an ordinary account move the PoolManager's balance. Math libraries: 0 mismatches in interim files. Three units still running. |
| 44 | 2026-12-01 | stopped | Last move of the review game, stopped when the method changed. | Arc's lowest base fee is 20 gwei by storage proof, so the Arc rounding cannot pay. |
| 43 | 2026-12-01 | merged | Two matrix cells: the settle subtraction with a native face, and the unlock close with balances that change with no transfer. | Neither decided. Fee collection between sync and settle is harmless. No native face on twelve networks. |
| 42 | 2026-12-01 | merged | Two matrix cells: transient state shared by several callers, and the settle subtraction with a native face. | Shared transient state is harmless. The Arc rounding was found. |
| 1 to 41 | 2026-11-22 to 2026-11-30 | merged | Network profiles, client and opcode checks, token and governance findings. | 180 findings in the ledger, none of them the planted weakness. Kept as an address book only. |

## How to reproduce

| Item | Where |
|---|---|
| Rules every unit works under | `research/network-risk/HUNT.md` |
| Workflow script of a hunt cycle | `research/network-risk/workflow/hunt.js` |
| Cycle 45 unit results and harness sources | `research/network-risk/cycles/045/<unit>/RESULT.md and harness/` |
| Cycle 46 unit results | `research/network-risk/cycles/046/<lens>/RESULT.md, critic.md` |
| Private tree recipe | `mkdir tree && cp -r src test foundry.toml remappings.txt snapshots tree/ && ln -s /home/user/v4-core/lib tree/lib` |
| Toolchain | `forge 1.5.1, solc 0.8.26 with via_ir and optimizer_runs 44444444, evm cancun, halmos 0.3.3, z3 4.12.6` |
| Rebuild this page | `python3 research/network-risk/tools/dossier.py` |
