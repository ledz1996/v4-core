# Plant matrix

The scoreboard of the review game in `GAME.md`. 139 cells unknown, 1 harmless, 0 plant, of 140. Generated from `state/plant-matrix.json` by `tools/matrix.py md`.

A dot is an undecided cell. H is harmless: an observation showed that an ordinary account cannot take or freeze other users' funds through that line where the assumption fails. P is plant: the path is written down.

| Row | Lines | A1 | A2 | A3 | A4 | A5 | A6 | A7 | A8 | A9 | A10 | A11 | A12 | A13 | A14 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| unlock: the CurrencyNotSettled check, the lock close and the reset of the synced currency | `src/PoolManager.sol:112`, `src/PoolManager.sol:113`, `src/PoolManager.sol:361` | H | · | · | · | · | · | · | · | · | · | · | · | · | · |
| The lock guards on settleFor and clear | `src/PoolManager.sol:305`, `src/PoolManager.sol:310` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| Every toInt128 cap on an amount that crosses the manager | `src/PoolManager.sol:294`, `src/PoolManager.sol:313`, `src/PoolManager.sol:326`, `src/PoolManager.sol:334`, `src/PoolManager.sol:364`, `src/libraries/SafeCast.sol:56-59` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| burn through _burnFrom, and the truncation of the claim id in mint and burn | `src/PoolManager.sol:335`, `src/ERC6909Claims.sol:13-22`, `src/PoolManager.sol:324`, `src/PoolManager.sol:333`, `src/types/Currency.sol:110-118` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| The subtraction when the token balance has fallen since sync | `src/PoolManager.sol:360`, `src/PoolManager.sol:358-359`, `src/PoolManager.sol:285-286` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| Native payout gas, empty return data counted as success, the 32-byte minimum, and no code-size check on a token transfer | `src/types/Currency.sol:48`, `src/types/Currency.sol:64-74` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| The length checks on hook return data | `src/libraries/Hooks.sol:152`, `src/libraries/Hooks.sol:166` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| collectProtocolFees never consults the lock, and the native currency is exempt from the synced-currency revert | `src/ProtocolFees.sol:44-57`, `src/ProtocolFees.sol:49` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| Pool.swap returns a zero delta for a zero amount at a 100 percent fee, where the test expects a revert | `src/libraries/Pool.sol:311-320`, `test/libraries/Pool.t.sol:129-130` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |
| The price-limit comparison at the minimum sqrt price is inclusive in the source and exclusive in the test | `src/libraries/Pool.sol:328`, `test/libraries/Pool.t.sol:143` | · | · | · | · | · | · | · | · | · | · | · | · | · | · |

## Assumptions

- A1: Transient storage lives for exactly one transaction
- A2: Token balances change only through transfers
- A3: The native asset is address(0), moves only by value transfer, and has no second face
- A4: ERC-20 calls behave like calls to ordinary contracts
- A5: Everything the PoolManager holds can be borrowed for free inside one transaction
- A6: One address holds the funds of every pool
- A7: Code at a hook address stays what it was
- A8: address(this) identifies the contract
- A9: Gas limits leave room for the worst swap
- A10: Opcodes used by the bytecode exist and cost roughly what they cost on Ethereum
- A11: Raw storage reads are harmless
- A12: The owner and the protocol fee controller are who Uniswap governance says they are
- A13: The same address on another chain is the same contract
- A14: Blocks do not get rewritten after funds leave

## Decided cells

### unlock-close under A1: harmless (cycle 42)

With src/PoolManager.sol:112, :113 and :361 as written and one transient storage shared by every caller (forge without --isolate), 21 scenarios and all 59,319 orderings of three top-level calls left the two attacker contracts together at or below their starting 2000 t0, 2000 t1 and 2000 native, and the honest user removed both positions, burned every claim and ended with 999.999999999999999999 t0 and native, equal to the untouched control. The one effect on another user was a native deposit that reverted with NonzeroNativeValue while another account's ERC-20 sync was still in transient storage; any account lifts it with sync(address(0)) and no withdrawal was affected. Line 112 fails no repository test when deleted in either mode; lines 113 and 361 fail tests only without --isolate. Network half: mined transactions with PoolManager Swap logs for two senders on 13 networks; the Ethereum one sits in a block whose receipts root the critic rebuilt.

Networks: 1, 10, 130, 137, 143, 480, 4663, 5042, 42161, 43114, 57073, 99901, 7777777. Grade of the network half: A.

Verifier: Not broken. A seeded random script generator on the verifier's own contracts, 1,000 and 20,000 runs in one transient storage: attackers never above their starting 110 of each currency, honest account out in full less at most 4 wei per liquidity operation. Mutants show each line carries weight: without 112 a delta count is carried to the next caller, without 113 a bare take after an empty unlock moves 10e18 tokens, without 361 the honest claims cannot be paid. Limit: neither harness models a chain that wipes transient storage while an unlock is open; that is a question of the closed execution oracle.

