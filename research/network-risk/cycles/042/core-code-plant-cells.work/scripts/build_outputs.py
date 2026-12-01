"""Write core-code-plant-cells.research.json and MANIFEST.json from the logs of this work directory.
Usage: python3 scripts/build_outputs.py   (run from the work directory)"""
import json, os, re
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = os.path.dirname(W)
WREL = "research/network-risk/cycles/042/core-code-plant-cells.work"
BASE_FAIL = "TickMathTestTest.test_fuzz_getTickAtSqrtPrice_getSqrtPriceAtTick_relation(int24)"

def summ(tree, mode):
    d = json.load(open(f"{W}/logs/tree-{tree}.{mode}.summary"))
    return d["passed"], d["failed"], [n for n, _ in d["failing"]], dict(d["failing"])

def pin(line, tree, mutation, named_suite, named_test, note):
    out = {"line": line, "mutation": mutation, "testNamed": f"{named_suite}.{named_test}"}
    others = set(); detail = []
    for mode, key in (("isolate", "failedIsolate"), ("shared", "failedShared")):
        p, f, names, reasons = summ(tree, mode)
        direct = f"{named_suite}.{named_test}" in " ".join(names) or any(n.startswith(f"{named_suite}.{named_test}(") for n in names)
        via_setup = f"{named_suite}.setUp()" in names
        out[key] = bool(direct or via_setup)
        how = "its own assertions" if direct else (f"{named_suite}.setUp() reverting with {reasons[named_suite + '.setUp()'][:40].strip()}" if via_setup else "")
        detail.append(f"{'with --isolate' if mode == 'isolate' else 'without --isolate'}: {p} passed, {f} failed" + (f", the named test fails through {how}" if out[key] else ", the named test passes"))
        for n in names:
            if n != BASE_FAIL and not n.startswith(f"{named_suite}.{named_test}("): others.add(n)
    out["otherTestsFailed"] = sorted(others)
    out["note"] = note + " Whole suite, " + "; ".join(detail) + f". The baseline tree has 597 passed and 1 failed in both modes ({BASE_FAIL}), which is left out of otherTestsFailed."
    return out

# ---------------------------------------------------------------- cell 1
cell1_pins = [
    pin("src/PoolManager.sol:112", "m112", "the line `if (NonzeroDeltaCount.read() != 0) CurrencyNotSettled.selector.revertWith();` is deleted",
        "PoolManagerTest", "test_take_failsWithNoLiquidity",
        "No test in test/ names CurrencyNotSettled. With the check deleted every test still passes in both modes, so line 112 is unpinned and the intent oracle is silent on it."),
    pin("src/PoolManager.sol:113", "m113", "the line `Lock.lock();` is deleted",
        "SyncTest", "test_settle_withStartingBalance",
        "The line is pinned only when calls share a transaction. Under the CI flag nothing fails."),
    pin("src/PoolManager.sol:361", "m361", "the line `CurrencyReserves.resetCurrency();` in _settle is deleted",
        "SyncTest", "test_settle_twice_doesNotApplyDelta",
        "The named test passes with --isolate, so its own assertions do not see the removal. Without --isolate it fails only because setUp makes an ERC-20 settle and then a native settle with value in one transaction."),
]
a1e = open(f"{W}/logs/ex.A1Enum.len3.shared.log").read()
def a1sum(pat): return sum(int(x) for x in re.findall(pat, a1e))
A1E = {"seqs": a1sum(r'  sequences: (\d+)'), "ok": a1sum(r'top-level calls that completed: (\d+)'), "rev": a1sum(r'top-level calls that reverted: (\d+)'),
       "blocked": a1sum(r'honest native deposits that reverted \(blocked deposit\): (\d+)'), "other": a1sum(r'honest token deposits or claim withdrawals that reverted: (\d+)'),
       "xfer": a1sum(r'paid for by the other: (\d+)'), "loss": max(float(x) for x in re.findall(r'largest combined attacker loss of t0: ([0-9.]+)', a1e))}
assert "Suite result: ok. 4 passed; 0 failed" in a1e and A1E["other"] == 0
two1 = json.load(open(f"{W}/raw/a1/two_callers.json")); two2 = json.load(open(f"{W}/raw/a1/two_callers_pass2.json"))
found = {}
for r in two1 + two2:
    if r["found"]: found[r["chainId"]] = r["found"]
notfound = sorted({r["chainId"] for r in two1} - set(found))
tx_list = "; ".join(f"chain {c} transaction {f['tx']} in block {f['block']} (swap senders {f['senders'][0]} and {f['senders'][1]})" for c, f in sorted(found.items()))

