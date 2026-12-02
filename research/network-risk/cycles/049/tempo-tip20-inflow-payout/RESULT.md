# cycle 049 / tempo-tip20-inflow-payout — RESULT

No break of an invariant was found: on Tempo mainnet (tempo/v1.19.2-c0c9372, hardfork T13 at the probed blocks) every
TIP-20 pathUSD inflow and payout path reachable by an ordinary account through this checkout's PoolManager credited
exactly the attacker's outflow and moved exactly the debited amount out of the PoolManager.

## Provenance of this run
The work directory did not exist at start (no earlier draft); everything here was built in this run. Nothing from other
units was kept; cycle 047 files (engine-map/engines.json, lifecycle-probe/harness/partb.py, codes.json,
verify-precompile-sweep-1/harness) were read only as an address book / pattern; no code or values were reused.

## Network facts fetched this cycle
- `web3_clientVersion` on https://rpc.mainnet.tempo.xyz = `tempo/v1.19.2-c0c9372/x86_64-unknown-linux-gnu` (raw/web3_clientVersion.json).
- Source: `git clone --depth 1 --branch tempo/v1.19.2 https://github.com/tempoxyz/tempo` -> commit c0c937211e0d48dff569c0855931b1645207ddd8;
  cited files kept under src/excerpts-tempo-c0c937211e0d/ (clone deleted).
- Latest block timestamp 1796163529 (block 51779608; raw/latest_block.txt). chainspec/src/spec.rs mainnet schedule: T13 at 1793718000,
  T14 at 1796742000, T15 never (`!is_t15_active_at_timestamp(u64::MAX)`). So T13 rules apply: T6 receive policies ON, T7/T8 rewards OFF, T12 channel-reserve path ON, T15 zone-deposit forwarding OFF.
- pathUSD balances mapping is storage slot 9 of 0x20c0...0000 (raw/findslot.txt: keccak(holder,9) equals balanceOf).
- AddressRegistry `data` mapping: slot 0, bytes4 key right-aligned, master in the low 20 bytes (raw/vslot.txt, verified by resolveRecipient).

## Source reading (tempo c0c9372, crates/precompiles/src/tip20/mod.rs unless stated)
- transfer / transferFrom / transferWithMemo / transferFromWithMemo (869-944, 1046-1068): return true only after
  `validate_transfer` (1245-1269) and either `_transfer(from,to,amount)` (1390-1426: debit `from` by amount, credit
  `to.target` by amount; a self-transfer nets zero in both the pre-T8 and post-T8 branches) or, when a TIP-1028 receive
  policy blocks, `validate_inbound_or_block` (1434-1474): `_transfer(from, GUARD, amount)` + a receipt, then `Ok(true)`
  with the addressed `to` NOT credited. In every true-returning branch the sender loses exactly `amount`.
- Virtual (TIP-1022) recipient: credit goes to the registered master (Recipient::resolve 1659-1672); registration
  needs the master itself to call registerVirtualMaster with PoW, so the PoolManager can never be a master.
- Zone deposit forwarding (TIP-1094, resolve_transfer 1679-1695, deposit_virtual 1073-1116): gated on T15, inactive.
- Rewards (rewards.rs): distributeReward and setRewardRecipient are no-ops from T7 (34-41, 138-147); update_rewards no-op
  from T8 (84-88); claimRewards credits only msg_sender (202-249). Nothing credits balanceOf(PoolManager) unless the
  PoolManager calls, and it never does.
- Fee debit/credit (1525-1609): only the fee payer (signer/sponsor) and TIP_FEE_MANAGER; the PoolManager cannot be a fee payer.
- system_transfer_from (965-987): only implicit-approval precompiles, pulling from their own msg.sender; the PoolManager never calls them.
- channel_reserve_transfer (999-1027) / tip20_channel_reserve settle, close, withdraw: payouts from a channel deposit the
  payer funded earlier, `settled` is monotonic and withdraw refunds `deposit - settled` only; a payee=PoolManager
  payment inside a sync/settle window is the attacker's own earlier payment and cannot be reclaimed.
- burnAt / burnBlocked / burnBlockedReceipt / mint / pause / policy admin: issuer, role or policy-admin only -> dropped.
- ReceivePolicyGuard.claim (receive_policy_guard/mod.rs 100-130): one claim per receipt (balance zeroed), authority =
  originator (mode Originator), receiver, or third party.

## Live differential (eth_call with state override, read-only)
This checkout's PoolManager runtime (constructed by forge `deployCodeTo` at 0x...c0049001 so the NoDelegateCall
immutable matches) + harness/Driver.sol (Driver at 0x...c0049d01, Exec helpers at ...c0049e01/e02) against the real
pathUSD precompile; Driver's pathUSD balance set to 1e15 by storage override of slot keccak(D,9). Checker: harness/run.py `check()`.

