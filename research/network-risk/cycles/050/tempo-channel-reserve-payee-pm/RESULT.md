# cycle 050 / tempo-channel-reserve-payee-pm: RESULT

No break of an invariant found. On Tempo mainnet (tempo/v1.19.2-c0c9372, T13 at the probed blocks, T14 not yet active), a TIP-20 channel-reserve payout to this checkout's PoolManager inside a sync/settle window credits exactly the payout, and the payer can never get that amount back through settle, close or withdraw. Over 33 live cases, both the attacker's net pathUSD+channel value and the PoolManager balance were exact.

## Provenance
The work directory did not exist at start, so there was no earlier draft and everything was built in this run. The cycle 049 harness (tempo-tip20-inflow-payout/harness/*.py, Driver.sol, Dump.t.sol) was read as an untrusted pattern only. No file or value from it was reused. The FaceToken model was re-implemented in harness/Driver.sol.

## Network facts (fetched this cycle, raw/probe0.txt)
- `web3_clientVersion` = `tempo/v1.19.2-c0c9372/x86_64-unknown-linux-gnu`. `eth_chainId` = 0x1079 (4217). The reserve precompile 0x4D50...0000 has code `0xef`.
- Block timestamps 1796213327-1796213400 (blocks 51872255-51872391) are below 1796742000, the T14 activation in chainspec/src/spec.rs:952-958. So T13 rules ran live and the T14 branches were read only.
- Source: tempoxyz/tempo commit c0c937211e0d48dff569c0855931b1645207ddd8. The cited files are kept under src/tempo-c0c937211e0d/ and the clone was deleted.

## Source reading (crates/precompiles/src/tip20_channel_reserve/mod.rs)
- open (168-280): the deposit is pulled from msg_sender into the reserve. The state starts at settled = 0 and deposit = D.
- settle (289-362): only the payee or a nonzero operator may call it (854-864). It requires settled < cumulative <= deposit and a valid voucher, pays delta = cumulative - settled to the payee, then sets settled = cumulative. So `settled` only ever increases and the total paid is at most the deposit.
- close (510-609): requires settled <= capture <= cumulative and capture <= deposit. It pays capture - settled to the payee, refunds deposit - capture to the payer, and deletes the state.
- withdraw (615-676): payer only, after a 900 s grace period. It refunds deposit - settled and deletes the state.
- In every terminal path, payouts plus refund equal the deposit. Nothing already paid to the payee is ever refunded.
- channel_reserve_transfer (tip20/mod.rs:999-1027) is a plain `_transfer` from the reserve to `to.target` for exactly `amount`.
- T14 branches (lines 164 and 368): `ensure_voucher_signer_active` calls `is_retired_root`, which is `spec.is_t14() && config_commitment != 0` (storage/thread_local.rs:406-408). It runs only in open and in a nonzero topUp, before any deposit is pulled, and it can only revert. It adds no payout or refund path, and settle, close and withdraw have no T14 gate. T15 is not scheduled on mainnet.
- Open context hash (evm/src/handler/config.rs:331-337): seeded for every transaction. A live eth_call `open` succeeded (case K), so the RPC simulation seeds it as well.

## Live differential (eth_call with state override, read-only)
Setup:
- This checkout's PoolManager runtime (forge `deployCodeTo`) is placed at 0x...c0050001, with 7e12 pathUSD representing honest claims.
- The attacker contract Driver (harness/Driver.sol) at 0x...c0050d01 is the channel payer and operator.
- Vouchers are signed by a local key (0x...c0de0050, address from `cast wallet address`) as authorizedSigner, using `cast wallet sign --no-hash`.
- The channel state is injected at reserve slot keccak(channelId . 0). It is packed as settled | deposit<<96 | closeRequestedAt<<192 | logical<<224, and getChannelState readback agreed with it.
- The reserve's pathUSD balance is raised by the deposit, at slot keccak(holder . 9).
- channelId and the EIP-712 digests were recomputed locally and match computeChannelId and getVoucherDigest from the precompile exactly.

Checker (harness/run.py `check`):
- E = attacker pathUSD + (deposit - settled). The check requires E_end - E_start <= 0 and equal to the expected value.
- The PoolManager's end balance must be at least its start balance (honest claims).
- Total credits must not exceed the attacker's irrecoverable outflow.
- D + PoolManager + reserve must be conserved.
- The end delta must be 0.

| case | sequence (inside unlock unless noted) | observed (a = 1e6, deposit 5a+3) |
|---|---|---|
| A | sync, reserve.settle(a), PM.settle, take; after unlock close(a,a) | credit a, refund deposit-a, net 0 |
| B | sync, settle(a), settle(a) again, settle(2a), PM.settle, take; then settle(2a), close(2a,2a) | duplicate settles revert AmountNotIncreasing (0x32d2c1a3); credit 2a; net 0 |
| C | sync, settle(2a), stale settle(a), PM.settle, take; close(a,a), close(2a,2a) | stale voucher reverts AmountNotIncreasing; close below settled reverts CaptureAmountInvalid (0xc91833a1); net 0 |
| D | sync, close(a,a) before any settle, PM.settle, take, settle(a), withdraw | after close, ChannelNotFound (0x1e07dd94); credit a; net 0 |
| E | close requested 1000 s earlier: sync, settle(a), PM.settle, take; withdraw, settle(2a), withdraw | refund deposit-a; second withdraw and later settle get ChannelNotFound; net 0 |
| F | close-ready: sync, settle(a), withdraw, settle(2a) inside the window | refund deposit-a; settle after withdraw reverts; credit a; net 0 |
| G | settle(a) before sync (donation) | credit 0; net -a (expected) |
| H | sync, close(cum 2a, capture a) | credit a, refund deposit-a, net 0 |
| I | voucher signed by a different key | InvalidSignature (0x8baa579f); credit 0 |
| J | sync, settle(a), requestClose, topUp(a), topUp(0), PM.settle, take, close | topUp goes to the reserve, not to the PoolManager; credit a; net 0 |
| K | real `open` (payee = PoolManager) via eth_call, no injection | succeeded; D -deposit, reserve +deposit, conserved |

Runs used a = 1, 1,000,000 and 123,456,789. That is 3 x 11 = 33 cases with 0 violations (results/live_a*.json).

Negative controls (same runner, same checker):
- FaceToken over-credit (the cycle 049 model, re-implemented: balanceOf = base*1e12), sequence sync / transfer(a) / settle / take: 4 violations, including INV1 attacker net +(1e12-1)*1e18 and INV2 PoolManager below its start (results/neg_face.json).
- StubReserve at scratch 0x...c0050e01 (planted fault: close refunds the full deposit after paying the payee), case A: 3 violations, including INV1 attacker net +a and credit a > irrecoverable outflow 0 (results/neg_stub.json).

## Candidates
None.

## Leads
None. Every payout into the PoolManager is bounded by the payer's prior deposit, and the refund is deposit - max(settled, capture).

## Residual
- The T14 rules were not run live, because the endpoint is still before 1796742000. They were read only: revert-only branches in open and topUp.
- The channel state was injected by state override, not created by a real open whose expiringNonceHash is known. A real open was exercised separately (case K).
- No check was made of whether eth_call on the RPC node uses the same EVM backend as block production.
- Receive-policy rejection on the payee side: the PoolManager never sets a receive policy, so this was not exercised.

## Commands
```
W=research/network-risk/cycles/050/tempo-channel-reserve-payee-pm; cd $W
mkdir tree && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt} tree/ && ln -s /home/user/v4-core/lib tree/lib
mkdir -p tree/test/utils tree/snapshots && cp -r /home/user/v4-core/test/utils/* tree/test/utils/ && cp harness/Driver.sol harness/Dump.t.sol tree/test/
(cd tree && forge test --mt test_dump -vv > ../results/dump.log)   # default profile: solc 0.8.26, via_ir, 44444444 runs, cancun
cd harness
for a in 1 1000000 123456789; do python3 -I run.py $PWD ../results/dump.log ../results/live_a$a.json --amount $a; done
python3 -I run.py $PWD ../results/dump.log ../results/neg_face.json --face
python3 -I run.py $PWD ../results/dump.log ../results/neg_stub.json --stub
```
- There are no random seeds. The signing key is fixed in run.py and expiringNonceHash = keccak("cycle050-expiring-nonce-hash").
- RPC methods used: web3_clientVersion, eth_chainId, eth_getCode, eth_getBlockByNumber, eth_call (with and without state override). None was refused.
- results/dump.log (which holds the compiled runtimes), tree/out and tree/cache were deleted after the runs. The commands above regenerate them.