cell1 = {
 "row": "unlock-close", "assumption": "A1", "value": "harmless",
 "pinTests": cell1_pins,
 "exercise": ("Private tree tree-ex: src/ unchanged, new files under test/cycle042/. A1SecondCaller.t.sol holds 21 hand-written scenarios, run with the repository's default compiler profile without --isolate (all external calls of one test share one transient storage) and again with --isolate; 21 of 21 pass in both modes. Two identical worlds are built, one attacked and one control. Each has an honest user with a 100e18 liquidity position in an ERC-20/ERC-20 pool and in a native/ERC-20 pool, 5 t0 of ERC-6909 claims and 3 native of claims, and two attacker contracts (first, second) with 1000 t0, 1000 t1 and 1000 native each. First caller actions: unlock and return; sync of an ERC-20 without settle; sync plus transfer without settle; settle; settleFor(second); take with and without repayment; mint; burn; clear; a reverted inner call around sync, transfer and settle; a nested unlock; a sync of its own token whose balanceOf it controls. Second caller actions after that, in the same transient storage: take, settle, settleFor, mint, burn of the honest user's claims and clear with no unlock; settle and take inside its own unlock; burn of first's and of the honest user's claims; a settle placed between the honest user's transfer and settle. The honest user then pays native value with and without sync(address(0)), deposits and withdraws an ERC-20, and at the end of every scenario removes both positions and burns all claims in both worlds. Transient storage carried across a transaction boundary is modelled by the missing --isolate flag: the first caller acts in one top-level call of the test and the second in a later one. forge does not carry transient storage from setUp into the test (a sync made in setUp reads back as address(0)), so every carried value is set inside the test."),
 "balances": ("Start of every scenario: first 1000 t0 and 1000 native, second the same, honest user 994.401826223949033740 t0 in the wallet plus its positions and claims, PoolManager 5.598173776050966260 t0, 1.196347552101932520 t1 and 3.598173776050966260 native. In every one of the 21 scenarios the honest user ends, after withdrawing everything, with 999.999999999999999999 t0 and 999.999999999999999999 native in the attacked world and the same in the control world (1 wei less of native in the two scenarios where it swapped), and the attacked PoolManager is left with the same dust as the control (1 wei t0, 2 wei t1, 1 wei native) plus whatever the attackers gave away. The two attackers together never hold more than 2000 t0, 2000 t1 and 2000 native. Scenario 05: first syncs t0 and transfers 2 t0 without settling and ends with 998 t0; second settles, is credited 2 t0, takes them and ends with 1002 t0; the PoolManager and the honest user are unchanged. Scenarios 07 and 11: first ends with 998 t0, second with 1000 t0, and the 2 t0 stay in the PoolManager as surplus (2.000000000000000001 t0 left after the honest withdrawal against 0.000000000000000001 in the control). Scenario 06: after a stale sync and an honest take of 1 t0, the second caller's settle reverts with Panic(0x11) at line 360 and nobody is credited. Scenarios 08, 09, 12 and 18: every unlock that ends with an open delta reverts with CurrencyNotSettled and all balances return to their values before the call; in 18 the honest user's 2 t0 are back in its wallet and the second caller holds 1000 t0. Scenario 01: with the manager locked after first's unlock, six guarded calls by second all revert with ManagerLocked. Scenario 15: a sync of the attacker's own token credits only that token (1e30 units of it) and cannot pay for a take of t0. Blocked deposit, recorded and not a freeze of withdrawals: in scenarios 03, 15 and 17 a native settle with value reverts with NonzeroNativeValue while another account's ERC-20 sync is still in transient storage. Any account lifts it with sync(address(0)), which needs no unlock and no permission; the depositor's own integration lifts it by calling sync(address(0)) before a native settle, as the comment at src/PoolManager.sol:348 advises; it also ends with the transaction. After the lift the honest swap of 1 native went through and the honest user ended equal to the control. Withdrawals are not affected by a stale sync: in scenarios 04 and 04b the honest user removed both positions and burned all claims while t0 or t1 was still synced."),
 "secondMethod": ("A1Enum.t.sol, an exhaustive enumeration that shares no code with the scenarios: its own two attacker contracts, its own honest user, raw calls. Alphabet of 39 top-level calls: 18 per attacker (sync of the token, sync of native, an unsynced transfer, unlock and return, settle with no value, settle with value, take of the token, take of native, pay and mint, burn own claims, pay and clear, settleFor the other attacker who then takes, a reverted inner call around sync, transfer and settle, seven guarded calls with no unlock, burn of the honest user's claims, a sync inside an unlock, a take left unpaid, a take by the other attacker left unpaid) and 3 honest calls (native deposit with settle and value and no sync, token deposit with sync, transfer and settle, claim withdrawal). All " + f"{A1E['seqs']:,}" + " orderings of length 3 were run in one transient storage (no --isolate, default profile). After every top-level call the lock slot and the nonzero delta count read 0. In every ordering no guarded call went through while locked, the two attackers together held at most their starting 200 native and 200 t0, and the honest user then withdrew everything and ended with exactly the wallet of the untouched world. " + f"{A1E['ok']:,}" + " calls completed and " + f"{A1E['rev']:,}" + " reverted. " + f"{A1E['blocked']}" + " honest native deposits reverted (the blocked deposit above); no honest token deposit and no claim withdrawal reverted. In " + f"{A1E['xfer']:,}" + " orderings one attacker ended above its start, always paid for by the other attacker; the largest combined attacker loss was " + f"{A1E['loss']:.0f}" + " t0."),
 "networkHalf": {
  "failsOn": sorted(found),
  "holdsOn": [],
  "grade": "A",
  "evidence": ("The feature the cell needs is a second caller in the transient storage of a first. Raw material: mined transactions in which the PoolManager emitted Swap events for two different senders (topic 2) inside one transaction, found with eth_getLogs, listed in core-code-plant-cells.work/results/two_callers.json and two_callers_pass2.json, receipts under raw/a1/: " + tx_list + ". A mined transaction is grade A on the review's scale; the receipts came from one endpoint each and were not rebuilt against the receipts roots. No such transaction was found in the scanned window on chains " + ", ".join(str(c) for c in notfound) + " (Base refused with HTTP 429, BNB Smart Chain with a log range limit, X Layer and Soneium with HTTP 400 on some ranges, HyperEVM with a rate limit), so they are in neither list; two callers in one transaction need only a contract that calls the PoolManager for two accounts and no property of the network. The stronger form, transient storage that survives a transaction boundary, was not tested on any network in this cycle because the execution oracle is closed, so holdsOn is empty. The local exercise covers both forms, since forge without --isolate carries transient storage from one top-level call to the next."),
 },
}

