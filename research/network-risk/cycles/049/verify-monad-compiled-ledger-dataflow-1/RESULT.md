# Cycle 49 verifier: verify-monad-compiled-ledger-dataflow-1

**Invariants 2 and 3 break on Arc (chainId 5042), and this run reproduced it against the live Arc native face. This checkout's unmodified PoolManager ran inside a read-only `eth_call` at block 0x20a9c72. Each round moves 999,999,999,999 wei of native that backs an honest ERC-6909 native claim to an ordinary attacker. Invariant 1 does not break: the in-callback gas alone is 76,679 per round, about 1.53e15 wei at the 20 gwei base fee, so the attacker spends about 1,534 times what it takes. Severity: low. This is dust griefing, not theft.**

## Mechanism (from the `src/` text)
- `sync(face)` (src/PoolManager.sol L285) stores `face.balanceOf(PM)`. On Arc, `0x3600..0000` returns `floor(wei / 1e12)`.
- `_settle` (L355-360) credits `reservesNow - reservesBefore` in face units. If 1 wei arrives while the PM's native balance sits at `k*1e12 - 1`, the floor crosses a unit boundary and the PM credits 1 face unit.
- `take(face, 1)` (L295, Currency.sol L60-89) moves 1e12 wei out of the PM's one native balance.
- The PM accounts native `address(0)` (in wei) and the face as two separate currencies. On Arc they are one balance. The 1e12 - 1 wei the attacker gains comes from native that the PM owes to native holders.
- How the wei gets in: `settle{value}` reverts `NonzeroNativeValue` while the face is synced (L357), and the PM has no `receive` or `fallback`. `SELFDESTRUCT` gets around both, and it works on Arc from a contract created earlier and from one created in the same transaction (shown below).

## (1) Reproduces on unmodified src/, default profile (solc 0.8.26, via_ir, runs 44444444, cancun)
My private tree contains `src/` copied unmodified, `test/utils` (imports only), and my own harness. None of their code is used.
- `harness/ArcFaceVerify.t.sol` uses a local model of the face: `balanceOf = wei/1e12`, and `transfer(x)` moves x*1e12 wei of the same balance through `deal`. 5/5 tests pass:
  - `test_arc_round_victim_short`: N0 = 2728747209619607796931303. After 3 rounds, PM loss = 2999999999997, attacker +2999999999997 wei, and the attacker holds no 6909 claims. The victim's `withdrawAll` reverts. Gas is 64,605 per round in the model.
  - `test_arc_small_victim`: N0 = 5e12+7 over 4 rounds. PM loss is exactly 4*(1e12-1) and the victim's withdrawal reverts.
  - Negative controls:
    - `test_control_no_push`: credit 0, no gain, and the victim withdraws everything.
    - `test_control_one_short`: borrowing r instead of r+1 gives credit 0, and the attacker loses its pushed wei.
    - `test_control_exact_face`: with scale 1, the credit equals the push, gain is 0, and the victim withdraws everything.
- **Live Arc** (`harness/ArcProbe.sol`, contract `ArcRunner`): the runtime code was placed at scratch address `0x..c0dec0de` by state override, and `eth_call run()` was sent with value 2e18 at block 0x20a9c72. Inside the call it deploys this checkout's PoolManager, an honest depositor mints a native claim of 5e12+7, then it runs one negative-control round and two attack rounds against the real `0x3600..0000`. The result is in `results/arc_full_round_live.json`:
  - decimals 6. PM native 5000000000007, face 5.
  - Control round: credit 0. PM 5000000000008, attacker -1 wei.
  - Attack rounds: credit 1, gas 76,679 per round. PM 3000000000010, attacker 1000001999999999997 (start 1e18, so net +1999999999997). Face(PM) 3.
  - Victim full withdrawal: **reverts**. Withdrawal of the remaining 3000000000010: succeeds. **Unbacked claim left: 1999999999997 wei.**
  - Before the live run, the same runner on the local model returned identical numbers except gas (64,433).
- **Live Arc face semantics** (`harness/ArcFaceSemantics.sol`, `results/arc_face_semantics_live.json`). Stand-in balance 5e12-1 gives face 4. A SELFDESTRUCT of 1 wei from a pre-existing contract gives 5e12 and face 5. A same-transaction CREATE+SELFDESTRUCT gives 5e12+1 and face 5. `transfer(sink,1)` moves exactly 1e12 wei. The local model gave the same 9 values, and the scale-1 control gave different ones.

## (2) Ordinary account
Yes. The attack uses only `unlock`/`take`/`sync`/`settle` plus a contract the attacker deploys itself. It needs no owner, fee controller, Circle/issuer or operator.

## (3) Victim outside attacker's pools
Yes. The loser is whoever holds native (`address(0)`) claims or liquidity in the PM: the last native withdrawer is short. No attacker token, hook or pool is involved.

## (4) Net value, all currencies
- Before gas, the attacker is up 1e12-1 wei per round. Native and face are the same balance, so nothing is counted twice, and the attacker holds no 6909 claims afterwards.
- After gas, the attacker is down. 76,679 gas (in-callback only) x 20 gwei (block 0x20a9c72 baseFeePerGas 0x4a817c800) = 1.534e15 wei per round, against a gain of 1e12. Break-even is about 0.013 gwei per gas. I did not measure a cheaper push design: reusing a pre-existing SELFDESTRUCT helper would remove the CREATE, but not the roughly 3 orders of magnitude.
- An honest user is left unable to withdraw the full amount. The shortfall is (1e12-1) wei (~1e-6 USDC) per round, paid for by about 1.5e-3 USDC of attacker gas.

## Network feature needed
Arc's native USDC is exposed twice: as 18-decimal native and as a 6-decimal ERC20 at `0x3600..0000` that floors over the same balance. A local model of that feature is enough to show the mechanism (forge). The live eth_call confirms that the real Arc behaves the same.

## RPC log (https://rpc.mainnet.arc.io, raw/)
- req0: `eth_getBlockByNumber latest` gave block 0x20a9c72, base fee 20 gwei, gas limit 30M.
- req1 and req2 carried empty code/data, because a `forge inspect` path error left the hex files empty. They returned `0x` and carry no information.
- req3: minimal state-override check, returned 42.
- req4: face semantics.
- req5: full round.
- No 429 was received.

## Commands
```
W=/home/user/v4-core/research/network-risk/cycles/049/verify-monad-compiled-ledger-dataflow-1
mkdir $W/tree && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt} $W/tree/ && ln -s /home/user/v4-core/lib $W/tree/lib
mkdir -p $W/tree/test && cp -r /home/user/v4-core/test/utils $W/tree/test/ && cp $W/harness/*.sol $W/tree/test/
cd $W/tree && forge test --match-contract 'ArcFaceVerify|ArcProbeLocal|ArcFaceSemanticsLocal' -vv
# live: request bodies built from `forge inspect <Contract> deployedBytecode`, saved as raw/req4.json and raw/req5.json
curl -s -H 'content-type: application/json' --data @$W/raw/req5.json https://rpc.mainnet.arc.io
```
`tree/out` and `tree/cache` deleted.