| # | scenario (inside one unlock) | observed (a = 1e6) | verdict |
|---|---|---|---|
| 1 | sync, transfer(PM,a), settle, take(D,paid) | credit a, D drop a, PM +a then -a, delta 0 | exact |
| 2 | same with transferWithMemo | same | exact |
| 3 | same with approve+transferFrom | same | exact |
| 4 | take(token, PoolManager, a) after sync, then settle | PM balance unchanged, re-credit 0 | attacker loses a (donation), no gain |
| 5 | take to R1 whose receive policy rejects all senders, recovery=originator | PM -a, R1 +0, guard +a; receipt (originator=PM) found = a; claim by D and by R1 both fail | debit exact; funds stuck (see lead) |
| 6 | same with recovery=receiver | PM -a, guard +a | debit exact |
| 7 | blocked D->R2 transfer, then inside sync..settle R2 claims the receipt rerouted to PM | credit a = PM rise = D's earlier outflow; 2nd claim fails; originator D's claim fails; D net 0 | exact, no reclaim |
| 8 | setRewardRecipient(PM), distributeReward(a), claimRewards, setRewardRecipient(D), claimRewards between sync and settle | all 5 calls succeed (flags 31) as no-ops; PM and D balances unchanged; credit 0 | exact |
| 9 | self-transfer D->D between sync and settle | credit 0 | exact |
| 10 | take to a contract with no policy | PM -a, recipient +a | exact |
| 11 | take to virtual address (master R1, registration simulated by override) | PM -a, master +a, virtual 0 | exact |
| 12 | inflow via virtual address whose master is the PM (simulated) | credit a = D drop | exact |

Amounts a = 1, 1,000,000, 999,999,999,999: 3 x 12 = 36 cases, 0 violations (results/live_pathusd_a*.json, blocks 51780336, 51780353, 51780370).

Negative controls (same script, same checker):
- Face model (harness/Driver.sol `FaceToken`, balanceOf = base*1e12, at scratch 0x...c0049f01): scenarios 1 and 3 report credit 1e18 for an outflow argument of 1e6 (over-credit a*(1e12-1)) and a PoolManager balance drop 1e30 vs debit 1e18; 6 violations reported (scenario 2 reverts because the face model has no transferWithMemo). results/neg_face.json.
- Perturbed expected value (`--perturb`, expected credit a+1 in scenario 1): 1 violation reported. results/neg_perturb.json.

## Lead
- Receive-policy diversion of a take() to an unclaimable receipt. src/PoolManager.sol:291-296 (take) with
  src/types/Currency.sol:55-86 accepts `true`; Tempo T6+ `validate_inbound_or_block` (tip20/mod.rs:1434-1474) moves
  `amount` from the PoolManager to the ReceivePolicyGuard and records a receipt whose authority, in the default
  Originator recovery mode, is the originator = PoolManager (receive_policy_guard/mod.rs:191-208, 100-108). The
  PoolManager has no code path to call guard.claim, so the funds are permanently unclaimable (observed live, scenario 5:
  receipt balance 1e6, claims by D and by R1 rejected). A standard ERC-20 transfer would credit `to` or revert.
  The PoolManager's own accounting stays exact (debit == balance drop), so invariants 1 and 2 hold; invariant 3 is at
  risk only if someone other than the recipient can make the recipient's receive policy reject the PoolManager. The
  policy is set by the account itself (tip403_registry/mod.rs:504-531); a sender policy id it references can be changed
  only by that policy's admin (policy-admin action, outside the threat model). Next step: enumerate whether any
  ordinary-account action other than the receiver's own setReceivePolicy or a policy-admin modifyPolicy* can flip
  `check_receive_policy(token, PoolManager, receiver)` from allow to reject; if none, drop.

## Residual (not covered read-only)
- Channel-reserve settle/close paying payee = PoolManager inside a sync/settle window: source-read only (needs a payer
  ECDSA voucher; not exercised live).
- T14 (activates 1796742000) and T15 rules were not exercised; zone-deposit forwarding (T15) was read only.
- Virtual-address registration was simulated by storage override (no master registered on chain in the last 90,000 blocks, raw/masterlogs.json).
- Whether eth_call on the RPC node uses the same EVM/JIT backend as block production was not checked.

## Commands
```
cd research/network-risk/cycles/049/tempo-tip20-inflow-payout
mkdir tree && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt} tree/ && ln -s /home/user/v4-core/lib tree/lib
mkdir -p tree/test/utils tree/snapshots && cp -r /home/user/v4-core/test/utils/* tree/test/utils/
cp harness/Driver.sol harness/Dump.t.sol tree/test/
(cd tree && forge test --mt test_dump -vv > ../results/dump.log)     # default profile (solc 0.8.26, via_ir, 44444444 runs, cancun)
cd harness
python3 -I findslot.py $PWD 0x33620f62c5b9b2086dd6b62f4a297a9f30347029
python3 -I vslot.py $PWD
for a in 1 1000000 999999999999; do python3 -I run.py $PWD ../results/dump.log ../results/live_pathusd_a$a.json --amount $a; done
python3 -I run.py $PWD ../results/dump.log ../results/neg_face.json --face
python3 -I run.py $PWD ../results/dump.log ../results/neg_perturb.json --perturb
```
No seeds (deterministic). Methods sent: web3_clientVersion, eth_blockNumber, eth_getBlockByNumber, eth_getStorageAt,
eth_getLogs, eth_call (state override); none refused. results/dump.log (contains compiled runtimes) and tree/out, tree/cache were deleted after the runs; the commands regenerate them.