# ---------------------------------------------------------------- cell 2
cell2_pins = [
    pin("src/PoolManager.sol:360", "m360u", "the subtraction is wrapped in unchecked: `unchecked { paid = reservesNow - reservesBefore; }`",
        "SyncTest", "test_settle_payOnBehalf",
        "No test settles after the balance fell, so the checked form of the subtraction is unpinned."),
    pin("src/PoolManager.sol:360", "m360i", "the subtraction is inverted: `paid = reservesBefore - reservesNow;`",
        "SyncTest", "test_settle_payOnBehalf", "The direction of the subtraction is pinned in both modes."),
    pin("src/PoolManager.sol:358", "m358", "`uint256 reservesBefore = 0;` replaces the read of the synced reserves",
        "SyncTest", "test_settle_balanceInPool_shouldNotApplyDelta", "Pinned in both modes."),
    pin("src/PoolManager.sol:359", "m359", "`uint256 reservesNow = CurrencyReserves.getSyncedReserves();` replaces the balance read",
        "SyncTest", "test_settle_balanceInPool_shouldNotApplyDelta", "Pinned in both modes."),
    pin("src/PoolManager.sol:285-286", "m285", "sync stores 0: `uint256 balance = 0;` replaces `currency.balanceOfSelf()`",
        "SyncTest", "test_sync_balanceIsNonzero", "Pinned in both modes."),
]

def enum_stats(path):
    t = open(path).read(); out = {}
    for su in re.split(r'\nRan \d+ tests? for ', t)[1:]:
        name = su.split('\n')[0].split(':')[-1]
        g = lambda pat: [int(x) for x in re.findall(pat, su)]
        out[name] = {"completed": sum(g(r'sequences whose unlock completed: (\d+)')), "reverted": sum(g(r'sequences whose unlock reverted: (\d+)')),
                     "gainers": sum(g(r'ended with more native value: (\d+)')), "maxGain": max(g(r'largest attacker gain \(wei\): (\d+)') or [0]),
                     "honestShort": sum(g(r'honest full withdrawal reverted: (\d+)')), "ok": "Suite result: ok" in su}
    return out
e4 = enum_stats(f"{W}/logs/ex.A3Enum.len4.shared.log")
def enum5():
    tot = {}
    for p in range(16):
        f = f"{W}/logs/ex.A3Enum.len5.p{p}.log"
        if not os.path.exists(f) or "Suite result" not in open(f).read(): return None
        st = enum_stats(f)
        if set(st) != {"A3EnumSameUnit", "A3EnumTrunc"} or not all(v["ok"] for v in st.values()): return None
        for k, v in st.items():
            t = tot.setdefault(k, {"completed": 0, "reverted": 0, "gainers": 0, "maxGain": 0, "honestShort": 0, "ok": True})
            for q in ("completed", "reverted", "gainers", "honestShort"): t[q] += v[q]
            t["maxGain"] = max(t["maxGain"], v["maxGain"])
    return tot
e5 = enum5()
def es(d, k): return f"{d[k]['completed']:,} completed, {d[k]['gainers']} with a gain, largest gain {d[k]['maxGain']} wei, {d[k]['honestShort']} after which the honest full withdrawal reverted"
len5_txt = (" Length 5, default profile, 1,048,576 sequences per face, for the two faces through which funds can enter and leave, split over 16 forge runs by first symbol: unit-equal (" + es(e5, "A3EnumSameUnit") + "); truncating with forced sends (" + es(e5, "A3EnumTrunc") + "), each gain below one face unit." if e5 else " A length 5 run for two faces was started and had not finished when this file was written; it is not part of the result.")

