"""Assemble research/network-risk/cycles/043/arbitrum-family.research.json from the files in raw/.
Run: python3 -I scripts/write_research.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
def L(n): return json.load(open(os.path.join(W, "raw", n)))
def n(x): return f"{int(x):,}"
C = (42161, 4663, 99901); NAME = {42161: "Arbitrum One", 4663: "Robinhood Chain", 99901: "Elysium"}
an = {c: L(f"anchor_{c}.json") for c in C}; st = {c: L(f"state_{c}.json") for c in C}; bf = {c: L(f"basefee_{c}.json") for c in C}
pr = {c: L(f"probe_{c}.json") for c in C}; wr = {c: L(f"wrapped_{c}.json") for c in C}; gen = L("genesis_cover_99901.json"); rep = L("replay_abi.json")
ps = L("precompile_selectors.json"); inbox = L("inbox.json"); codes = L("codes.json")
NITRO = "https://github.com/OffchainLabs/nitro/blob/dfab1dea5c8d2c5089eb26d22ad6239bb78cfa5d/"
GETH = "https://github.com/OffchainLabs/go-ethereum/blob/f1c5f02b29e7c499232ecbd17bc0e32801f8181c/"
IFACE = "https://github.com/OffchainLabs/nitro-precompile-interfaces/tree/7e88c8cc53c2e96201a23c638f1536557b9cb68b"
WD = "research/network-risk/cycles/043/arbitrum-family.work/"
NATIVE = {42161: "ETH", 4663: "ETH", 99901: "the native asset of HyperEVM (HYPE)"}
for c in C:  # consistency checks before any sentence is written
    assert an[c]["wasmModuleRoot"] == "0xc10cd7ec6acaf1c441a3f6bd0900ad20f15855ba775a96f1939118cbc629dc97"
    assert an[c]["assertion"]["equalsLatestConfirmed"] and an[c]["l2"]["sendRootEqualsAssertion"] and an[c]["rollupChainId"] == c
    assert st[c]["arbosState"]["arbosVersion"] == 61 and st[c]["block"]["arbosVersionInMixHash"] == 61
    assert st[c]["arbosState"]["nativeTokenEnabledFromTime"] == 0 and st[c]["arbosState"]["nativeTokenOwnersSize"] == 0
    assert not any(r["followsNativeBalance"] for r in pr[c]["balanceOfScan"])
    assert pr[c]["selfdestructToPoolManager"]["changeWei"] == str(10**18) and pr[c]["plainCallOf1WeiToPoolManagerSucceeded"] is False
    assert int(pr[c]["ArbInfo.getBalance(PoolManager)"], 16) == int(pr[c]["poolManagerBalanceWei"])
    assert int(pr[c]["ArbSys.arbOSVersion()"], 16) == 55 + 61
    for a_ in ["0x%040x" % i for i in list(range(0x64, 0x6a)) + list(range(0x6b, 0x75)) + [0xff, 0xa4b05]]:
        v = st[c]["accounts"][a_]; assert v["exists"] and (v["code"] == "0xfe" or (c == 42161 and a_.endswith("65"))), (c, a_)
    assert not st[c]["accounts"]["0x%040x" % 0x6a]["exists"]
    assert not st[c]["accounts"]["0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"]["exists"]
assert an[42161]["slotProof"]["slot104EqualsWasmModuleRoot"] and an[42161]["slotProof"]["slot116EqualsLatestConfirmed"]
assert an[4663]["slotProof"]["slot104EqualsWasmModuleRoot"] and an[4663]["slotProof"]["slot116EqualsLatestConfirmed"] and an[99901]["slotProof"] is None
assert gen["allAccountsEnumerated"] and len(gen["accountsProven"]) == 20
assert rep["erc20SelectorsInBinaryAbis"] == [] and rep["sourceSelectorsMissingFromBinary"] == [] and rep["binarySelectorsNotInSource"] == [] and not ps["erc20SelectorHits"]
def fee(c):
    a = bf[c]["anchoredWindow"]; p = bf[c]["l2PricingByProof"]; rc = bf[c]["receiptsAnchoredBlockEndpointOnly"]
    l1 = [r["gasUsedForL1"] for r in rc if r["type"] != "0x6a"] if isinstance(rc, list) else []
    return {"headers": f"{a['from']} to {a['to']}, 64 headers, every hash recomputed, chained by parentHash to block {a['to']} whose hash the newest confirmed assertion names",
            "secondsSpannedBy64Headers": a["secondsSpanned"], "minWei": a["minWei"], "medianWei": a["medianWei"], "maxWei": a["maxWei"], "atAnchorWei": a["atTopWei"],
            "cost58000GasWei": 58000 * a["atTopWei"], "cost94000GasWei": 94000 * a["atTopWei"],
            "cost58000GasRangeWei": [a["cost58000GasWei"]["atMin"], a["cost58000GasWei"]["atMax"]], "cost94000GasRangeWei": [a["cost94000GasWei"]["atMin"], a["cost94000GasWei"]["atMax"]],
            "below1e12Wei": {"58000": 58000 * a["minWei"] < 10**12, "94000": 94000 * a["minWei"] < 10**12},
            "minimumBaseFeeWeiByStorageProof": {"block": p["block"], "blockTiedToRollup": p["tiedToRollup"], "minBaseFeeWei": p["minBaseFeeWei"],
                                                "cost58000GasWei": p["cost58000GasAtMinBaseFeeWei"], "cost94000GasWei": p["cost94000GasAtMinBaseFeeWei"]},
            "newest64HeadersGradeD": {k: bf[c]["recentWindowEndpointOnly"][k] for k in ("from", "to", "minWei", "medianWei", "maxWei")},
            "feeHistory1024GradeD": {k: bf[c]["feeHistory1024EndpointOnly"][k] for k in ("oldestBlock", "minWei", "medianWei", "maxWei")},
            "l1GasUnitsAddedPerTransactionInAnchoredBlockGradeD": l1}
def feetext(c):
    f = fee(c); u = "wei" if c != 99901 else "wei of HYPE"
    s = (f"Base fee in the 64 headers {f['headers'].split(',')[0]}: lowest {n(f['minWei'])} wei, median {n(f['medianWei'])} wei, highest {n(f['maxWei'])} wei, and {n(f['atAnchorWei'])} wei at block {bf[c]['anchoredWindow']['to']}. "
         f"At {n(f['atAnchorWei'])} wei, 58,000 gas costs {n(f['cost58000GasWei'])} {u} and 94,000 gas costs {n(f['cost94000GasWei'])} {u}. "
         f"The floor stored in the ArbOS pricing state is {n(f['minimumBaseFeeWeiByStorageProof']['minBaseFeeWei'])} wei, read by storage proof at block {f['minimumBaseFeeWeiByStorageProof']['block']}. The chain owner can change that value; while it stands, 58,000 gas costs at least {n(f['minimumBaseFeeWeiByStorageProof']['cost58000GasWei'])} wei and 94,000 gas at least {n(f['minimumBaseFeeWeiByStorageProof']['cost94000GasWei'])} wei. Both are above 1e12 wei.")
    l1 = f["l1GasUnitsAddedPerTransactionInAnchoredBlockGradeD"]
    if l1 and max(l1) > 0: s += f" A transaction also pays for its calldata on the parent chain as extra gas units at the same price: the receipts of the anchored block show {', '.join(n(x) for x in l1[:4])} such units (field gasUsedForL1, grade D)."
    elif l1: s += " The receipts of the anchored block show 0 gas units charged for parent chain data (field gasUsedForL1, grade D)."
    return s
SEARCHED = ("Searched: the ArbOS precompile table of nitro at tag consensus-v61 (precompiles/precompile.go, 18 addresses: 0x64 to 0x69, 0x6b to 0x74, 0xff and 0xa4b05), the 191 methods of their interfaces at the pinned commit, "
            "the Ethereum precompile sets the fork installs (0x01 to 0x11 and 0x100, core/vm/contracts.go), the fixed ArbOS accounts (state at 0xA4B05FFF...FFFF, filtered transaction state at 0xA4B05000...0001, L1 pricer pool at 0xA4B00000...00f6), "
            "the EIP-2935 history contract that ArbOS 40 installs, every native balance write in arbos/, precompiles/ and the fork's core/")
def tie(c):
    a = an[c]
    if c == 42161: return (f"Tie to Ethereum: finalized block {a['parent']['number']} (hash {a['parent']['hash']}, recomputed from its fields, same hash from ethereum-rpc.publicnode.com and eth.drpc.org). "
        f"Rollup {a['rollup']} answers chainId 42161. Slots 104 and 116 of the rollup, walked by storage proof from that block's state root, hold wasmModuleRoot {a['wasmModuleRoot']} and latestConfirmed {a['latestConfirmed']}. "
        f"The AssertionCreated log at Ethereum block {a['assertion']['logBlock']} hashes to that value when recomputed from its fields and names L2 block hash {a['l2']['hash']}, which is block {a['l2']['number']}; three endpoints serve that block and its header hash was recomputed. The log came from one endpoint, and the recomputed assertion hash is what binds it to the proven slot.")
    if c == 4663: return (f"Tie to Ethereum: the same finalized block {a['parent']['number']}. Rollup {a['rollup']} answers chainId 4663; slots 104 and 116 by storage proof hold wasmModuleRoot {a['wasmModuleRoot']} and latestConfirmed {a['latestConfirmed']}. "
        f"The AssertionCreated log at Ethereum block {a['assertion']['logBlock']} hashes to that value and names L2 block {a['l2']['number']} (hash {a['l2']['hash']}, recomputed). The header of that block carries ArbOS version 61 in its mixHash. "
        f"The public endpoint keeps state for about 100 blocks, so account and storage proofs were walked at block {st[c]['block']['number']} against a header that only the endpoint vouches for.")
    return (f"Tie to HyperEVM: block {a['parent']['number']} (hash {a['parent']['hash']}, same from rpc.hyperliquid.xyz and hyperliquid.drpc.org). HyperEVM headers carry a zero state root and neither endpoint serves eth_getProof, so the rollup was read by eth_call only. "
        f"Rollup {a['rollup']} answers chainId 99901, wasmModuleRoot {a['wasmModuleRoot']} and latestConfirmed {a['latestConfirmed']}. The AssertionCreated log at HyperEVM block {a['assertion']['logBlock']} hashes to that value and names L2 block {a['l2']['number']} (hash {a['l2']['hash']}, recomputed). Account and storage proofs were walked from that block's state root.")
def evidence(c):
    s = st[c]; a = s["accounts"]; pmv = a[PM[c]]
    e = (SEARCHED + ". Source read at: OffchainLabs/nitro tag consensus-v61, commit dfab1dea5c8d2c5089eb26d22ad6239bb78cfa5d; its go-ethereum submodule at f1c5f02b29e7c499232ecbd17bc0e32801f8181c; nitro-precompile-interfaces at 7e88c8cc53c2e96201a23c638f1536557b9cb68b. "
         "The Dockerfile of nitro master at ccc5c828d9ea22f161efc784bac4d4a6559b7e59 maps consensus-v61 to module root 0xc10cd7ec6acaf1c441a3f6bd0900ad20f15855ba775a96f1939118cbc629dc97, the value the rollup holds. I did not recompute the module root from the machine. "
         f"The replay.wasm of the consensus-v61 release (sha256 {rep['sha256']}) embeds 17 ABI arrays with {rep['functionSelectorsInBinary']} distinct function selectors, equal as sets to the 17 non-empty interfaces in source; none is balanceOf, transfer, transferFrom, approve or totalSupply. "
         + tie(c) + " "
         f"Proven at L2 block {s['block']['number']}: ArbOS version 61 in the header mixHash and in slot 0 of the ArbOS state; nativeTokenEnabledFromTime 0 and 0 native token owners, so ArbNativeTokenManager at 0x73 mints for nobody; "
         + ("code hash keccak(0xfe) at 0x64, 0x66 to 0x69, 0x6b to 0x74, 0xff and 0xa4b05, and at 0x65 a 442 byte contract left from before Nitro whose dispatcher compares two selectors, getCode 0x7e105ce2 and getBalance 0xf8b2cb4f; " if c == 42161 else "code hash keccak(0xfe) at 0x64 to 0x69, 0x6b to 0x74, 0xff and 0xa4b05; ")
         + f"no account at 0x6a and none at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000; empty code at 0x01 to 0x11 and 0x100 where an account exists; the 133 byte EIP-2935 contract at 0x0000F90827F1C53a10cb7A02335B175320002935 with no BALANCE opcode; "
         f"the PoolManager with {n(pmv['balanceWei'])} wei, nonce {pmv['nonce']}, code hash {pmv['codeHash']} and {pmv['codeLen']} bytes of code. ")
    if c == 99901: e += f"Genesis: the 20 accounts of block 0 (state root {gen['block0']['stateRoot']}) were enumerated by proof: every non-empty child of the 6 branch nodes on the proven paths leads to one of 18 accounts with code 0xfe, the ArbOS state account or the EIP-2935 contract. Block 0 comes from the endpoint only. "
    if c == 42161: e += "Genesis: Arbitrum One's Nitro state was imported from the earlier chain with every account it had, so it cannot be enumerated; the endpoint serves no state for block 0. "
    if c == 4663: e += "Genesis: block 0 carries ArbOS version 51 in its mixHash; the endpoint serves no state for it, so the genesis accounts were not enumerated. "
    e += (f"Grade D parts, read-only calls at block {pr[c]['block']['number']}: balanceOf(PoolManager) at {len(pr[c]['balanceOfScan'])} addresses with the PoolManager's balance overridden to 1 wei and to 123,456,789,000,000,000,987,654,321 wei gave the same answer both times at every address "
          f"({sum(1 for r in pr[c]['balanceOfScan'] if r['withBalance1Wei'].startswith('revert'))} revert, the rest return empty data, the identity or hash of the input, or an own ledger value); ArbSys.arbOSVersion() returns 116, which is 55 plus 61; ArbInfo.getBalance(PoolManager) equals eth_getBalance; "
          "mintNativeToken(1) from an ordinary address reverts. The bridge of the rollup reverts on nativeToken(), which is how the kind of bridge that holds the parent chain's native asset answers. "
          "Not fetched: the commit b72783f that the public nodes of 42161 and 4663 report as their build is on no public ref and raw.githubusercontent.com answers 404 for it; codeload.github.com and the GitHub API returned 403 through this session's proxy, so source came over git. "
          + ("Elysium's node reports nitro/vlocal+unknown-unknown and names no commit." if c == 99901 else ""))
    return e.strip()
def unit_text(c):
    p = pr[c]["selfdestructToPoolManager"]
    return (f"No face exists. The native asset is {NATIVE[c]} in wei with 18 decimals; msg.value and BALANCE use the same unit. In a read-only call at block {pr[c]['block']['number']} a contract holding 1e18 wei that runs SELFDESTRUCT raised BALANCE(PoolManager) from "
            f"{n(p['poolManagerBalanceBeforeWei'])} to {n(p['poolManagerBalanceAfterWei'])} wei, a change of exactly 1e18. The PoolManager held {n(st[c]['accounts'][PM[c]]['balanceWei'])} wei at block {st[c]['block']['number']} by account proof. "
            "ArbInfo at 0x65 returns the same balance in wei under getBalance(address), selector 0xf8b2cb4f; it has no balanceOf and no transfer, a balanceOf call to it reverts, and it is no currency.")
TRANSFER = ("Not applicable: no client-defined address moves native balance on behalf of another account. In source, native value moves as the value of a call, a create or a transaction, or by SELFDESTRUCT, debited from the contract that executes it. "
            "ArbOS writes native balances in these places only: the gas debit and refund of the transaction sender; fee mints to the network fee account, the infrastructure fee account and the L1 pricer pool; payouts from the L1 pricer pool; "
            "a deposit from the parent chain, minted to its sender and moved to its destination; a retryable ticket, minted to its sender and moved to the network fee account, the fee refund address, a per-ticket escrow address and later the beneficiary; "
            "ArbSys burning the value a caller sent with withdrawEth or sendTxToL1; ArbWasm passing the value a caller sent to the network fee account with the remainder back to that caller; ArbNativeTokenManager minting to or burning from its own caller when the caller is a native token owner. "
            "None of these debits an account that did not send the transaction, attach the value or call the precompile itself. The PoolManager cannot be debited through any of them: its only calls to other addresses are balanceOf, transfer, hook selectors and a value call with empty calldata, and every ArbOS precompile reverts on calldata shorter than 4 bytes and on an unknown selector (precompiles/precompile.go, Precompile.Call); the wrappers at 0x70, 0xff and 0x74 return an error to a caller that is not a chain owner, when debug mode is off, and to a caller that is not a filterer.")
def force(c):
    ib = inbox[str(c)]
    return ("Yes, two ways. (1) Inside the attacker's own transaction: a contract that runs SELFDESTRUCT with the PoolManager as beneficiary credits its whole balance with no call into the PoolManager, so it can sit between sync and settle. "
            "Read in the fork at core/vm/instructions.go lines 949 to 986 (EIP-6780 form; a Stylus program reverts on it) and shown at +1e18 wei in a state override call on this chain's node. "
            f"(2) From the parent chain, in a separate transaction: a retryable ticket names a fee refund address and a call value refund address, and ArbOS credits them by a direct balance write with no call (arbos/tx_processor.go lines 312 to 314 and 694, arbos/retryables/retryable.go line 173). "
            f"The Inbox {ib['inbox']} on chain {ib['parentChainId']} answers allowListEnabled() 0 and paused() 0 and its implementation code compares the selector of unsafeCreateRetryableTicket (grade D). These credits land in the submit transaction, in the end hook of the retry transaction or in a block start transaction, never inside a transaction the attacker's contract is running, except that a beneficiary that calls ArbRetryableTx.cancel receives the escrow itself. "
            "A plain call of 1 wei with empty calldata to the PoolManager fails; settle with value outside unlock reverts with 0x54e3ca0d. Fee credits go to fixed accounts set by the chain owner. A deposit from the parent chain reaches only the depositor's own address or its alias, by the Inbox source at the nitro-contracts commit the tag pins (4341b132cfbdcc980ead03765ca5224ff6cb5d97, src/bridge/Inbox.sol lines 202 to 214); the deployed Inbox was checked for selectors only.")
per = []
for c in C:
    per.append({"chainId": c, "fails": False, "face": "", "unit": unit_text(c), "transferRequires": TRANSFER, "canForceNativeIn": force(c), "grade": "C", "baseFee": fee(c), "evidence": evidence(c)})
def deltas(c):
    d = [{"delta": "ArbOS 61 installs 18 stateful precompiles at 0x64 to 0x69, 0x6b to 0x74, 0xff and 0xa4b05, each holding the one byte code 0xfe so that Solidity callers see code there. They are called with calldata, value and caller, and can read and write state. "
                   "Their 191 methods (182 distinct selectors) contain no balanceOf, transfer, transferFrom, approve or totalSupply. A precompile whose minimum ArbOS version is above the chain's version answers like an address with no code; at version 61 that case does not arise.",
          "source": NITRO + "precompiles/precompile.go#L515-L700", "relevance": "low"},
         {"delta": "ArbInfo at 0x65 returns any account's native balance in wei under getBalance(address). The selector is 0xf8b2cb4f, the PoolManager never sends it, and the precompile has no transfer method. It is a second way to read the native balance and no way to move it."
                   + (" On Arbitrum One the account at 0x65 also stores 442 bytes of Solidity code from before Nitro with the same two selectors; the precompile table answers first, so that code does not run." if c == 42161 else ""),
          "source": NITRO + "precompiles/ArbInfo.go#L19-L24", "relevance": "low"},
         {"delta": "ArbNativeTokenManager at 0x73 lets an account on the native token owner list mint native balance to itself and burn its own. The list is managed by the chain owner. "
                   f"On {NAME[c]} nativeTokenEnabledFromTime is 0 and the list has 0 members by storage proof at block {st[c]['block']['number']}, so nobody can mint. It writes only the caller's balance and has no balanceOf.",
          "source": NITRO + "precompiles/ArbNativeTokenManager.go#L29-L57", "relevance": "low"},
         {"delta": "A retryable ticket created on the parent chain credits its fee refund address and its call value refund address on this chain by a direct balance write with no call into the recipient. An ordinary account on the parent chain chooses both addresses. "
                   "The credit is its own transaction and cannot fall between a sync and a settle of another transaction.",
          "source": NITRO + "arbos/tx_processor.go#L239-L345", "relevance": "low"},
         {"delta": "SELFDESTRUCT follows EIP-6780 and still moves the whole balance of the executing contract to the beneficiary with no call into it. This is the same as on Ethereum and is the one way to raise the PoolManager's native balance in the middle of a transaction.",
          "source": GETH + "core/vm/instructions.go#L949-L986", "relevance": "low"},
         {"delta": f"The wrapped native token the PositionManager names is {wr[c]['wrappedNative']}, a proxy whose implementation is {wr[c]['codes'][1]['address']}. Its balanceOf(PoolManager) did not move when the PoolManager's native balance was overridden to two values, and its own account holds {n(wr[c]['codes'][0]['nativeBalanceWei'])} wei. It keeps its own ledger and is no face."
                   + (" The implementation contains one 0x31 byte, at offset 8,242 of 8,588 inside the trailing metadata, and no executed BALANCE." if c == 42161 else " Neither code contains a BALANCE or SELFBALANCE opcode in a linear disassembly."),
          "source": WD + f"raw/wrapped_{c}.json", "relevance": "none"}]
    if c == 4663:
        s = st[c]["arbosState"]
        d.append({"delta": f"Seen while reading the ArbOS state and outside this brief: transaction filtering is switched on (transactionFilteringEnabledFromTime {s['transactionFilteringEnabledFromTime']}, {s['transactionFilterersSize']} filterer, filtered funds recipient {s['filteredFundsRecipient']}) by storage proof at block {st[c]['block']['number']}, a header only the endpoint vouches for. "
                  "A deposit or retryable ticket whose hash the filterer has listed pays its funds to that recipient. The filterer is an account the chain owner appoints. On Arbitrum One and Elysium the same slots read 0.",
                  "source": NITRO + "arbos/tx_processor.go#L213-L270", "relevance": "low"})
    return d
def summary(c):
    return (f"A3 holds on {NAME[c]}. ArbOS 61 defines no address whose balanceOf(PoolManager) follows the PoolManager's native balance: none of the 18 ArbOS precompiles has a balanceOf or transfer method, the Ethereum precompiles are pure functions, and no account exists at the OP Stack LegacyERC20ETH address. "
            f"The native asset is {NATIVE[c]} in wei with 18 decimals. An ordinary account can raise the PoolManager's native balance with SELFDESTRUCT inside its own transaction, and with the refund addresses of a retryable ticket from the parent chain in a separate transaction; a plain value call fails. "
            + feetext(c))
profiles = [{"chainId": c, "lens": "L3", "summary": summary(c), "deltas": deltas(c)} for c in C]
a42, a46, a99 = an[42161], an[4663], an[99901]
cleared = [
 {"chainIds": list(C), "lens": "L3", "check": "Does any ArbOS precompile or Ethereum precompile of the consensus-v61 machine expose balanceOf, transfer, transferFrom, approve or totalSupply?",
  "result": f"C. The table in precompiles/precompile.go registers 18 addresses. Their interfaces at the pinned commit, compiled locally with solc 0.8.26, have 191 methods and 182 distinct selectors; none equals 0x70a08231, 0xa9059cbb, 0x23b872dd, 0x095ea7b3 or 0x18160ddd. The one method that reads a native balance is ArbInfo.getBalance(address), 0xf8b2cb4f. "
            f"Second reading from the shipped binary: replay.wasm of the consensus-v61 release (sha256 {rep['sha256']}, {n(rep['bytes'])} bytes) embeds 17 ABI arrays whose selector sets equal the 17 non-empty interfaces, with nothing missing and nothing extra. "
            "The fork installs the Ethereum sets of Osaka from ArbOS 50 on: 0x01 to 0x11 and 0x100, each a function of its input bytes. The link from the tag to module root 0xc10cd7ec...dc97 is the Dockerfile line on nitro master and the release name; I did not recompute the root.",
  "source": NITRO + "precompiles/precompile.go; " + IFACE + "; " + GETH + "core/vm/contracts.go; " + WD + "raw/precompile_selectors.json; " + WD + "raw/replay_abi.json"},
 {"chainIds": list(C), "lens": "L3", "check": "Which machine and which ArbOS version do the three rollups name, and is that tied to the parent chain?",
  "result": f"A for 42161 and 4663, D for the parent side of 99901. At Ethereum finalized block {a42['parent']['number']} (hash {a42['parent']['hash']}) storage proofs of slot 104 of rollups {a42['rollup']} and {a46['rollup']} give wasmModuleRoot 0xc10cd7ec6acaf1c441a3f6bd0900ad20f15855ba775a96f1939118cbc629dc97, and slot 116 gives latestConfirmed {a42['latestConfirmed']} and {a46['latestConfirmed']}. "
            f"The AssertionCreated logs hash to those values and name L2 blocks {a42['l2']['number']} and {a46['l2']['number']}, whose headers carry ArbOS version 61 in the mixHash and the send root of the assertion in extraData. "
            f"Rollup {a99['rollup']} on HyperEVM gives the same module root and names L2 block {a99['l2']['number']} with ArbOS version 61, by eth_call at block {a99['parent']['number']}; HyperEVM serves no proofs.",
  "source": WD + "raw/anchor_42161.json; " + WD + "raw/anchor_4663.json; " + WD + "raw/anchor_99901.json (scripts/anchor.py)"},
 {"chainIds": list(C), "lens": "L3", "check": "What code sits at the precompile slots, the ArbOS accounts and the addresses other chain families use for a native face?",
  "result": f"A for 42161 at block {st[42161]['block']['number']}; for 99901 at block {st[99901]['block']['number']} the walk is the same and the block's tie to HyperEVM is an eth_call; D for the header of 4663 at block {st[4663]['block']['number']}. Account proofs walked with this unit's own trie code: the one byte 0xfe at every registered ArbOS precompile address, except 0x65 on Arbitrum One, which holds 442 bytes with the selectors getCode and getBalance only; no account at 0x6a; "
            "empty code at the ArbOS state account, the filtered transaction state account and the L1 pricer pool; no account at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000; empty code where an account exists at 0x4200000000000000000000000000000000000006, 0x1010 and 0x800a; "
            "the 133 byte EIP-2935 contract with code hash 0xceef1f6ad6c0cb7eb8fb15678abf11da3ce0d3a7c7106aa900c5930e556a43ff on all three chains, with no BALANCE and no balanceOf selector. "
            f"The PoolManager holds {n(st[42161]['accounts'][PM[42161]]['balanceWei'])} wei on Arbitrum One, {n(st[4663]['accounts'][PM[4663]]['balanceWei'])} wei on Robinhood Chain and {n(st[99901]['accounts'][PM[99901]]['balanceWei'])} wei on Elysium at those blocks.",
  "source": WD + "raw/state_42161.json; " + WD + "raw/state_4663.json; " + WD + "raw/state_99901.json; " + WD + "raw/codes.json (scripts/state_proofs.py, scripts/codes.py)"},
 {"chainIds": [99901], "lens": "L3", "check": "Does the genesis state of Elysium contain an account other than the ArbOS ones?",
  "result": f"C. Block 0 (hash {gen['block0']['hash']}, recomputed; state root {gen['block0']['stateRoot']}; ArbOS version 61 in the mixHash) comes from the endpoint only. From that root, proofs for 46 candidate addresses cover the whole account trie: each non-empty child of the 6 branch nodes on the proven paths leads to one of 20 proven accounts. "
            "They are 18 accounts with code 0xfe (0x64 to 0x69, 0x6b to 0x74, 0xff, 0xa4b05), the ArbOS state account with nonce 1 and no code, and the EIP-2935 contract. No other account exists at genesis, so no genesis allocation holds a face. The same enumeration is impossible for Arbitrum One, whose Nitro state was imported whole, and for Robinhood Chain, whose endpoint serves no state at block 0.",
  "source": WD + "raw/genesis_cover_99901.json (scripts/genesis_cover.py)"},
 {"chainIds": list(C), "lens": "L3", "check": "Can any code path of the client lower the PoolManager's native balance without the PoolManager sending value?",
  "result": "C. Every native balance write outside ordinary call value was listed by search over arbos/, precompiles/ and execution/ of nitro and over core/ and consensus/ of the fork. Debits fall on the transaction sender (gas), a retryable escrow address, the L1 pricer pool, the network fee account (refunds), the precompile's own account for value a caller just sent (ArbSys, ArbWasm), the caller of burnNativeToken, and a contract that runs SELFDESTRUCT. "
            "None takes an address argument for the debited account. The DAO refund and beacon withdrawal writes of upstream geth are present in the fork and are not reached on an Arbitrum chain; I did not trace that last statement beyond the chain rules.",
  "source": NITRO + "arbos/util/transfer.go#L27-L82; " + NITRO + "arbos/tx_processor.go; " + NITRO + "arbos/retryables/retryable.go#L160-L176; " + GETH + "core/state_transition.go"},
 {"chainIds": list(C), "lens": "L3", "check": "Can an ordinary account raise the native balance of the PoolManager, which has no payable function outside unlock?",
  "result": "C for the source, D for the calls. SELFDESTRUCT with the PoolManager as beneficiary adds the executing contract's balance with no call into the PoolManager: +1,000,000,000,000,000,000 wei in a state override call on each chain. A plain call of 1 wei with empty calldata fails on each chain and settle with value outside unlock reverts with 0x54e3ca0d. "
            "From the parent chain, the fee refund address and the call value refund address of a retryable ticket are credited by balance write in a separate transaction. Who held what: the attacker's helper contract held 1e18 wei before and 0 after, the PoolManager held 1e18 wei more after, and no other account changed. This is a donation by the attacker; what the PoolManager does with a rise between sync and settle is the code unit's question.",
  "source": WD + "raw/probe_42161.json; " + WD + "raw/probe_4663.json; " + WD + "raw/probe_99901.json; " + WD + "raw/inbox.json; " + GETH + "core/vm/instructions.go#L949-L986"},
 {"chainIds": list(C), "lens": "L3", "check": "Does one round of 58,000 to 94,000 gas cost less than 1e12 wei at the base fee in the headers?",
  "result": f"A for the header windows of 42161 and 4663, whose top block the confirmed assertion names by proof on Ethereum; for 99901 the assertion was read by eth_call. No. Arbitrum One blocks {bf[42161]['anchoredWindow']['from']} to {bf[42161]['anchoredWindow']['to']}: base fee {n(bf[42161]['anchoredWindow']['minWei'])} to {n(bf[42161]['anchoredWindow']['maxWei'])} wei, so 58,000 gas costs {n(bf[42161]['anchoredWindow']['cost58000GasWei']['atMin'])} to {n(bf[42161]['anchoredWindow']['cost58000GasWei']['atMax'])} wei and 94,000 gas {n(bf[42161]['anchoredWindow']['cost94000GasWei']['atMin'])} to {n(bf[42161]['anchoredWindow']['cost94000GasWei']['atMax'])} wei. "
            f"Robinhood Chain blocks {bf[4663]['anchoredWindow']['from']} to {bf[4663]['anchoredWindow']['to']}: {n(bf[4663]['anchoredWindow']['minWei'])} to {n(bf[4663]['anchoredWindow']['maxWei'])} wei, so {n(bf[4663]['anchoredWindow']['cost58000GasWei']['atMin'])} to {n(bf[4663]['anchoredWindow']['cost58000GasWei']['atMax'])} wei and {n(bf[4663]['anchoredWindow']['cost94000GasWei']['atMin'])} to {n(bf[4663]['anchoredWindow']['cost94000GasWei']['atMax'])} wei. "
            f"Elysium blocks {bf[99901]['anchoredWindow']['from']} to {bf[99901]['anchoredWindow']['to']}: {n(bf[99901]['anchoredWindow']['minWei'])} to {n(bf[99901]['anchoredWindow']['maxWei'])} wei, so {n(bf[99901]['anchoredWindow']['cost58000GasWei']['atMin'])} to {n(bf[99901]['anchoredWindow']['cost58000GasWei']['atMax'])} wei and {n(bf[99901]['anchoredWindow']['cost94000GasWei']['atMin'])} to {n(bf[99901]['anchoredWindow']['cost94000GasWei']['atMax'])} wei of HYPE. "
            f"The minimum base fee slot of the ArbOS pricing state reads {n(bf[42161]['l2PricingByProof']['minBaseFeeWei'])} wei on Arbitrum One, {n(bf[4663]['l2PricingByProof']['minBaseFeeWei'])} wei on Robinhood Chain and {n(bf[99901]['l2PricingByProof']['minBaseFeeWei'])} wei on Elysium by storage proof, and the pricing model returns that value or more (the chain owner can change it), so the cheapest round today is 1,160,000,000,000 wei on the first two and 29,000,000,000,000 wei on Elysium. With no face on these chains the comparison has nothing to apply to.",
  "source": WD + "raw/basefee_42161.json; " + WD + "raw/basefee_4663.json; " + WD + "raw/basefee_99901.json (scripts/basefee.py); " + NITRO + "arbos/l2pricing/model.go#L330-L340"},
]
doc = {"unit": "arbitrum-family", "_lenses": ["L3"], "profiles": profiles, "findings": [], "cleared": cleared, "leads": [],
       "assumption": {"id": "A3", "perChain": per}}
path = os.path.join(os.path.dirname(W), "arbitrum-family.research.json")
json.dump(doc, open(path, "w"), indent=1, ensure_ascii=False)
txt = open(path).read()
for bad in ("—", "–", "crucial", "robust", "landscape", "highlight", "underscore", " key ", "**"):
    assert bad not in txt, bad
print("written", path, len(txt))
