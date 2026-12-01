# precompile-sweep (cycle 47, Phase 3.2)

**Break (dust-bounded):** On Arc, the network's USDC ERC-20 face 0x3600..0000 reports the PoolManager's 18-decimal native balance floored to 6 decimals. Through unmodified `PoolManager._settle` an ordinary account can force-feed `1e12 - (N mod 1e12)` wei, be credited 1 face unit (1e12 wei) and take it out. That takes `N mod 1e12` wei of native that backs honest native claims (invariants 2 and 3; invariant 1 too if gas is ignored). Each run takes less than 1e12 wei (under 1e-6 USDC), less than the gas it costs. It is recorded as an eth_call witness on live Arc state.

## Candidate C1: Arc 6-decimal face over the 18-decimal native balance
- src: `src/PoolManager.sol` L285 (`sync`: reserves = `balanceOfSelf()`), L358-360 (`_settle`: `paid = reservesNow - reservesBefore` in face units), L291-297 (`take` -> `Currency.transfer`); `src/types/Currency.sol` L94 (`balanceOf(address(this))`) and L73 (transfer CALL).
- Network behaviour (observed this cycle): Arc (chainId 5042, https://rpc.mainnet.arc.io). `face.balanceOf(PM) = floor(native/1e12)`: the live PoolManager 0x8366a39CC670B4001A1121B8F6A443A643e40951 at block 0x2086029 has native 2798325176410880137541762 wei and face 2798325176410, remainder 880137541762 wei. `face.transfer(to, 1)` from the PoolManager moves 1e12 wei of native. Force-feed by SELFDESTRUCT from a contract created in the same transaction works on Arc.
- Sequence (inside an `unlock` callback; victims are holders of native ERC-6909 claims or native liquidity, with no attacker token or hook involved): `sync(face)` -> `new Feeder{value: 1e12 - N%1e12}(PM)` (selfdestruct) -> `settle()` returns 1 -> `take(face, attacker, 1)`. Deltas net to zero and unlock succeeds.
- Before and after (eth_call, blocks 0x2085fa1..0x2085fab, this checkout's PoolManager created by CREATE inside the call):
  - honest claim 5e11 wei: PM native goes from 5e11 to 0. The attacker pays 5e11 and receives 1e12, a net gain of +5e11 wei. The honest burn+take of 5e11 then reverts and the claim stays at 5e11.
  - honest claim 1.5e18+777000000001: the force-feed is 222999999999, the attacker nets +777000000001 wei, PM native drops to 1.5e18, and the honest full withdraw reverts.
- Controls:
  - Arc, force-feed one wei short: settle credits 0, the attack reverts, and the honest user withdraws in full.
  - Celo 18-decimal CELO face (0x471E..a438), same scenario: attacker net 0, and the honest user withdraws in full.
- Witness: `harness/Scenario.sol` with `harness/arc_scenario.py`, output in `results/arc_scenario.json` and requests in `raw/rpc_5042.jsonl` / `raw/rpc_42220.jsonl`.
- Rerun: `cd tree && forge build && cd ../harness && python3 -I arc_scenario.py`. The runtime is also saved as `harness/Scenario.runtime.hex`, sha256[:16] of Scenario.sol is 2783ad4e5032f2ed.
- Severity: each run takes at most `N mod 1e12` (< 1e12 wei, < 1e-6 USDC). Only native that honest flows deposit in amounts that are not multiples of 1e12 refills the remainder. It is not profitable after gas, and it is probably not the planted weakness, because it needs no change to src/.

## Sweep (steps 1-3)
- Enumeration: an eth_call Scanner was placed at each PoolManager address. It covered 0x0..0x20ff on all 21 networks, which includes 0x64-0xff, 0x100, 0x800-0x814, 0x1000-0x10ff and 0x2000-0x20ff. It also covered the following ranges and contracts:
  - 0x4200..00-ff on the OP-derived chains;
  - Avalanche 0x01/02/03..00-ff;
  - MegaETH 0x6342..00-ff;
  - HyperEVM 0x20..00-ff, 0x2222.., 0x3333.., 0x5555..;
  - Tempo 0x20c0..00-ff plus its system addresses;
  - Arc 0x1800..00-ff and 0x3600..00-ff;
  - the Celo registry 0xce10, the CELO face, and 20 FeeCurrencyDirectory entries (re-enumerated this cycle; identical to the draft);
  - the wrapped-native contracts and OP 0xDead..0000.

  An address is selected when it has code, when its account is warm (EXTCODESIZE gas 108 against a cold baseline of 2608, or 10108 on Monad; this finds every active precompile of the live client), or when it answers an empty STATICCALL.
- Probe: `harness/Driver.sol` (runtime = `harness/driver.hex`, verified identical to the compiled source) at the PoolManager address, so msg.sender is the PoolManager. Total: 3083 targets on 21/21 networks with 0 probe errors (`sweep.json`, `results/stageB_*.json`).
- Findings:
  - No currency that honest users hold produces a PoolManager-accepted payout without movement.
  - The only payout-without-movement targets are 0x01 (ecrecover) and 0x100 (p256verify), plus code-less addresses. Their balanceOf reverts, so they can be dead currencies of the attacker's own pool only.
  - 0x02, 0x03 and 0x04 return a constant balanceOf and their transfer fails.
  - 418 targets are valid hook addresses. None answered any permitted callback with its own selector, so pools naming them as hooks revert.
- Sync to settle: balanceOf rises with force-fed native only on the native faces: OP and Zora 0xDead..0000, where every transfer reverts; Polygon 0x1010, where transfer with amount > 0 returns false; and the Celo face, which is 18 decimals and shows zero gain in the scenario. The Arc face rises only in 1e12 steps, which is C1. WETH-style flags come only from deposits the PoolManager paid for itself (MISC calls from the PoolManager's own address).

## Rebuilt or checked and kept from the earlier draft
- **Kept after checking:**
  - the tree (src and foundry.toml identical to the checkout);
  - `Driver.sol` and `Scanner` bytecode (matched against the compile);
  - stage A and B results for 17 networks (Ethereum agreed with this cycle's `control.py` rerun);
  - the Celo fee-currency list (re-fetched, identical).
- **Rebuilt:**
  - the classifier rule in `lib.py`. The draft treated every code-less target's balanceOf as reverting. Solidity 0.8.26 skips extcodesize when return data is decoded, and `harness/CurrencyProbe.t.sol` pins this: 6 pass, and the planted wrong-rule test fails.
  - stage A for Robinhood (the draft scanned 4608/8448 after a 429; now 8448/8448).
  - stage B for Base (the draft had 256 errors from 429s), Robinhood, Arc and HyperEVM (missing in the draft).
  - `reclass.py` and `sweep.json`.
  - `test/utils` restored in the tree (src/test imports it).
- **Added:** the Arc scenario and controls, and negative controls rerun with the fixed classifier.

## Negative controls
- `negctl.py` (Ethereum): real USDC with PoolManager balance 38607379261870 gets no flags. The no-code address gets a reverting balanceOf and silent payouts. The planted NoopToken and NativeFace both get PAYOUT_WITHOUT_MOVEMENT, and NativeFace also gets FOLLOWS_FORCEFED (`results/negative_control_classifier.json`).
- `CurrencyProbe.t.sol`: the planted reversed rule fails.
- The Arc one-wei-short and Celo 18-decimal controls are described under C1.

## Commands
- `cd harness && python3 -I stageA.py <cid> && python3 -I stageB.py <cid>`
- `python3 -I reclass.py`, `python3 -I negctl.py`, `python3 -I control.py`, `python3 -I celo_fee.py`, `python3 -I arc_scenario.py`
- `cd tree && forge test --match-contract CurrencyProbeTest` (solc 0.8.26, via_ir, 44444444 runs, cancun)
- No randomness and no seeds. Results are tied to the block numbers in the raw logs.

## Not covered read-only
- How much of the live Arc PoolManager's native balance is honest entitlement versus surplus.
- Precompile behaviour under real block context (eth_call only).
- HyperEVM read precompiles 0x800-0x814 change between blocks, not within a transaction, so they cannot move a sync-to-settle window.
- MISC public-function calls were issued from the PoolManager's address, not from an attacker's.