cell2 = {
 "row": "settle-subtraction", "assumption": "A3", "value": "harmless",
 "pinTests": cell2_pins,
 "exercise": ("Private tree tree-ex: src/ unchanged. A3NativeFace.t.sol runs 15 scenarios against four faces of the native asset plus one world with no native asset, 63 tests, default compiler profile, 63 of 63 pass without --isolate and with it. Faces, each built to match what the network units report: (1) src/test/NativeERC20.sol unchanged, same unit, transfer takes no value and runs no recipient code (Celo's CELO token); (2) ScaledNativeFace, balanceOf is the native balance divided by 1e12 and rounded down, transfer moves amount times 1e12 wei, takes no value and runs no recipient code (Arc's USDC face 0x3600...00); (3) ValueNativeFace, transfer is payable, returns false unless msg.value equals the amount and then forwards it in a 5,000 gas call that runs the recipient (Polygon's 0x1010); (4) the deployed LegacyERC20ETH bytecode of OP Mainnet and Zora, 3,671 bytes, placed with vm.etch, whose keccak equals the code hash proven on both chains: balanceOf is the native balance and every transfer reverts; (5) a world where no account holds native balance (Tempo). Each world has an attacked copy and a control copy. The honest user holds a 100e18 liquidity position in a native/X pool, 3.000000999999999999 native of claims under id 0 and, where the face accepts deposits, a position in a face/X pool and 2 native worth of claims under the face id. The attacker is one unlock-callback contract with 1000 native. Orderings: sync(face) then settle or settleFor with value; payment through the face then a native take; native settle then sync(face) and settle; sync(face), native take, settle; sync(face), take through the face, settle; native take then refill through the face; sync(face), forced native send by a contract that selfdestructs, settle; sync(face), sync(address(0)), native settle, sync(face), settle; mint and burn across the two ids; burn of the honest user's claims; a stale sync(face) before an honest native deposit; a residue-crossing loop on the truncating face; a pool whose two currencies are address(0) and the face; a second ERC-20 face over the same balance. Tool note: forge 1.5.1 does not roll back vm.deal when the calling frame reverts (DealProbe.t.sol), so src/test/NativeERC20.sol leaves balance moves behind after a reverted unlock; the tests undo a reverted unlock with a state snapshot, which is what a revert does on a chain."),
 "balances": ("Unit-equal face (Celo shape). Start: attacker 1000 native, PoolManager 6.196348552101932519 native, honest user 993.803651447898067481 native in the wallet, 3.000000999999999999 claims of id 0 and 2 claims of the face id. sync(face) then settle with 1 native of value reverts with NonzeroNativeValue (line 356). sync(face), native take of 1, settle reverts with Panic(0x11) at line 360, also when the take goes to a third address. sync(face), forced 1 native, settle: credited exactly 1 native under the face id; the attacker takes it back through the face and ends with 1000 native, PoolManager 6.196348552101932519. Native take of 1, refill of 1 through the face, settle: credited 0, the native debt is paid again, attacker ends with 999 native and the PoolManager with 7.196348552101932519, a loss of 1 native to the attacker. In all 15 scenarios the attacker ends with at most 1000 native in wallet plus claims, and the honest user withdraws everything and ends with 999.999999999999999998 native, equal to the control. "
               "Truncating face (Arc shape). Start: PoolManager 6.196348776050966259 native, of which 776,050,966,259 wei sit below one face unit. sync(face), forced 223,949,033,741 wei, settle: 1 face unit credited, taken through the face as 1e12 wei, attacker gain 776,050,966,259 wei. Each further round (native settle that brings the residue to 1e12 minus 1, sync(face), 1 wei forced, settle, native take of the same amount, face take of 1 unit) gains 999,999,999,999 wei and used 86,974 gas measured around the call. After six rounds the attacker held 1000.000005776050966254 native, the PoolManager 6.196343000000000005, and the honest user's full withdrawal reverted; it withdrew everything except 5,776,050,966,254 wei of id 0 claims, which stayed unpaid. The gain per sync and settle pair is at most one face unit minus 1 wei, 0.000000999999999999 of the native asset. On Arc the base fee was 20 gwei in each of 21 consecutive blocks (eth_feeHistory, results/arc_face_probe_summary.json), so one round costs about 1.74e15 wei of gas, 1,739 times the largest gain; the rounding cannot be repeated at a profit while the base fee is above about 0.0115 gwei. In the client source at tag v0.8.6 the absolute floor of the mainnet base fee is 1 wei (crates/execution-config/src/chainspec.rs:336-342) and the working minimum is read from the ProtocolConfig contract (crates/execution-config/src/protocol_config.rs:109-117), so the 20 gwei level is a configured value that governance can change; the on-chain value was not read. An account willing to pay about 1,739 times in gas what it takes can leave native claims short by that dust; this is recorded under the pre-registered rounding rule and is not counted as a gain. With no forced send the truncating face gave no gain in any ordering. "
               "Value face (Polygon shape) and legacy face (OP Mainnet and Zora shape). Start: PoolManager 3.598174776050966259 native, honest user 996.401825223949033741 in the wallet and 3.000000999999999999 claims of id 0. Nothing can be paid into the PoolManager through either face and a take of a nonzero amount through either reverts. sync(face), forced 1 native, settle: the attacker holds 1 native worth of claims under the face id that no route pays out (take through the face reverts, take through address(0) leaves an open delta and reverts with CurrencyNotSettled); attacker wallet 999 native, PoolManager 4.598174776050966259. The honest user withdraws everything and ends with 999.999999999999999999 native, equal to the control. "
               "No native asset (Tempo shape): a native take of 1 wei reverts with NativeTransferFailed, native claims cannot be minted without payment, the native side of a pool cannot be funded, and the honest user withdraws 999,999,999,999 of 1e12 units of each token with 1 unit of rounding left in the PoolManager. "
               "Users who deposited through one face can take through that face. A claim of id 0 is not payable through the face and the reverse: the unlock reverts and the claim stays."),
 "secondMethod": ("Two parts, neither shares code with the scenarios. Part one, A3Enum.t.sol: its own driver, honest user and faces (the unit-equal face is again src/test/NativeERC20.sol, the legacy face is the proven bytecode). Inside one unlock the attacker runs every sequence over a 16 symbol alphabet (sync face, sync native, settle with no value, settle with two amounts of value, face transfer of 2 units, native take of two amounts, face take, mint and burn under both ids, forced send of 1 wei and of one unit minus 1 wei, settleFor with value), each step a raw call whose failure is skipped, then pays its debts and takes or mints its credits; afterwards the honest user withdraws everything. Length 4, default profile, no --isolate, 65,536 sequences per face: unit-equal (" + es(e4, "A3EnumSameUnit") + "); value-attached (" + es(e4, "A3EnumAttach") + "); legacy bytecode (" + es(e4, "A3EnumLegacy") + "); truncating without forced sends (" + es(e4, "A3EnumTruncNoForce") + "); truncating with forced sends (" + es(e4, "A3EnumTrunc") + "), each gain below one face unit." + len5_txt + " Part two, A3WindowFuzz.t.sol: 20,000 fuzz runs per face on the unit-equal and the truncating face, with random amounts and all 24 orders of face inflow, forced inflow, native take and face take between sync(face) and settle, after an optional native settle. Every run kept native conserved between attacker and PoolManager; a gain occurred only on the truncating face, only with a forced inflow, never above the residue that sat below one face unit at the sync; settle reverted only in runs where something had left the PoolManager."),
 "networkHalf": {
  "failsOn": [42220, 137, 5042, 4217, 10, 7777777],
  "holdsOn": [196, 56, 43114],
  "grade": "C",
  "evidence": ("Celo 42220, grade A, from op-stack-custom-gas.research.json: the CELO token 0x471EcE3750Da237f93B8E339c536989b8978a438 answers balanceOf with the native balance and moves it through precompile 0xfd with no value and no recipient code; a mined face transfer to the PoolManager raised its proven native balance by the logged amount. Polygon 137, grade A, from established-l1.research.json: 0x0000000000000000000000000000000000001010 mirrors the proven native balance; its transfer needs msg.value equal to the amount and forwards it in a 5,000 gas call, so it returns false for the PoolManager as sender and reverts for it as recipient. Arc 5042, grade A, from stablecoin-l1.research.json: the USDC face 0x3600000000000000000000000000000000000000 reports the proven native balance divided by 1e12 and rounded down, a mined face transfer of 67.237852 USDC raised the PoolManager's native balance by the same amount, and a selfdestruct pays any wei amount to the PoolManager (client source b1179556 and state override calls). Own check on Arc: face answer equal to floor(native / 1e12) at five blocks (results/arc_face_probe_summary.json), the SELFDESTRUCT override in crates/evm/src/opcode.rs at commit b1179556 keeps the payout to the beneficiary. Tempo 4217, grade C, from stablecoin-l1.research.json: no native asset, the PoolManager balance field is 0 by account proof, value is rejected by every transaction type at commit c0c93721. OP Mainnet 10 and Zora 7777777, answered by this unit because no network unit had them: LegacyERC20ETH at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 has 3,671 bytes of code with code hash 0x0947f7bbeb5659a3b6e9a2045605fee6c606c66cb27eacfcf9ec3c2a4d426c51 by account proof walked from the state root of blocks 160252311 and 54704781, whose header hashes were rebuilt; balanceOf(PoolManager) equals the proven native balance on both (251.259304924042922716 and 0.152717750287870012 ETH), grade A; the proven bytecode run in forge reverts on every transfer with and without value, grade B; eth_call from the PoolManager address returns the revert string LegacyERC20ETH: transfer is disabled for amounts 0 and 1, grade D. The same address has no code on the other 19 networks (results/legacy_face_scan.json, grade D). Holds: X Layer 196 grade C, BNB Smart Chain 56 grade B, Avalanche 43114 grade C, from the network units. The grade given is the lowest among the networks where the assumption fails. The other 12 networks (1, 8453, 130, 480, 57073, 1868, 42161, 4663, 99901, 143, 4326, 999) were not examined with raw material in this cycle beyond the legacy address scan; cycles 35 and 37 recorded no face on them from RPC answers. A face of a shape other than the four exercised here, on one of those 12, would not be covered by this cell value."),
 },
}

