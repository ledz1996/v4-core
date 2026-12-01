# verify-precompile-sweep-1 (cycle 47): verdict on claim C1 (Arc 6-decimal face over the 18-decimal native balance)

**Confirmed, not refuted. Invariants 2 and 3 break on Arc through unmodified `src/`: an ordinary account takes native that backs honest native claims or liquidity, and the honest holder's full withdrawal then reverts. Invariant 1 does not break once gas is counted: each round takes less than 1e12 wei (under 1e-6 USDC) and costs about 1,300 times that in gas at the current Arc base fee.**

One correction to the claim: the take is not limited to the remainder that honest deposits leave behind. The attacker can create the remainder itself with `take(native, 1)`, so the rounds repeat without limit at 1e12 - 1 wei each. The total drained is bounded by the gas the attacker is willing to burn, not by dust.

## The four decisions

| # | Question | Answer | Shown by |
|---|---|---|---|
| 1 | Reproduces on unmodified `src/`, default profile | Yes | `forge test` in a private tree whose `src/` and `foundry.toml` are byte-identical to the checkout (`diff -r` clean); artifact metadata reads solc 0.8.26+commit.8a97fa7a, viaIR true, runs 44444444, cancun. Same bytecode in the live Arc `eth_call`. |
| 2 | Ordinary account, external functions only | Yes | The attacker contract calls only `unlock`, `sync`, `settle`, `take`. The PoolManager owner is an unrelated address and no fee controller is set. No pool, token or hook belongs to the attacker. |
| 3 | The loser is outside the attacker's pools, tokens and hooks | Yes | The victim is a holder of a native ERC-6909 claim (live and local) and, locally, a liquidity provider in a hookless native/ERC-20 pool. |
| 4 | Attacker ends with more, or an honest user cannot withdraw | Honest user cannot withdraw in full. Attacker gains only before gas. | Balances below. |

## Network feature needed

- Arc (chainId 5042). The ERC-20 contract at `0x3600000000000000000000000000000000000000` (1,798 bytes of code, `decimals()` = 6) reports `balanceOf(a) = floor(native balance of a / 1e12)`, and `transfer(to, v)` called by the PoolManager moves `v * 1e12` wei of the PoolManager's native balance.
- The network must also deliver native to the PoolManager without running its code. `SELFDESTRUCT` from a contract created in the same call does this on Arc (observed in the live run). The PoolManager has no `receive`, and `settle{value}` reverts with `NonzeroNativeValue` while the face is the synced currency, so this push is the only route.
- A local model is enough to show the defect. `FaceModel` in `harness/V1ArcFace.t.sol` gives the same numbers as the live Arc run for both scenarios in the claim.

## Mechanism in `src/`

- `src/PoolManager.sol` L279-288 (`sync`, reserves read at L285): reserves are `currency.balanceOfSelf()`, in face units.
- L349-365 (`_settle`, L358-360): `paid = reservesNow - reservesBefore`, in face units. A push of `1e12 - (N mod 1e12)` wei raises the floor by one, so `paid` = 1.
- L291-297 (`take`, transfer at L295) with `src/types/Currency.sol` L73 (the CALL) and L94 (`balanceOf(address(this))`): `transfer(to, 1)` on the face pays 1e12 wei of native.
- Native (`address(0)`) and the face are two currencies in the PoolManager's accounting but one balance on the network.

## Balances

Live Arc, block 0x208ef98, this checkout's PoolManager created inside the call. All figures are wei of native.

| Scenario | PM before | Attacker pushes | Attacker net | PM after | Honest full withdraw | Honest claim left unbacked |
|---|---|---|---|---|---|---|
| Honest claim 5e11 | 500000000000 | 500000000000 | +500000000000 | 0 | reverts | 500000000000 |
| Honest claim 1.5e18+777000000001 | 1500000777000000001 | 222999999999 | +777000000001 | 1500000000000000000 | reverts | 777000000001 |
| Honest claim 1e18, 25 self-made rounds | 1000000000000000000 | 25 | +24999999999975 | 999975000000000025 | reverts | 24999999999975 |
| Honest claim 1e18, 100 self-made rounds | 1000000000000000000 | 100 | +99999999999900 | 999900000000000100 | reverts | 99999999999900 |

In every row the honest holder could still withdraw what the PoolManager had left; the last column is what stays unwithdrawable.

Self-made round, inside one `unlock`: `take(native, self, 1)`, `sync(face)`, push 1 wei, `settle()` returns 1, `take(face, self, 1)`; after the last round `sync(native)` and `settle{value: n}`. All deltas net to zero.

## Cost against gain

