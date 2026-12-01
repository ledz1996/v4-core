"""Assemble research/network-risk/cycles/043/op-stack-eth.research.json from the raw results of this unit.
usage: python3 -I scripts/write_research.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import W, RAW, load

OUT = os.path.join(os.path.dirname(W), "op-stack-eth.research.json")
WD = "research/network-risk/cycles/043/op-stack-eth.work"
OPT = "f3c48c1da1119dcacdd824798737b26e3998a1e2"
OPT_URL = "https://github.com/ethereum-optimism/optimism/blob/" + OPT
BASE = "a9f6cc9d1c9aaec5079a6451d06f67e9c0590b15"
BASE_URL = "https://github.com/base/base/blob/" + BASE
WC = "95963111bf6b6623da2bbca68ca17a04230cc73d"
WC_URL = "https://github.com/worldcoin/world-chain/blob/" + WC
WC_OPT = "722072949ce583f361424a160082186ee14cac71"
REG = "7b9bf4b634e75224a494abbd30170bc72fed743a"
REG_URL = "https://github.com/ethereum-optimism/superchain-registry/blob/" + REG
GETH = "79e9d244748a1201fe686ca8a882b5fe7e173348"
GETH_URL = "https://github.com/ethereum-optimism/op-geth/blob/" + GETH

NAMES = {8453: "Base", 130: "Unichain", 480: "Worldchain", 57073: "Ink", 1868: "Soneium"}
ORDER = [8453, 130, 480, 57073, 1868]
CLIENT = {
    8453: ("reth/v2.5.2-9e380dd/x86_64-unknown-linux-gnu/base/v1.5.6", f"base/base tag v1.5.6, commit {BASE}"),
    130: ("op-reth/v2.11.0-rc.1-f3c48c1d", f"ethereum-optimism/optimism commit {OPT} (tags op-reth/v2.11.0-rc.1, op-reth/v2.11.0 and op-node/v1.22.0)"),
    480: ("world-chain/v2.8.2-9596311", f"worldcoin/world-chain tag v2.8.2, commit {WC}, which pins op-revm at ethereum-optimism/optimism commit {WC_OPT}"),
    57073: ("op-reth/v2.11.0-rc.1-f3c48c1d", f"ethereum-optimism/optimism commit {OPT}"),
    1868: ("op-reth/v2.11.0-rc.1-f3c48c1d", f"ethereum-optimism/optimism commit {OPT}"),
}
GAMEKIND = {621: "game type 621, claim equal to the output root of the named block", 9: "game type 9 (SUPER_CANNON_KONA), claim equal to the super root of this chain alone at the named timestamp",
            1: "game type 1 (PERMISSIONED_CANNON), claim equal to the output root of the named block",
            5: "game type 5 (SUPER_PERMISSIONED), claim equal to the super root of this chain alone at the named timestamp"}
STATUS = {0: "in progress, so it is the proposer's claim and has not been resolved", 2: "resolved with status DEFENDER_WINS"}


def eth(wei):
    wei = int(wei)
    return f"{wei // 10**18:,}.{wei % 10**18:018d} ETH"


def n(x):
    return f"{int(x):,}"


gen = load("genesis_scan.json")
games = load("l1_games.json")
second = load("anchor_second_operator.json")
D = {}
for cid in ORDER:
    D[cid] = {"g": gen[str(cid)], "s": load(f"state_scan_{cid}.json"), "p": load(f"proofs_{cid}.json"), "a": load(f"anchor_{cid}_0.json"),
              "f": load(f"faces_{cid}.json"), "b": load(f"basefee_{cid}.json")}

profiles, per_chain, cleared = [], [], []

for cid in ORDER:
    d = D[cid]; g, s, p, a, f, b = d["g"], d["s"], d["p"], d["a"], d["f"], d["b"]
    name = NAMES[cid]
    game = a["game"]
    ops = [u.split("/")[2] for u, v in second[str(cid)]["byEndpoint"].items() if v.get("equalsAnchor")]
    pm_row = [r for r in p["rows"] if r["address"] == f["poolManager"]][0]
    impl = sum(1 for v in s["info"].values() if v.get("implementation"))
    bal_codes = sorted({v["codeLen"] for a_, v in s["info"].items() if s["scans"][v["codeHash"]]["hasBALANCE"]})
    sd = f["selfdestruct"]
    fh = b["feeHistory1025GradeD"]; rc = b["receiptsAtAnchorGradeD"]
    span = b["rows"][0]["timestamp"] - b["rows"][-1]["timestamp"]
    fee_txt = (f"Base fee in the 64 headers {b['headers']}, each hashed and chained by parentHash to the block whose root is claimed on Ethereum: "
               f"lowest {n(b['minWei'])} wei, median {n(b['medianWei'])} wei, highest {n(b['maxWei'])} wei, and {n(b['atAnchorWei'])} wei at block {a['l2Block']}. "
               f"At {n(b['atAnchorWei'])} wei, 58,000 gas costs {n(b['cost58000GasWei'])} wei and 94,000 gas costs {n(b['cost94000GasWei'])} wei, before any priority fee and before the L1 data fee that every transaction on this chain also pays.")
    if "minWei" in fh:
        fee_txt += (f" A fee history call over 1,025 base fees starting at block {fh['oldestBlock']} (grade D, one endpoint) gave lowest {n(fh['minWei'])}, median {n(fh['medianWei'])}, highest {n(fh['maxWei'])} wei.")
    if rc.get("l1FeeMedianWei") is not None:
        fee_txt += (f" The {rc['userTransactions']} user transactions of block {a['l2Block']} report an L1 data fee between {n(rc['l1FeeMinWei'])} and {n(rc['l1FeeMaxWei'])} wei, median {n(rc['l1FeeMedianWei'])} wei (receipt field l1Fee, grade D).")
    below = b["cost94000GasWei"] < 10**12
    fee_txt += (" Both gas costs are below 1e12 wei." if below else
                (" The cost of 58,000 gas is below 1e12 wei and the cost of 94,000 gas is above it." if b["cost58000GasWei"] < 10**12 else " Both gas costs are above 1e12 wei."))

    if cid == 8453:
        client_delta = ("Base runs its own client and fork schedule. The mainnet config in source activates Azul at 1779991200, Beryl at 1782410400, Cobalt at 1790791200 and Denim at 1793901600, all in the past at the anchored block. "
                        "From Beryl the EVM installs stateful precompiles: the activation registry at 0x8453000000000000000000000000000000000001, the policy registry at 0x8453000000000000000000000000000000000002, "
                        "the B-20 token factory at 0xB20F000000000000000000000000000000000000 and a B-20 token precompile at every address made of the byte 0xb2, nine zero bytes, a variant byte of 0 or 1 and nine free bytes; an address the factory has not initialised reverts. From Cobalt it adds the nonce manager at 0x813000000000000000000000000000000000aa01 "
                        "and TxContext at 0x813000000000000000000000000000000000aa02. A B-20 token keeps balances in a storage mapping at its own address. The storage interface these precompiles use has no method that writes a native balance, "
                        "and the only account field they read is the code hash. Every one of their dispatchers rejects a nonzero call value. B-20 tokens are tokens implemented as precompiles, which is a matter for A4. They are own ledgers and none is a native face.")
        client_src = BASE_URL + "/crates/common/precompiles/src/provider.rs#L201-L243"
        searched = ("Searched: the static precompile tables and the dynamic precompile lookup of base/base at tag v1.5.6 (crates/common/precompiles), its storage interface (crates/common/precompile-storage/src/provider.rs), "
                    "its list of 25 predeploys (crates/common/consensus/src/predeploys.rs), its mainnet chain config, the 2,064 accounts of the genesis file shipped in that repository, and the code now at 3,201 addresses.")
    elif cid == 480:
        client_delta = ("The World Chain client takes its EVM from op-revm at ethereum-optimism/optimism commit 722072949ce5. Its precompile table there has the same address sets as the table at commit f3c48c1d: the two files differ only in six comment lines. "
                        "A search of the world-chain crates for precompile extension points found none outside type names in the payload builder. Karst has been active since 1789992000. The interop predeploys 0x4200..0022 to 0x4200..0025 are proxies with no implementation.")
        client_src = OPT_URL.replace(OPT, WC_OPT) + "/rust/op-revm/src/precompiles.rs#L52-L160"
        searched = ("Searched: the precompile table of op-revm at the commit world-chain v2.8.2 pins, the world-chain crates at tag v2.8.2, the predeploy list of contracts-bedrock at commit f3c48c1d, "
                    f"the {n(g['accounts'])} accounts of the genesis file in the superchain registry, the Karst and Lagoon upgrade bundles, and the code now at {n(s['addressesQueried'])} addresses.")
    else:
        extra = ""
        if cid == 130:
            extra = (" Unichain's genesis also holds Uniswap contracts at 0x1f98400000000000000000000000000000000002 to 0x...0004 (the last is this PoolManager) and four implementation contracts at 0x4300c0d3...0001 to 0004. "
                     "The 13,859 bytes at 0x1f98...0002 dispatch eight factory selectors (createPair, getPair, allPairs, allPairsLength, feeTo, feeToSetter, setFeeTo, setFeeToSetter); the balanceOf selector inside it belongs to the embedded pair creation code, and balanceOf(PoolManager) reverts there. "
                     "The registry lists an interop dependency set of chains 10 and 130, yet the L1 claim equals the super root of chain 130 alone.")
        client_delta = ("The op-reth precompile table for Karst, the active fork (karst_time 1783526401), holds the Ethereum addresses 0x01 to 0x11 and 0x0100 only, each a function of calldata and gas. "
                        "The predeploy list in contracts-bedrock at the same commit names 33 addresses; the only balanceOf functions under src/L2, src/legacy, src/universal and src/vendor are WETH98 and OptimismMintableERC20, both storage mappings. "
                        "The interop predeploys 0x4200..0022 to 0x4200..0025 are proxies with no implementation on this chain, so SuperchainETHBridge and ETHLiquidity are inactive. "
                        "Lagoon is scheduled for 1799683201 (11 January 2027); its bundle in source deploys new implementations including SuperchainETHBridge and ETHLiquidity, which send ETH with SafeSend and define no balanceOf." + extra)
        client_src = OPT_URL + "/rust/op-revm/src/precompiles.rs#L52-L160"
        searched = ("Searched: the precompile table of op-revm and the predeploy list of contracts-bedrock at the commit the node reports, the L2 genesis script, the Karst and Lagoon upgrade bundles (op-core/nuts/bundles), "
                    f"the {n(g['accounts'])} accounts of the genesis file in the superchain registry, and the code now at {n(s['addressesQueried'])} addresses.")

    summary = (f"A3 holds on {name}. No precompile, predeploy, genesis account or fork-added system contract answers balanceOf(PoolManager) with the PoolManager's native balance, and the LegacyERC20ETH address 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 has no code. "
               f"The native unit is wei with 18 decimals. An ordinary account can raise the native balance of the PoolManager with SELFDESTRUCT inside its own transaction; a plain value call reverts. "
               f"{fee_txt}")
    profiles.append({"chainId": cid, "lens": "L3", "summary": summary, "deltas": [
        {"delta": client_delta, "source": client_src, "relevance": "low" if cid == 8453 else "none"},
        {"delta": ("No LegacyERC20ETH. The genesis allocation has no account at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 and an account proof at block "
                   f"{p['block']} shows the empty code hash there. A call of balanceOf at that address succeeds with empty return data, as at any address without code."),
         "source": f"{WD}/raw/proofs_{cid}.json; {WD}/raw/genesis_scan.json", "relevance": "none"},
        {"delta": (f"Gas is cheap in the native unit: base fee {n(b['atAnchorWei'])} wei at block {a['l2Block']}, so 58,000 gas costs {n(b['cost58000GasWei'])} wei and 94,000 gas costs {n(b['cost94000GasWei'])} wei. "
                   "This would matter only beside a face with a unit coarser than wei, and none exists here."),
         "source": f"{WD}/raw/basefee_{cid}.json", "relevance": "low"},
    ]})

    anchor_txt = (f"L2 block {a['l2Block']} (hash {a['l2Hash']}, state root {a['stateRoot']}): the header hash was recomputed from its fields, and the root computed from that header equals the root claim {game['rootClaim']} "
                  f"of dispute game {game['proxy']} (index {game['index']}, {GAMEKIND[game['gameType']]}) read at Ethereum block {games['l1Block']}, finalized, with the same block hash from three Ethereum endpoints and the same claim from two. "
                  f"The game is {STATUS[game['status']]}. {len(ops)} endpoints of this chain ({', '.join(ops)}) serve the same hash for that block, which is below the finalized tag.")
    ev = (f"{searched} Node version string: {CLIENT[cid][0]}. Source read at: {CLIENT[cid][1]}. "
          f"Grade A parts. (1) The state root recomputed locally from the genesis allocation ({n(g['accounts'])} accounts, {n(g['accountsWithCode'])} with code, {g['distinctCodes']} distinct codes) equals the state root of block 0, and the block 0 header hashes to {g['block0HashServed']}, the genesis hash constant in the "
          f"{'client source' if cid == 8453 else 'superchain registry'}. No genesis code both dispatches balanceOf and contains BALANCE"
          f"{' except the 0x1f98...0002 factory described in the profile, where the selector sits in embedded creation code' if cid == 130 else ''}. "
          f"(2) {anchor_txt} (3) {p['proofs']} account proofs walked from that state root with this unit's own trie code: empty code hash at 0x00 to 0x11, at 0x0100, at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 and at the system caller; "
          f"for {impl} predeploy proxies the implementation slot proven by storage proof and the implementation's code hash proven and equal to the code that was scanned; the PoolManager holds {eth(pm_row['balanceWei'])} with code hash {pm_row['codeHash']}. "
          f"In a linear disassembly of the {s['distinctCodes']} distinct codes found at {n(s['withCode'])} coded addresses, BALANCE occurs only in codes of {', '.join(n(x) for x in bal_codes)} bytes "
          f"({'Multicall3' if len(bal_codes) == 1 else 'Multicall3, CreateX' + (', the 0x4300c0d3...0001 implementation and the embedded data of the 0x1f98...0002 factory' if cid == 130 else '')}), none of which has balanceOf in its dispatcher. "
          f"Grade C parts: the precompile set and the fact that precompiles receive calldata and gas only were read in one client source per chain"
          f"{'' if cid == 8453 else '; op-geth at commit 79e9d244 has the same addresses through Jovian and stops there, so the Karst set rests on op-revm alone'}. "
          f"Grade D parts: the code and implementation slot of the predeploy proxies that have no implementation came from one endpoint at block {s['block']} and were compared with the genesis code only; "
          f"the read-only calls. Read-only calls at block {f['block']}: balanceOf(PoolManager) at {f['targets']} addresses, once with the PoolManager's balance overridden to 1 wei and once to 85,968,058,272,638,546,416,180 wei, gave the same answer both times at every address. "
          f"WETH at 0x4200000000000000000000000000000000000006 answered {n(sd['wethBalanceOfPmBefore'])} before and after a forced credit of 1 ETH. "
          f"The overall grade is C because the claim that no client-defined address computes on balances rests on source read in one client. "
          f"Limits: an ordinary account can deploy a contract whose balanceOf(x) returns BALANCE(x) on any EVM chain; such a contract is defined by its deployer, cannot debit the PoolManager, and I did not scan for one. "
          + ("The node reports commit 9e380dd, which I could not resolve in base/base; I read tag v1.5.6, the version in the same string. Base's EIP-8130 transaction type debits an authenticated payer for fees; I did not audit payer authentication, which is a caller identity question. "
             "Two rows of raw/proofs_8453.json are marked as mismatches only because the scan had not fetched those two addresses: the proven code hash 0x309b8896...d2a3 at the two registry addresses is the hash of the one byte 0xef that eth_getCode returns there. "
             if cid == 8453 else "")
          + "Refusals recorded: the GitHub API and github.com pages returned 403 through this session's proxy, so commits were fetched over git and crates from static.crates.io with checksums equal to the lock file; publicnode refused eth_getProof and archive reads with 403; drpc answered 429 at times"
          + ("; the Alchemy public endpoint refused eth_getBlockReceipts with 401, so no L1 data fee was read" if cid == 480 else "") + ".")

    per_chain.append({
        "chainId": cid, "fails": False, "face": "",
        "unit": (f"No face exists. The native asset is ETH in wei with 18 decimals. In a read-only call at block {f['block']} a contract holding 1e18 wei that runs SELFDESTRUCT raised BALANCE(PoolManager) from {n(sd['pmBalanceBefore'])} to {n(sd['pmBalanceAfter'])} wei, a change of exactly 1e18. "
                 f"The PoolManager held {eth(pm_row['balanceWei'])} at block {p['block']} by account proof."),
        "transferRequires": ("Not applicable: no client-defined or genesis-defined address moves native balance on behalf of another account. Native value moves as the value of a call, a create or a transaction, debited from the caller or sender, or by SELFDESTRUCT, debited from the contract that executes it. "
                             "In the client source the other native balance writes are the fee debit and refund of the transaction sender, the mint of a deposit transaction to its own sender, and fee credits to the three fee vaults and the block beneficiary. "
                             "No transfer from the PoolManager can be started by another address, with or without value attached. A transfer to the PoolManager with no msg.value is possible only through SELFDESTRUCT."),
        "canForceNativeIn": ("Yes. A contract that runs SELFDESTRUCT with the target as beneficiary credits its whole balance to the target with no call into the target. It happens inside the attacker's transaction, so it can sit between sync and settle. "
                             f"Shown at +1 ETH on the PoolManager in a state override call on this chain's node, and read in revm-context 43.0.3 and 42.0.0 (journal/inner.rs lines 667 to 675 in both), the versions the op-reth, world-chain and base lock files pin by checksum. "
                             + ("base/base also carries an evm2 executor (crates/common/evm2) that I did not read. " if cid == 8453 else "")
                             + f"A plain call of 1 wei with empty calldata to the PoolManager reverts; settle with value outside unlock reverts with 0x54e3ca0d. A deposit transaction from Ethereum mints only to its own sender. Fee credits go to fixed vault addresses. "
                             + ("The interop ETH bridge, which would send ETH with SafeSend, has no implementation on this chain." if cid != 8453 else "Base's stateful precompiles reject any call value and cannot write a native balance.")),
        "grade": "C",
        "baseFee": {"headers": f"{b['headers']}, chained by hash to block {a['l2Block']} whose root is claimed on Ethereum", "secondsSpannedBy64Headers": span,
                    "minWei": b["minWei"], "medianWei": b["medianWei"], "maxWei": b["maxWei"], "atAnchorWei": b["atAnchorWei"],
                    "cost58000GasWei": b["cost58000GasWei"], "cost94000GasWei": b["cost94000GasWei"],
                    "cost58000GasRangeWei": b["cost58000GasRangeWei"], "cost94000GasRangeWei": b["cost94000GasRangeWei"],
                    "below1e12Wei": {"58000": b["cost58000GasWei"] < 10**12, "94000": b["cost94000GasWei"] < 10**12},
                    "feeHistory1025GradeD": {k: v for k, v in fh.items() if k in ("oldestBlock", "minWei", "medianWei", "maxWei", "error")},
                    "l1DataFeePerTransactionGradeD": ({"block": a["l2Block"], "userTransactions": rc["userTransactions"], "minWei": rc["l1FeeMinWei"], "medianWei": rc["l1FeeMedianWei"], "maxWei": rc["l1FeeMaxWei"]}
                                                      if rc.get("l1FeeMedianWei") is not None else {"note": rc.get("error", "block had no user transaction")[:140]})},
        "evidence": ev,
    })

# ---- cleared ----
allc = ORDER
def rows(fn):
    return " ".join(fn(c) for c in ORDER)

cleared.append({"chainIds": allc, "lens": "L3",
    "check": "Does the genesis allocation of each chain put code at an address whose balanceOf follows native balances, and does it contain LegacyERC20ETH?",
    "result": ("A. For each chain the state root recomputed locally from the allocation equals the state root of block 0 and the block 0 header hashes to the genesis hash constant in source. "
               + rows(lambda c: f"{NAMES[c]}: {n(D[c]['g']['accounts'])} accounts, {n(D[c]['g']['accountsWithCode'])} with code, {D[c]['g']['distinctCodes']} distinct codes, block 0 hash {D[c]['g']['block0HashServed']}.")
               + " No allocation holds an account at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000. In a linear disassembly no genesis code both compares the balanceOf selector in its dispatcher and contains BALANCE. "
                 "The one static hit is Unichain 0x1f98400000000000000000000000000000000002, a pair factory whose own dispatcher has eight selectors and no balanceOf; the selector belongs to the pair creation code it embeds. "
                 "WETH at 0x4200..0006 (2,041 bytes on Base and Worldchain, 2,865 bytes on the other three) contains SELFBALANCE and no BALANCE."),
    "source": f"{WD}/raw/genesis_scan.json (scripts/genesis_decode.py, scripts/genesis_scan.py); {REG_URL}/superchain/extra/genesis/mainnet/unichain.json.zst and worldchain, ink, soneium beside it; {BASE_URL}/crates/common/chains/res/genesis/base.json"})

cleared.append({"chainIds": allc, "lens": "L3",
    "check": "Is the code now deployed at the precompile addresses, the predeploy namespace, the fork-added system addresses and the LegacyERC20ETH address a native face on any chain?",
    "result": ("A for the proven set, D for the rest. On each chain one L2 header was tied to a root claim stored on Ethereum at finalized block " + str(games["l1Block"]) + " and served with the same hash by two or three endpoints of the chain. "
               + rows(lambda c: f"{NAMES[c]}: block {D[c]['a']['l2Block']}, claim {D[c]['a']['game']['rootClaim'][:18]}... of game {D[c]['a']['game']['proxy']} (status {D[c]['a']['game']['status']}), {D[c]['p']['proofs']} account proofs.")
               + " The proofs show the empty code hash at 0x00 to 0x11, 0x0100, the system caller and 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 on all five chains, and for every predeploy proxy that has an implementation (19 on Base, 20 on the others) the implementation slot and the implementation's code hash. "
                 "Every distinct code the scan found (" + ", ".join(f"{D[c]['s']['distinctCodes']} on {NAMES[c]}" for c in ORDER) + ") has its hash proven at the anchored block. Among those codes BALANCE occurs only in Multicall3 (getEthBalance, selector 0x4d2301cc), CreateX, the Unichain 0x4300c0d3...0001 implementation and the embedded data of the Unichain pair factory, and none of them has balanceOf in its dispatcher. "
                 "Game status 0 means the claim is the proposer's and is unresolved; the Soneium game has status 2. Grade D part: the roughly 2,028 predeploy proxies with no implementation were read through one endpoint per chain at a later block; their code equals the genesis proxy code and their implementation slot read zero. "
                 "The two Base registry precompile addresses hold the one byte 0xef as code, with balances of 10 and 8 wei; the B-20 factory address holds 1,000,000,000,029 wei and no code."),
    "source": f"{WD}/raw/proofs_<chainId>.json, raw/anchor_<chainId>_0.json, raw/anchor_second_operator.json, raw/l1_games.json, raw/state_scan_<chainId>.json (scripts/l1_games.py, anchor.py, proofs.py, state_scan.py)"})

cleared.append({"chainIds": [130, 480, 57073, 1868], "lens": "L3",
    "check": "Does the OP Stack client define a precompile that reads or moves native balances, or a predeploy whose balanceOf is the native balance?",
    "result": ("C, with B for the address set through Jovian. In op-revm at commit f3c48c1d the Karst and Lagoon tables are the Jovian table with MODEXP, P256VERIFY, the bn254 pairing and three BLS entries replaced at the same addresses; the full set is 0x01 to 0x11 and 0x0100. "
               "A precompile is a function of calldata and two gas numbers (revm-precompile 43.0.3, interface.rs line 401), so it cannot read an account. The table at commit 722072949ce5, which World Chain pins, has the same sets. "
               "op-geth at commit 79e9d244 lists the same addresses for Fjord, Granite, Isthmus and Jovian with Run(input []byte) as the interface, and has no Karst table. "
               "Predeploys.sol names LEGACY_ERC20_ETH as deprecated and L2Genesis.s.sol line 268 says it is not set. WETH98.balanceOf returns a storage mapping. SuperchainETHBridge and ETHLiquidity define no balanceOf and send ETH with SafeSend."),
    "source": f"{OPT_URL}/rust/op-revm/src/precompiles.rs#L52-L160; {OPT_URL}/packages/contracts-bedrock/src/libraries/Predeploys.sol#L86-L91; {OPT_URL}/packages/contracts-bedrock/scripts/L2Genesis.s.sol#L268; {OPT_URL}/packages/contracts-bedrock/src/universal/WETH98.sol#L88-L90; {GETH_URL}/core/vm/contracts.go#L50-L54 and #L182-L251; {WC_URL}/Cargo.toml#L280; {WD}/src/op-revm_precompiles_722072949ce.rs"})

cleared.append({"chainIds": [8453], "lens": "L3",
    "check": "Is any of Base's stateful precompiles (activation registry, policy registry, B-20 factory, B-20 tokens, nonce manager, TxContext) a native face?",
    "result": ("C. In base/base at tag v1.5.6 the B-20 balance accessor reads a storage mapping at the token's own address (core_storage.rs lines 31 to 34). The storage provider trait these precompiles run on offers sload, sstore, tload, tstore, set_code, account info, events and gas, and no method that writes a balance. "
               "Account info is used in two places, both to compare a code hash. Each dispatcher returns NonPayable when the call value is nonzero. The static table for Denim is the Ethereum set 0x01 to 0x11 and 0x0100 with Osaka pricing. "
               "On the node, balanceOf(PoolManager) reverted at both registries, the factory, the nonce manager, TxContext and unused 0xb2 addresses of both variants, with either override of the PoolManager's balance (grade D). I read one client and did not enumerate the B-20 tokens that exist."),
    "source": f"{BASE_URL}/crates/common/precompiles/src/provider.rs#L201-L243; {BASE_URL}/crates/common/precompiles/src/common/core_storage.rs#L31-L34; {BASE_URL}/crates/common/precompile-storage/src/provider.rs#L36-L137; {BASE_URL}/crates/common/precompiles/src/b20_asset/dispatch.rs#L53-L56; {BASE_URL}/crates/common/chains/src/config.rs#L455-L478; {WD}/raw/faces_8453.json, raw/faces_8453_nonce_manager.json"})

cleared.append({"chainIds": allc, "lens": "L3",
    "check": "Can an ordinary account raise the native balance of the PoolManager without a payable call, and can any address other than the PoolManager lower it?",
    "result": ("C for the source, D for the calls. revm-context 43.0.3 and 42.0.0 add the balance of the executing contract to the SELFDESTRUCT target before any other step and never call the target (journal/inner.rs lines 667 to 675 in both); the crate checksums equal those in the op-reth, world-chain and base lock files. "
               "In a read-only call with a state override on each chain, a contract holding 1 ETH that runs SELFDESTRUCT(PoolManager) raised the PoolManager's balance by exactly 1e18 wei: "
               + rows(lambda c: f"{NAMES[c]} {n(D[c]['f']['selfdestruct']['pmBalanceBefore'])} to {n(D[c]['f']['selfdestruct']['pmBalanceAfter'])} wei at block {D[c]['f']['block']}.")
               + " WETH balanceOf(PoolManager) did not change in the same call. A plain call of 1 wei with empty calldata reverted on all five. In op-revm the native balance writes of the transaction handler are the fee debit and refund of the caller (handler.rs lines 122 to 194), "
                 "the deposit mint to the caller (lines 517 to 532) and credits to the L1 fee vault, base fee vault and operator fee vault (lines 393 to 397); Base's handler has the same three vault credits. A debit of the PoolManager therefore needs the PoolManager's own code. "
                 "I did not find a mined SELFDESTRUCT into a contract without a payable function, and I read the balance writes in one client per chain."),
    "source": f"https://static.crates.io/crates/revm-context/revm-context-43.0.3.crate and revm-context-42.0.0.crate (src/journal/inner.rs#L655-L750); {OPT_URL}/rust/op-revm/src/handler.rs#L122-L194 and #L354-L397 and #L506-L532; {BASE_URL}/crates/common/evm/src/handler.rs#L300-L320; {WD}/raw/faces_<chainId>.json (scripts/faces.py)"})

cleared.append({"chainIds": allc, "lens": "L3",
    "check": "What do 58,000 and 94,000 gas cost at the base fee in recent headers?",
    "result": ("A for the 64 chained headers of each chain, D for fee history and receipt fields. "
               + rows(lambda c: f"{NAMES[c]}: base fee {n(D[c]['b']['atAnchorWei'])} wei at block {D[c]['a']['l2Block']} (range {n(D[c]['b']['minWei'])} to {n(D[c]['b']['maxWei'])} over 64 headers spanning {D[c]['b']['rows'][0]['timestamp'] - D[c]['b']['rows'][-1]['timestamp']} seconds), 58,000 gas {n(D[c]['b']['cost58000GasWei'])} wei, 94,000 gas {n(D[c]['b']['cost94000GasWei'])} wei.")
               + " On Base, Unichain, Worldchain and Ink both costs are below 1e12 wei; on Soneium 58,000 gas is below and 94,000 gas is above. Each transaction also pays an L1 data fee: receipts of the anchored blocks report a median of "
               + ", ".join(f"{n(D[c]['b']['receiptsAtAnchorGradeD']['l1FeeMedianWei'])} wei on {NAMES[c]}" for c in ORDER if D[c]['b']['receiptsAtAnchorGradeD'].get('l1FeeMedianWei') is not None)
               + ". No coarser-unit face exists on these chains, so these numbers do not open a rounding gain here."),
    "source": f"{WD}/raw/basefee_<chainId>.json (scripts/basefee.py)"})

# The ledger lists chains 10 and 7777777 under this unit and the validator wants a profile for each; the plan of cycle 43 did not assign them.
for cid_, nm_ in [(10, "OP Mainnet"), (7777777, "Zora")]:
    profiles.append({"chainId": cid_, "lens": "L3",
                     "summary": (f"Not examined in cycle 43. The plan of this cycle assigns chains 8453, 130, 480, 57073 and 1868 to this unit and leaves {nm_} out, and prereg.json does not name it. "
                                 "This entry exists because the validator asks for one profile per chain of the unit in the ledger. The assumption object below has no row for this chain, and nothing in this file is a statement about it."),
                     "deltas": []})
doc = {"unit": "op-stack-eth", "_lenses": ["L3"], "profiles": profiles, "findings": [], "cleared": cleared, "leads": [],
       "assumption": {"id": "A3", "perChain": per_chain}}
txt = json.dumps(doc, indent=1, ensure_ascii=False)
for bad in ["—", "–"]:
    assert bad not in txt, "dash found"
with open(OUT, "w") as fh_:
    fh_.write(txt + "\n")
print("wrote", OUT, len(txt), "bytes")