research = {
 "unit": "core-code-plant-cells",
 "profiles": [],
 "findings": [],
 "cleared": [
  {"chainIds": sorted(found), "lens": "L2",
   "check": "Cell unlock-close under A1: with src/PoolManager.sol:112, :113 and :361 as written, can a second caller that acts in the transient storage a first caller left take funds the PoolManager holds for others, or leave them unable to withdraw",
   "result": "Harmless. 21 scenarios and " + f"{A1E['seqs']:,}" + " enumerated orderings of top-level calls in one transient storage: the two attackers together never held more than their starting 2000 t0, 2000 t1 and 2000 native (200 and 200 in the enumeration), and the honest user withdrew its positions and claims and ended with the wallet of the control world every time (999.999999999999999999 t0 and native after starting from 1000 and leaving rounding dust). What a first caller can leave behind is one synced currency with its reserves; the lock slot and the nonzero delta count read 0 after every completed or reverted unlock. A stale ERC-20 sync makes a later native settle with value revert with NonzeroNativeValue (" + str(A1E['blocked']) + " of the honest native deposits in the enumeration); any account lifts that with sync(address(0)) and withdrawals are not affected. A stale sync followed by another account's transfer gives the next settler that account's tokens and nobody else's.",
   "source": f"{WREL}/logs/ex.A1.shared.log, {WREL}/logs/ex.A1Enum.len3.shared.log"},
  {"chainIds": [42220], "lens": "L3",
   "check": "Cell settle-subtraction under A3 on Celo: one native balance reached as address(0) and as the CELO token, same unit, face transfer with no value and no recipient code",
   "result": "Harmless. With src/test/NativeERC20.sol as the face, in 15 scenarios, 65,536 enumerated sequences of length 4 and 20,000 fuzzed windows the attacker never ended with more than its starting 1000 native in wallet plus claims; sync(face) then settle with value reverted with NonzeroNativeValue, a fall of the balance between sync(face) and settle reverted with Panic(0x11) at line 360, a forced 1 native was credited as 1 native under the face id and no more, and the honest user withdrew everything through the face it had deposited through and ended with 999.999999999999999998 native, equal to the control.",
   "source": f"{WREL}/logs/ex.A3.shared.log, {WREL}/logs/ex.A3Enum.len4.shared.log, {WREL}/logs/ex.A3WindowFuzz.shared.log"},
  {"chainIds": [137, 10, 7777777], "lens": "L3",
   "check": "Cell settle-subtraction under A3 on Polygon, OP Mainnet and Zora: a face that mirrors the native balance and through which the PoolManager can neither be paid nor pay out",
   "result": "Harmless. With a model of Polygon's 0x1010 and with the proven LegacyERC20ETH bytecode, every payment into the PoolManager through the face reverted and every nonzero take through it reverted. A forced 1 native while the face was synced gave the attacker 1 native worth of claims under the face id that no route pays out: attacker wallet 999 native, PoolManager up from 3.598174776050966259 to 4.598174776050966259 native. The honest user ended with 999.999999999999999999 native, equal to the control. 65,536 enumerated sequences per face: no gain, no failed honest withdrawal.",
   "source": f"{WREL}/logs/ex.A3.shared.log, {WREL}/logs/ex.A3Enum.len4.shared.log, {WREL}/results/legacy_face_proof_summary.json"},
  {"chainIds": [5042], "lens": "L3",
   "check": "Cell settle-subtraction under A3 on Arc: the USDC face reports the native balance divided by 1e12 and rounded down, and native value can be forced into the PoolManager in any wei amount",
   "result": "Harmless under the pre-registered rounding rule, with a recorded dust loss. One sync and settle pair on the face credits one face unit when a forced inflow carries the balance across a multiple of 1e12 wei, so the settler gains the residue that sat below the boundary: at most 999,999,999,999 wei, 0.000000999999999999 USDC. Measured: 776,050,966,259 wei in the first round and 999,999,999,999 wei in each of five more, 86,974 gas per round; after six rounds the attacker held 1000.000005776050966254 native and the honest user was left with 5,776,050,966,254 wei of id 0 claims that the PoolManager could not pay. At the 20 gwei base fee read on Arc a round costs about 1.74e15 wei, 1,739 times the gain, so it cannot be repeated at a profit. Without a forced inflow no ordering gave any gain. No double credit of one inflow under two ids was found in 15 scenarios, 131,072 enumerated sequences and 20,000 fuzzed windows.",
   "source": f"{WREL}/logs/ex.A3.shared.log, {WREL}/logs/ex.A3Enum.len4.shared.log, {WREL}/results/arc_face_probe_summary.json"},
  {"chainIds": [4217], "lens": "L3",
   "check": "Cell settle-subtraction under A3 on Tempo: no native asset, so no account holds native balance and no call carries value",
   "result": "Harmless. In a world where every native balance is 0 a native take of 1 wei reverted with NativeTransferFailed, native claims could not be minted without payment, the native side of a pool could not be funded, attacker token balances stayed at 1e12 units each, and the honest user withdrew 999,999,999,999 of its 1e12 units of each token, the missing unit being pool rounding left in the PoolManager.",
   "source": f"{WREL}/logs/ex.A3.shared.log"},
 ],
 "leads": [],
 "cells": [cell1, cell2],
}
json.dump(research, open(f"{C}/core-code-plant-cells.research.json", "w"), indent=1)