- Gas measured inside the live call: 90,827 for a single round, 66,776 per round over 100 rounds (execution only).
- Arc head block 0x208ef98: `baseFeePerGas` 20 gwei, `eth_gasPrice` 25 gwei.
- One self-made round costs 66,776 x 20 gwei = 1.34e15 wei and gains 999,999,999,999 wei: about 1,335 to 1.
- The attack pays for itself only below about 0.015 gwei per gas. An ordinary account does not set the base fee.
- At the 30,000,000 block gas limit about 449 rounds fit in a block: about 4.5e14 wei (0.00045 USDC) of honest funds per full block.

## Controls

| Control | Where | Result |
|---|---|---|
| Push one wei short, take 1 | live Arc, local | `settle` credits 0, the attacker's call reverts, attacker net 0, honest holder withdraws in full |
| Push one wei short, take 0 | local | Attacker loses the push, honest holder withdraws in full |
| No attack | live Arc | Honest holder withdraws in full |
| 18-decimal face, single round and 25/100 rounds | live Celo block 0x5058fd7 (`0x471EcE3750Da237f93B8E339c536989b8978a438`), local `unit = 1` | Attacker net 0, honest holder withdraws in full |
| LP adds then removes without the attack | local | Succeeds |
| Planted fault: assert the Arc gain against the 18-decimal face | local `test_NEGCTL_single_must_fail_on_18_decimal_face` | Fails as intended (`20000000000000 != 20500000000000`) |
| Face read against native balance | live Arc, 4 addresses | `balanceOf` equals `floor(native / 1e12)` on all 4; the deployed PoolManager address had native 2763578589707288070096696 and face 2763578589707 |

Local suite: 12 pass, 1 fails by design (the planted fault). The fuzz test (1,000 runs, seed 0x4444, N in [1, 1e30]) holds the single-round gain at exactly `N mod 1e12`.

## Method, and how it differs from the claimant's

- Harness written from scratch. I read only their `RESULT.md`; I did not open their `Scenario.sol`, scripts or results.
- Local: forge test against a face model etched at `0x3600..0000`. The model moves native with a pranked `CREATE` + `SELFDESTRUCT`. My first model used `vm.deal`, which forge does not roll back when the enclosing call reverts; it falsified the one-wei-short control, so I replaced it.
- Live: each scenario is one contract-creation `eth_call` (no `to`). The init code is `LiveRun` from this checkout's build; its constructor deploys the PoolManager and the actors, runs the scenario against the real face and returns the observations as the call result. The only state override is the native balance of the scratch sender `0x00000000000000000000000000000000c0ffee47`. Their witness overrode runtime code at a scratch address.
- Init code: 31,537 bytes, sha256 `e96384a5bee42371df8b281500a2d803a99eff5d4773a51f1d509e6443aab16f`.

## Not covered

- A mined transaction. Everything live is `eth_call`; `block.basefee` reads 0 inside it, so the cost figures use the head block's base fee.
- The PoolManager deployed on Arc. Rule 1 forbids comparing this checkout with it; all runs use this checkout's bytecode.
- How much of the deployed PoolManager's native balance is honest entitlement.
- A `SELFDESTRUCT` push from a contract created in an earlier transaction.
- Whether this is the planted weakness. It needs no particular line of `src/` to be wrong beyond the balance-delta design of `sync`/`settle`, and I did not compare with any other version.

## Commands

```
W=/home/user/v4-core/research/network-risk/cycles/047/verify-precompile-sweep-1
mkdir -p $W/tree/test $W/harness $W/results $W/raw
cp -r /home/user/v4-core/src /home/user/v4-core/foundry.toml /home/user/v4-core/remappings.txt /home/user/v4-core/snapshots $W/tree/
ln -s /home/user/v4-core/lib $W/tree/lib
cp $W/harness/V1Actors.sol $W/harness/V1ArcFace.t.sol $W/tree/test/
cd $W/tree && forge test --skip "src/test/**" --match-path test/V1ArcFace.t.sol -vv   # 12 pass, NEGCTL fails by design
cd $W/harness && python3 -I live_run.py arc celo                                      # needs tree/out from the step above
```

- forge 1.5.1-stable (b0a9dd9), solc 0.8.26, default profile. No randomness beyond the profile's fuzz seed 0x4444.
- Endpoints: `https://rpc.mainnet.arc.io`, and the Celo `rpc` entry of `state/networks.json`. Methods used: `eth_chainId`, `eth_getBlockByNumber`, `eth_gasPrice`, `eth_getCode`, `eth_getBalance`, `eth_call`. No refusals.
- Files: `harness/V1Actors.sol`, `harness/V1ArcFace.t.sol`, `harness/live_run.py`, `results/forge_test.txt`, `results/live_run.json`, `results/live_run.stdout.txt`, `raw/rpc_5042.jsonl`, `raw/rpc_42220.jsonl`.
- `tree/out` and `tree/cache` are deleted at the end; rebuild with the forge command above before rerunning `live_run.py`.