T = WREL
manifest = {
 "unit": "core-code-plant-cells", "cycle": 42,
 "tools": {"forge": "1.5.1-stable b0a9dd9", "solc": "0.8.26", "python": "3"},
 "trees": {
  "tree-base": "untouched copy of src/, test/, foundry.toml, remappings.txt with lib linked; baseline",
  "tree-ex": "src/ unchanged; new files under test/cycle042/ only (Actor.sol, World.sol, Faces.sol, LegacyFaceCode.sol, A1SecondCaller.t.sol, A1Enum.t.sol, A3NativeFace.t.sol, A3Enum.t.sol, A3WindowFuzz.t.sol, DealProbe.t.sol)",
  **{f"tree-{k}": f"{v['line']}: {v['mutation']}. diff against the repository file: {v['diff'].strip()}" for k, v in json.load(open(f"{W}/mutants.json")).items()},
 },
 "results": [
  {"result": "preregistration copy with pinTest and localExercise fields", "command": "written by hand before any forge run", "output": f"{T}/prereg.json"},
  {"result": "mutant trees", "command": f"python3 {T}/mk_mutants.py", "output": f"{T}/mutants.json and {T}/tree-m*/"},
  {"result": "baseline with --isolate: 597 passed, 1 failed", "command": f"forge test --root {T}/tree-base --isolate", "output": f"{T}/logs/base.isolate.log"},
  {"result": "baseline without --isolate and every mutant in both modes", "command": f"{T}/run_all_mutants.sh (per tree: forge test --root <tree> [--isolate] --json, then python3 summarize.py)", "output": f"{T}/logs/tree-*.isolate.summary and {T}/logs/tree-*.shared.summary"},
  {"result": "A1 scenarios, 21 of 21 pass without --isolate", "command": f"forge test --root {T}/tree-ex --match-path 'test/cycle042/A1SecondCaller*' -vv", "output": f"{T}/logs/ex.A1.shared.log"},
  {"result": "A1 scenarios, 21 of 21 pass with --isolate", "command": f"forge test --root {T}/tree-ex --isolate --match-path 'test/cycle042/A1SecondCaller*' -vv", "output": f"{T}/logs/ex.A1.isolate.log"},
  {"result": "A1 enumeration, 59,319 orderings of length 3", "command": f"ENUM_LEN=3 forge test --root {T}/tree-ex --no-block-gas-limit --gas-limit 18446744073709551615 --match-path 'test/cycle042/A1Enum*' -vv", "output": f"{T}/logs/ex.A1Enum.len3.shared.log"},
  {"result": "A3 scenarios, 63 of 63 pass without --isolate", "command": f"forge test --root {T}/tree-ex --match-path 'test/cycle042/A3NativeFace*' -vv", "output": f"{T}/logs/ex.A3.shared.log"},
  {"result": "A3 scenarios, 63 of 63 pass with --isolate", "command": f"forge test --root {T}/tree-ex --isolate --match-path 'test/cycle042/A3NativeFace*' -vv", "output": f"{T}/logs/ex.A3.isolate.log"},
  {"result": "A3 enumeration, length 4, five faces, 327,680 sequences", "command": f"ENUM_LEN=4 forge test --root {T}/tree-ex --no-block-gas-limit --gas-limit 18446744073709551615 --match-path 'test/cycle042/A3Enum*' -vv", "output": f"{T}/logs/ex.A3Enum.len4.shared.log"},
  {"result": "A3 enumeration, length 5, unit-equal and truncating face, 16 runs" + ("" if e5 else " (not finished when the outputs were written)"), "command": f"for p in 0..15: ENUM_LEN=5 ENUM_PREFIX=$p forge test --root {T}/tree-ex --no-block-gas-limit --gas-limit 18446744073709551615 --match-path 'test/cycle042/A3Enum*' --match-contract 'A3EnumSameUnit|A3EnumTrunc$' -vv", "output": f"{T}/logs/ex.A3Enum.len5.p0.log to p15.log"},
  {"result": "A3 window fuzz, 20,000 runs per face", "command": f"FOUNDRY_FUZZ_RUNS=20000 forge test --root {T}/tree-ex --match-path 'test/cycle042/A3WindowFuzz*' -vv", "output": f"{T}/logs/ex.A3WindowFuzz.shared.log"},
  {"result": "forge does not roll back vm.deal inside a reverted call", "command": f"forge test --root {T}/tree-ex --match-path 'test/cycle042/DealProbe*' -vv", "output": f"{T}/logs/ex.DealProbe.log"},
  {"result": "the batches above", "command": f"{T}/run_final.sh, {T}/run_final2.sh (its length 5 step was stopped) and {T}/run_final3.sh", "output": f"{T}/logs/run_final.log, {T}/logs/run_final2.log, {T}/logs/run_final3.log"},
  {"result": "A1 network half: mined transactions with two swap senders", "command": f"python3 -I {T}/scripts/a1_two_callers.py research/network-risk/state/networks.json {T}/raw/a1 ; python3 -I {T}/scripts/a1_two_callers_pass2.py research/network-risk/state/networks.json {T}/raw/a1/two_callers.json {T}/raw/a1", "output": f"{T}/results/two_callers.json, {T}/results/two_callers_pass2.json, raw answers in {T}/raw/a1/ (ignored by .gitignore)"},
  {"result": "A3 network half, Arc: face answer against native balance at five blocks, fee history", "command": f"python3 -I {T}/scripts/arc_face_probe.py {T}/raw/a3/arc_face_probe.json", "output": f"{T}/results/arc_face_probe_summary.json, raw answers in {T}/raw/a3/arc_face_probe.json"},
  {"result": "A3 network half, Arc client source at tag v0.8.6 (commit b11795567992a7bf51e7f538ae37e7f19d076e13 for opcode.rs)", "command": "curl -s https://raw.githubusercontent.com/circlefin/arc-node/v0.8.6/<path> for Cargo.toml, crates/evm/src/evm.rs, crates/evm/src/opcode.rs, crates/evm/src/handler.rs, crates/precompiles/src/lib.rs, crates/precompiles/src/native_coin_authority.rs, crates/precompiles/src/native_coin_control.rs, crates/execution-config/src/{lib,chainspec,gas_fee,defaults}.rs; curl -s https://raw.githubusercontent.com/circlefin/arc-node/b11795567992a7bf51e7f538ae37e7f19d076e13/crates/execution-config/src/protocol_config.rs and .../crates/evm/src/opcode.rs", "output": f"{T}/raw/a3/arc-node/ (ignored by .gitignore as raw downloads)"},
  {"result": "A3 network half, OP Mainnet and Zora: account proofs of the PoolManager and of LegacyERC20ETH, face answer, transfer calls", "command": f"python3 -I {T}/scripts/legacy_face_proof.py research/network-risk/state/networks.json {T}/raw/a3", "output": f"{T}/results/legacy_face_proof_summary.json, raw answers in {T}/raw/a3/legacy_10.json and legacy_7777777.json"},
  {"result": "A3 network half: code at the LegacyERC20ETH address on all 21 networks", "command": f"python3 -I {T}/scripts/legacy_face_scan.py research/network-risk/state/networks.json {T}/raw/a3/legacy_face_scan.json", "output": f"{T}/results/legacy_face_scan.json"},
  {"result": "A3 network half, Tempo and first Arc reads", "command": "curl -s -X POST <rpc> with eth_getBalance, eth_call, eth_gasPrice, web3_clientVersion (see the unit's transcript); superseded by stablecoin-l1.research.json", "output": "not stored"},
  {"result": "the two output files", "command": f"python3 {T}/scripts/build_outputs.py", "output": "research/network-risk/cycles/042/core-code-plant-cells.research.json and this file"},
  {"result": "validation", "command": "python3 research/network-risk/tools/validate.py research research/network-risk/cycles/042/core-code-plant-cells.research.json", "output": "OK"},
 ],
 "notes": [
  "forge 1.5.1 does not roll back vm.deal when the calling frame reverts. src/test/NativeERC20.sol moves balances with vm.deal, so after a reverted unlock its balance moves stay. A3NativeFace.t.sol, A3Enum.t.sol and A3WindowFuzz.t.sol undo reverted unlocks with vm.snapshotState and vm.revertToState. A verifier that uses NativeERC20 without this will see gains that do not exist on a chain.",
  "solc 0.8.26 with via_ir and optimizer_runs 44444444 stopped with an internal compiler error (Assembly exception for bytecode) on an earlier version of A3WindowFuzz.t.sol that built a permutation in memory; the file now reads the permutation from a constant table. Nothing in src/ is involved.",
  "Two length 5 runs of A3Enum that kept more than a million sequences in 16 test functions were stopped unfinished, one with the debug profile and one with the default profile after 55 minutes: forge slows down as one test function accumulates snapshots. No result of them is used. The length 5 result comes from run_final3.sh, which fixes the first symbol through ENUM_PREFIX and runs forge 16 times.",
  "The exercises were first run under FOUNDRY_PROFILE=debug with --out out-debug --cache-path cache-debug inside tree-ex for speed; every number in the research file comes from the default profile runs listed above.",
 ],
}
json.dump(manifest, open(f"{W}/MANIFEST.json", "w"), indent=1)
print("written", len(json.dumps(research)), "bytes; len5 included:", bool(e5))
