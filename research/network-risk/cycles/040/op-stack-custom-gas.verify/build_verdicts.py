"""Assemble research/network-risk/cycles/040/op-stack-custom-gas.verdicts.json from the verifier's result files.
Numbers in the prose are read from the result files where they exist, so a rerun that changes a result changes the text.
Usage: python3 build_verdicts.py   (run from this directory)"""
import json, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, "out")
def J(n): return json.load(open(os.path.join(O, n)))
research = json.load(open(os.path.join(HERE, "..", "op-stack-custom-gas.research.json")))
checks = [c["check"] for c in research["cleared"]]

# ---- R1 numbers
scan_new, scan_old = J("r1_scan_ankr.json"), J("r1_scan_ankr_old.json")
mine = {**scan_old["feeCurrencyTxs"], **scan_new["feeCurrencyTxs"]}
theirs = {r["tx"]: r for r in json.load(open(os.path.join(HERE, "..", "op-stack-custom-gas.work", "out", "cip64-pm-txs.json")))}
in_range = {h for h, x in mine.items() if 72329496 <= x["block"] <= 84129476}
extra = sorted(x["block"] for h, x in mine.items() if h not in theirs)
r69 = J("r1_all69.json"); t69 = [t for b in r69["blocks"] for t in b["feeTxs"]]
shapes = collections.Counter(t["shape"][0] for t in t69)
ties = [t for f in ("l1tie_a.json", "l1tie_b.json", "l1tie_c.json") for t in J(f)["ties"]]
early = J("r1_scan_early.json") if os.path.exists(os.path.join(O, "r1_scan_early.json")) else None
e_run = J("r1_early_blocks.json") if os.path.exists(os.path.join(O, "r1_early_blocks.json")) else None
e_all = J("l1tie_early_raw.json")["ties"] if os.path.exists(os.path.join(O, "l1tie_early_raw.json")) else []
e_ties = [t for t in e_all if not t.get("skipped")]
e_skipped = [t for t in e_all if t.get("skipped")]
assert in_range == set(theirs), "transaction sets differ inside the researcher's range"
assert all(t["ok"] for t in t69) and len(t69) == 69
assert all(b["headerHashOk"] and b["hashAgrees"] == 3 and b["receiptsRootOk"] for b in r69["blocks"])
assert all(t["chainOk"] and t["outputRootEqualsRootClaim"] and int(t["status()"], 16) == 2 for t in ties + e_ties)
_hdr = {b["block"]: b for n in ("r1_all69.json", "r1_early_blocks.json") if os.path.exists(os.path.join(O, n)) for b in J(n)["blocks"]}
assert all(_hdr[t["N"]]["hash"] == t["hashN"] and _hdr[t["N"]]["receiptsRoot"] == t["receiptsRootN"] for t in ties + e_ties), "a tie ends at another header than the one the receipts were bound to"

if early is None:
    early_txt = ("The scan of the blocks before 72,000,000 had not finished when this file was written, so those blocks stay open; see the first lead.")
    early_done = False; early_all_ok = False
else:
    n_e = len(early["feeCurrencyTxs"])
    if e_run is None:
        early_txt = (f"A second scan over blocks {early['from']:,} to {early['to']:,} found {early['pmTxs']:,} PoolManager transactions, {n_e} of type 0x7b. "
                     "Their receipts were not checked before this file was written; see the first lead.")
        early_done = False; early_all_ok = False
    else:
        et = [t for b in e_run["blocks"] for t in b["feeTxs"]]
        eb_ok = sum(1 for b in e_run["blocks"] if b["headerHashOk"] and b["hashAgrees"] >= 2 and b["receiptsRootOk"])
        e_ok = sum(1 for t in et if t["ok"]); bad = [t["tx"] for t in et if not t["ok"]]
        esh = collections.Counter(t["shape"][0] for t in et)
        early_all_ok = e_ok == len(et) and eb_ok == len(e_run["blocks"]) and len(et) >= n_e
        early_done = True
        early_txt = (f"The PoolManager has had code since Celo block 43,985,163 (binary search with eth_getCode on rpc.ankr.com/celo), so I scanned blocks {early['from']:,} to {early['to']:,} as well, by the logs the PoolManager emits: "
                     f"{early['pmTxs']:,} PoolManager transactions (the first in block {early['firstPmTxBlock']:,}), {n_e} of type 0x7b in {len(e_run['blocks'])} blocks, all paying in the USDT adapter. "
                     f"{eb_ok} of {len(e_run['blocks'])} blocks bind (header hash recomputed and served by at least two further endpoints, receipts root recomputed) and {e_ok} of {len(et)} receipts pass the same rules "
                     f"(layout A {esh.get('A', 0)}, B {esh.get('B', 0)}, C {esh.get('C', 0)}; transfers between the PoolManager and the sink inside the main call: {sum(t['pmToSinkInside'] + t['sinkToPmInside'] for t in et)})."
                     + (f" {len(e_ties)} of these blocks were walked to a rootClaim on Ethereum by the time this file was written ({sum(t['chainLinks'] for t in e_ties):,} parent hashes); the rest are bound to headers that four endpoints serve"
                        + (f"; for {len(e_skipped)} of those tried (blocks {', '.join(format(t['N'], ',') for t in e_skipped)}) the nearest type 42 game above lies more than 20,000 blocks higher, so no walk was made and what the factory holds for those stretches was not examined." if e_skipped else ".") if e_ties else " These blocks are bound to headers that four endpoints serve and were not walked to Ethereum.")
                     + " This scan selects by PoolManager events, so a fee currency transaction that only took or settled without any PoolManager event would be missed; in the researcher's range 2 of 62,999 PoolManager transactions had no PoolManager log and neither was of type 0x7b."
                     + f" Over the whole life of the PoolManager that makes {len(t69) + len(et)} type 0x7b transactions with PoolManager events, of which the unit sampled 64."
                     + ("" if not bad else " Receipts that did not pass: " + ", ".join(bad) + "; see the first lead."))

r12 = J("r12_named.json"); rows = [c for b in r12["blocks"] for c in b["balanceChecks"]]
assert all(c["equal"] is True for c in rows)
xd = J("x_descend.json"); assert xd["chainOk"] and xd["outputRootEqualsRootClaim"] and xd["provenHeaderIsTheOneUsedForTheProof"]
x3 = J("r3_xlayer.json"); cp = J("celo_pm_identity_l1tied.json"); ft = J("fault_test.json")
assert x3["headerOk"] and x3["artifact"]["diffOutsideImmutables"] == 0 and x3["immutableIsSelf"] and all(c["keccakEqualsProvenCodeHash"] for c in x3["code"].values())
assert ft["faultCaughtByPipeline"] and not ft["faultCaughtBySegmenterAlone"]

note1 = (
 "Route: transactions found with eth_getLogs on rpc.ankr.com/celo (reth/v2.2.0-74cc8bb) in 1,000 block steps and typed with eth_getTransactionByHash; receipts from celo-rpc.publicnode.com; headers from celo.drpc.org, "
 "each hash recomputed from the header fields and equal to the hash that publicnode, ankr and forno serve; receipts root recomputed with a trie writer and RLP encoder written for this check (vlib.py, keccak from the pysha3 C module, "
 "7 of 7 cases of ethereum/tests TrieTests/trieanyorder.json pass) with every bloom rebuilt from the logs; classification by my own rules (r12.py). No script, keccak routine or data endpoint of the researcher was used; forno.celo.org was asked only for a block hash as a fourth voice. "
 f"Observed: inside blocks 72,329,496 to 84,129,476 my scan returns the same {len(in_range)} type 0x7b transactions as the researcher's list, none missing on either side. "
 f"My scan started at block 72,000,000 and found {len(extra)} more below the researcher's range, in blocks {', '.join(f'{b:,}' for b in extra)}. "
 f"All {len(t69)} receipts pass in {len(r69['blocks'])} of {len(r69['blocks'])} bound blocks: the first log is the debit out of the sender, the last three logs are the credit, the credit goes only to the sender, the block's fee recipient and 0xcd437749e43a154c07f3553504c68fbfd56b8778, "
 "no debit or credit log names the PoolManager, every PoolManager log and every transfer naming it lies between them, and no fee token transfer runs between the PoolManager and the debit sink inside the main call. "
 f"Three credit layouts occur: transfers out of a sink ({shapes['A']}), a mint of the whole debit to the sender who then pays tip and base fee ({shapes['B']}), and three mints ({shapes['C']}). "
 "The receipts root matches only when the baseFee field is appended to the 0x7b receipt body. "
 f"I walked {len(ties)} of the blocks to Ethereum with my own code (l1tie.py): the output root recomputed from the header of the game block equals rootClaim() of a type 42 game with status DEFENDER_WINS, read from eth.drpc.org and ethereum-rpc.publicnode.com, "
 f"and {sum(t['chainLinks'] for t in ties):,} recomputed parent hashes lead to the transaction blocks; for the five blocks the check text of the next item names, game address, block hash and state root equal the researcher's. "
 "Source, by the other client: in celo-org/op-geth at tag celo-v2.2.5 the debit is subFees inside buyGas (core/state_transition.go:393, core/celo_state_transition.go:69-82), reached from preCheck (line 529), which innerExecute calls at line 605 before evm.Call at line 695; "
 "CreditFees runs after the call returns (line 824) with the sender, the block coinbase and the fee handler as recipients; both are calls from the zero address (core/vm/celo_evm.go:20). "
 + early_txt + " "
 "Grade: [A] for the blocks tied to Ethereum by the researcher's walk, of which I repeated five and added five; the statement that the list is complete is an eth_getLogs answer, now from two separately run providers, and is [D] on its own. "
 "The researcher's result agrees. Two limits on the result as written. The range starts at block 72,329,496 because the scan was stopped there, and the file does not list the earlier 28.3 million blocks of the PoolManager's life among the things it cannot show. "
 "The segmenter has no rule for a fee token transfer from the PoolManager into the debit sink inside the main call (see the planted fault); my rule for it finds none in any receipt checked.")

note2 = (
 "Route: eth_getProof from celo.drpc.org, checked with my own Merkle Patricia walker (vlib.py; no import of anchor.py or evm.py) against the state roots of headers N-1 and N whose hashes I recomputed and which publicnode, ankr and forno also serve; "
 "the balance mapping slot of each token was found by me (USDT 51, COPm 5, USDC 9, the same as the researcher's for the two it lists); receipts for the log sums from celo-rpc.publicnode.com under a recomputed receipts root. "
 f"Observed: {len(rows)} of {len(rows)} rows equal over the five blocks, for the PoolManager, the sender, the debit sink, the fee recipient and the fee handler. The values equal the researcher's to the last unit: block 83,195,653 PoolManager COPm +594,000.000000000000000000 and USDT -168.016133, "
 "sender COPm -594,013.310227563951160200; block 82,990,491 PoolManager USDT -0.011156. All five blocks are tied to Ethereum by my own walk (same games as the researcher: 0x9309f7508e9d1a5b7e1677e3a17f5c6946cb2ae1, 0xab2f712d265ec2eb741743abf8fd66d157849089, 0x422bb6c74a1f58f7466eb1f18792acdb15f83cba). "
 "celo.drpc.org refused proofs at blocks 80,000,000, 75,046,581 and 72,397,465, so the proof window is no wider there than on forno and the other transactions cannot be reconciled by proof from public endpoints. "
 "Grade: [A], state roots tied to rootClaims on Ethereum and proofs checked by two walkers that share no code. The researcher's result agrees. "
 "What the equality cannot show is unchanged from the researcher's statement: a change made and undone inside one block.")

note3 = (
 "Route: the researcher reports that no public endpoint serves eth_getProof for X Layer. xlayer.drpc.org does, for the latest state only. I took the proof there, hashed its top node, and found the header that carries that state root "
 f"(block {x3['block']:,}, hash {x3['headerHashServed']['https://rpc.xlayer.tech']}), whose hash I recomputed from the header fields and which rpc.xlayer.tech, xlayerrpc.okx.com and xlayer.drpc.org all serve. "
 f"Observed by proof with my own walker: code hash {x3['account']['codeHash']}, equal to keccak256 of the 24,009 bytes each of the three endpoints returns (sha256 prefix 395c56a54ab2e08c, as the researcher has); "
 f"slot 0 (owner) {x3['owner']}; slots 1 to 6 zero, so protocolFeeController (slot 2) is zero; the owner account has code of 1,488 bytes whose keccak equals its proven code hash. "
 "The runtime equals deployedBytecode of out/PoolManager.sol/PoolManager.json in this repository except for the 20 bytes of the one immutable at offset 13,606, which hold the PoolManager's own address; forge is not installed, so the artifact was not rebuilt from src/. "
 f"The proven header descends, through {xd['links']} parent hashes that I recomputed, from X Layer block {xd['gameBlock']:,}, whose recomputed output root equals rootClaim {xd['rootClaim']} of the type 42 game {xd['game']} on Ethereum (still in progress when read); this ties the chain below the proven block to Ethereum and says nothing binding about the proven block itself. "
 "Grade: [B]. The values are bound by proof to a header that two operators serve (OKX and dRPC), with no tie of that block to Ethereum, because the proof exists only for the newest block and games are posted about one hour behind. "
 "The researcher's values agree; its grade [D] can be raised to [B], and its statement that no public endpoint serves the method is corrected. To reach [A]: run r3_xlayer.py, wait for the first type 42 game whose l2BlockNumber is at or above the proven block, recompute the output root from that header (stateRoot, withdrawalsRoot, hash) and walk parent hashes down to the proven block; see the lead for chain 196.")

fact = (
 "I read the same contracts at Ethereum block 26,528,587 (hash 0x69db11c48f0dcd68ed78281163d443eeddd9b13ec89e04f0c8a02761e473e194, the same from both) through eth.drpc.org and ethereum-rpc.publicnode.com; the finding's second provider was rpc.mevblocker.io, so drpc is one it did not use. "
 "Both returned the same words. Portal 0x64057ad1DdAc804d0D26A7275b193D9DACa19993: respectedGameType 42, disputeGameFinalityDelaySeconds 302,400, proofMaturityDelaySeconds 604,800, guardian 0x6ee7bda7af04f61ccf93ab4b8db2289abe76c6aa, which has no code and nonce 19. "
 "Factory 0x9D4c8FAEadDdDeeE1Ed0c92dAbAD815c2484f675: gameImpls(42) 0x8841fa06099fedfe7db6962926c6a281e9e1e607 with maxChallengeDuration 3,600, maxProveDuration 604,800, challengerBond and initBonds(42) 10,000,000,000 wei, "
 "accessManager 0x98ba64d8c8dd33bd75f2154214bfd849d0d5c17b, whose owner is the guardian account and whose FALLBACK_TIMEOUT is 31,536,000,000. "
 "eth_getLogs on the access manager through mainnet.gateway.tenderly.co over Ethereum blocks 25,328,587 to 26,528,587 returned two permission events and two ownership transfers: proposer 0xe43944421681170648e10007f73816e04f74394f at block 25,427,671 and challenger 0x736e68af2cbf2ab0e46e4310fe5ae568b3642ff6 at block 25,427,672; both have no code. "
 "Read-only simulation on the deployed bytecode at block 26,528,587: challenge() with the bond reverts with 0xd386ef3e (BadAuth) from an address off the list and returns 1 from the challenger account, on game 0x3b15bd655f8d5d70eca6bdf6e74c73b0b6ba36c9 while it was open. "
 "That game later resolved for the defender 3,720 s after creation with no challenge. DisputeGameFactory.create(42, 0x1111...11, extraData) reverts with BadAuth from an address off the list and returns a new proxy address from the proposer account, so the proposer can post any root and an ordinary account cannot post one. "
 "On the registry 0x000590BB65ab1864a7AD46d6B957cC9a4F2C149d, blacklistDisputeGame, updateRetirementTimestamp and setRespectedGameType revert with 0x2e5321ac (AnchorStateRegistry_Unauthorized) from an ordinary address and return from the guardian account; this closes the access check the finding says it did not read. "
 "SystemConfig.gasPayingToken() is 0x6cb0e5cc796b9dd4436a72963edfb6ca8ba01a9d with 18 decimals; the portal holds 130,281.02 of a supply of 559,344.6, as the finding says. The factory owner 0xfa3a5834d9990b94045c7b3229547ff101d552d6 returns getMinDelay 3,600. "
 "The registry returns isGameRegistered false and isGameProper false for a game of type 1961, so games of the second type in this factory cannot back a withdrawal through this portal. "
 "Not confirmed: the source of the deployed game. The file at tag v2.0.0 of succinctlabs/op-succinct has the same challenge and resolve rules but carries version 1.0.0, and the deployed implementation reports 2.0.0; the simulations above carry the claim instead. "
 "I looked for a primary source that contradicts the finding and found none.")

code = (
 "No line of src/ outside src/test reads a bridge, a portal, an L1 value or block context: a search for portal, bridge, blockhash, block.number, block.timestamp, coinbase and chainid returns nothing. "
 "take at src/PoolManager.sol:291-297 debits the caller and calls Currency.transfer, which for address(0) is call(gas(), to, amount, 0, 0, 0, 0) at src/types/Currency.sol:44-52. "
 "unlock at src/PoolManager.sol:104-114 still requires every delta to be settled. Nothing that happens on Ethereum changes the PoolManager's native balance or its accounting on X Layer, so there is no guard in src/ for the finding to have missed and no path by which a false root moves PoolManager funds. "
 "The effect is on the redeemability of native OKB that pools hold, as the finding states.")

corr = (
 "Severity: low; the finding says medium. The finding states that no PoolManager balance changes, and it describes no liquidity operation that is blocked, which matches low in SCHEMA.md (a hazard with no direct loss path); the ledger records the same class for three other OP Stack chains as F-123 at info with actor operator. "
 "Guardian window: the preconditions give the guardian 302,400 s. The OP Stack portal specification lets a withdrawal be finalized only after max(provenAt + proofMaturityDelaySeconds, resolvedAt + disputeGameFinalityDelaySeconds) and only against a game that still has a valid claim, so with this portal's 604,800 s the guardian has seven days from the proof of the withdrawal. I read this in the specification and did not read the deployed portal (version 5.2.0) for it. "
 "Parties: one proposer and one challenger are established by the complete event history of the access manager, which the finding inferred from calls. "
 "Mitigation text: the output root is keccak(0 || stateRoot || withdrawalsRoot || blockHash) only because the header's withdrawalsRoot is the message passer storage root after Isthmus; a monitor should assert that the field is present. "
 "The actor value operator is right: every step needs the proposer account to sign and two further operator accounts to stay silent.")

v = {
 "unit": "op-stack-custom-gas",
 "verdicts": [{
   "findingIndex": 0, "verdict": "confirmed", "severity": "low",
   "factCheck": fact, "codeCheck": code, "corrections": corr,
   "sources": [
     {"url": "https://eth.drpc.org", "supports": "eth_call and eth_getCode at Ethereum block 26,528,587: every portal, factory, game implementation, access manager and registry value quoted in factCheck, and the read-only simulations of challenge(), create() and the three guardian functions (saved in op-stack-custom-gas.verify/out/xlayer_challenge_sim.json, xlayer_create_sim.json, xlayer_l1_extra.json)"},
     {"url": "https://ethereum-rpc.publicnode.com", "supports": "the same calls return the same words (reth/v2.11.0-b9abbcc)"},
     {"url": "https://mainnet.gateway.tenderly.co", "supports": "eth_getLogs of access manager 0x98ba64d8c8dd33bd75f2154214bfd849d0d5c17b: one ProposerPermissionUpdated and one ChallengerPermissionUpdated event (saved in out/xlayer_accessmanager_logs.json)"},
     {"url": "https://raw.githubusercontent.com/succinctlabs/op-succinct/v2.0.0/contracts/src/fp/OPSuccinctFaultDisputeGame.sol", "supports": "challenge() requires isAllowedChallenger(msg.sender) and the exact bond; resolve() gives DEFENDER_WINS to an unchallenged claim once the deadline has passed"},
     {"url": "https://specs.optimism.io/fault-proof/stage-one/optimism-portal.html", "supports": "a withdrawal can be finalized strictly after max(provenAt + proofMaturityDelaySeconds, resolvedAt + disputeGameFinalityDelaySeconds) and only against a game with a valid claim"},
     {"url": "https://web3.okx.com/onchainos/dev-docs/xlayer/developer/build-on-xlayer/contracts", "supports": "the Ethereum addresses of the X Layer SystemConfig, OptimismPortal, DisputeGameFactory and AnchorStateRegistry"}]}],
 "clearedSpotChecks": [
   {"check": checks[0], "agrees": True, "note": note1},
   {"check": checks[1], "agrees": True, "note": note2},
   {"check": checks[9], "agrees": True, "note": note3}],
 "leads": [],
 "replication": {}}

leads = []
if not (early_done and early_all_ok):
    leads.append({"chainIds": [42220], "lens": "L2", "priority": "medium",
      "question": "Do all type 0x7b transactions that reached the PoolManager between Celo block 43,985,163, where its code first appears, and block 72,329,495 show the debit as first log, the credit as the last three logs and no fee transfer naming the PoolManager? Command: python3 r1_scan2.py https://rpc.ankr.com/celo 1000 https://celo-rpc.publicnode.com 43985163 71999999 out/r1_scan_early.json, then R2=0 python3 r12.py out/r1_early_blocks.json <blocks>.",
      "why": "The unit's sample starts at block 72,329,496 because its scan was stopped there. Hypothesis H1 speaks of every mined fee currency transaction, and 28.3 million blocks of the PoolManager's life were outside the sample. " + early_txt})
leads.append({"chainIds": [196], "lens": "L5", "priority": "medium",
  "question": "Does the X Layer PoolManager's code hash, owner slot and controller slot prove against a state root that is tied to a rootClaim on Ethereum? Command: python3 r3_xlayer.py https://xlayer.drpc.org https://rpc.xlayer.tech https://xlayerrpc.okx.com out/r3_xlayer.json; about 75 minutes later read gameAtIndex on 0x9D4c8FAEadDdDeeE1Ed0c92dAbAD815c2484f675 for the first type 42 game with l2BlockNumber at or above the proven block, recompute keccak(0 || stateRoot || withdrawalsRoot || hash) from that header, compare with rootClaim(), and walk parent hashes down to the proven block (at most 3,600 headers).",
  "why": "The proof I obtained binds the X Layer deployment facts to a header served by two operators, which is grade B. The tie to Ethereum would make X Layer equal to Celo in this respect and would remove the reason the researcher gives for holding X Layer back."})
leads.append({"chainIds": [42220], "lens": "L2", "priority": "low",
  "question": "Does any of the 20 fee directory currencies leave a nonzero transient storage slot when debitGasFees returns?",
  "why": "The two Celo clients differ here: celo-reth clears transient storage after the debit (celo-kona handler.rs lines 665-668 at tag celo/reth-v1.0.10), and op-geth at tag celo-v2.2.5 resets it only in state.Prepare before the debit (core/state_transition.go:602-605), so a debit's transient writes would reach the main call in one client and not in the other. A fee currency cannot write the PoolManager's transient storage, so I found no path to pool funds; the question matters for whether the two clients can disagree on a block. Defence: a monitor that compares block hashes of the two backends is enough."})
leads.append({"chainIds": [42220], "lens": "L2", "priority": "low",
  "question": "Add to the receipt segmenter (cycles/040/op-stack-custom-gas.work/scripts/segment.py) the rule that no fee token transfer runs between the PoolManager and the debit sink, and no burn from or mint to the PoolManager of the debit amount, inside the main call; then rerun it on the saved receipts. Does it still report every receipt as passing?",
  "why": "The planted fault of this verification (a debit taken from the PoolManager inside the main call) passed every segmenter check once the receipts root check was switched off. My own classifier has the rule and finds no such transfer in any receipt it read, so this is a harness repair and no open hazard. The defence listed by the unit (alert when the first log or one of the last three names the PoolManager) should be widened in the same way."})
v["leads"] = leads

v["replication"] = {
 "disagreements": 0,
 "faultPlanted": ("In an in-memory copy of the researcher's saved receipts of Celo blocks 83,295,215 and 83,195,653, one log was inserted between two main call logs of the fee currency transaction: a fee token Transfer of 12,345 units from the PoolManager to the debit sink "
                  "(to the zero address for the burn and mint token). This models a second fee debit charged to the PoolManager during the main call, which is the half of assumption A2 the researcher's battery did not plant; it planted a credit paid to the PoolManager, a moved credit and removed logs. "
                  "The researcher's own code was run on the copy (segment.enc_receipt, lib.index_trie_root, segment.seg; nothing was written into its directory)."),
 "faultCaught": True,
 "faultCaughtDetail": ("Caught by the receipts root in both blocks, and by the proven balance against the log sum in both blocks. Not caught by the segmenter alone: with the root check switched off, segment.seg reported ok with no failed check in both blocks. "
                       "For the 59 transactions outside the proof window the segmenter is the only rule that reads the layout, so a real receipt of this shape would have been reported as passing. My classifier, which has the rule, finds no such transfer in the 69 receipts it read. "
                       "A kind of fault this harness cannot catch: a transaction that the scanning endpoint leaves out of its eth_getLogs answer, because the transaction list comes from one provider and nothing binds it; my scan on a second provider returned the same list inside the researcher's range."),
 "regrades": [
   "cleared[3] (wider sample by proof): [A] to [B], on the definition of the grade and with no doubt about the numbers. The proofs are sound against the headers, and the headers were bound by recomputed hash and by a second provider, with no walk to a rootClaim on Ethereum for these 1,279 blocks, as the result itself says. forno.celo.org and rpc.ankr.com/celo are separate nodes (ankr refuses eth_getProof at block 82,990,491 where forno serves it) but run the same build, reth/v2.2.0-74cc8bb, so this is agreement of two operators and no tie to consensus. One walk from a game block at or above 84,130,835 down to 83,000,000 would restore [A].",
   "cleared[4] (two clients): [B] to [D]. The result says it is not known whether the op-geth backend executed the blocks. In addition the release note of op-geth celo-v2.2.5 says op-geth is no longer supported and that the release exempts a transaction in mainnet block 75,046,581 from the fee currency max fee check so that sync can continue, and core/celo_state_transition.go:39-45 at that tag says the exempted transactions are ones celo-reth accepted under a more lenient rule. The ledger already records that episode. Where the two code bases disagreed on a fee currency rule the Go client was changed to follow, so equal receipts from the two backends are weak as independent confirmation until the op-geth backend is shown to have executed these 64 blocks; the stall at block 75,046,581 does show that op-geth validates fee currency transactions when it executes. The receipts themselves keep grade [A] through cleared[0]. Defence: the deployer can full sync an op-geth node of its own over the 136 blocks and compare receipts roots.",
   "cleared[8] (Celo PoolManager identity): [A] to [B] as submitted, because its outside check is a state root served by two providers of the same build and no tie to Ethereum. My own run restores [A] for the same values: at Celo block 83,295,508, whose recomputed output root equals rootClaim 0x089510f92ec858635b5d62cc3442e7828ece249d98126039b1317084baf0ae49 of game 0x422bb6c74a1f58f7466eb1f18792acdb15f83cba (DEFENDER_WINS), the account proof gives code hash 0x3ed9587168a0fe70acc18971f52cba06f18bcd4b4b5ba2f0590b8c17b1c0cdca, owner 0x044aaf330d7fd6ae683eec5c1c1d1fff5196b6b7 and controller zero.",
   "cleared[9] (X Layer PoolManager identity): [D] to [B], upward. xlayer.drpc.org serves eth_getProof at the latest state; the owner, the zero controller and the code hash prove against a header that rpc.xlayer.tech, xlayerrpc.okx.com and xlayer.drpc.org serve under one recomputed hash.",
   "cleared[2] (explorer traces): [B] kept, with one clause set aside. The absence of fee frames in a trace shows nothing about where the debit and credit ran: op-geth switches the tracer off around both calls unless TraceDebitCredit is set (contracts/fee_currencies.go:74-77 and 130-133 at tag celo-v2.2.5), and the explorer's node build is not known. The part that carries the result is the equality of the sync and settle reads with balances proven at the two block ends.",
   "cleared[0] and cleared[1]: [A] kept; I repeated the tie to Ethereum for the five proof window blocks with my own code and reached the same games, hashes and state roots.",
   "cleared[6] (Celo dispute game): [B] kept; eth.drpc.org and ethereum-rpc.publicnode.com return the same values at Ethereum block 26,528,691. One correction: the access manager 0x2c4e8f333224139193790fb27fc99b926061d889 lists two proposers (0x0b7de3f505ad7fc9b38207cd8e2adc7a604bfe62 and 0x79d14553d6b3484f5612272b43c219a882415d33) and six challengers by its event history, all without code; the result names one proposer and leaves the challengers open.",
   "cleared[7] and the finding's impact: [B] kept; two Ethereum providers of different builds agree and the read-only simulations on the deployed bytecode agree with both."]}
if early is not None:
    v["replication"]["earlyRange"] = early_txt
st = J("selftest_faults.json")
v["replication"]["ownHarness"] = (f"{st['caught']} of {st['planted']} faults planted into the verifier's own checks were caught (selftest_faults.py, seed {st['seed']}, Celo block {st['block']:,}): proof nodes, state root, seven header fields, receipt order, log order, a log recipient, the receipt type and 100 random bit changes of log data. "
                                  "The two misses are changes to receipt fields outside the consensus encoding (from, transactionHash). " + st["cannotCatch"])
v["replication"]["build"] = "build unchanged, no rerun owed: forno.celo.org reports reth/v2.2.0-74cc8bb and rpc.xlayer.tech reports reth/v2.3.0-f60420a xlayer/v0.0.7."
v["replication"]["defence"] = [
 "Celo, monitor: to the unit's receipt alert (first log or one of the last three logs of a type 0x7b receipt names the PoolManager) add any fee token transfer between the PoolManager and the debit sink 0x000000000000000000000000000000000ce106a5, and any burn from or mint to the PoolManager in a burn and mint fee token, inside a type 0x7b transaction. Threshold: one occurrence.",
 "Celo, deployment check: prove the PoolManager account at a block whose output root equals a rootClaim on Ethereum (python3 l1tie.py, then eth_getProof at the game block). Values to read back: code hash 0x3ed9587168a0fe70acc18971f52cba06f18bcd4b4b5ba2f0590b8c17b1c0cdca, slot 0 equal to 0x044aaf330d7fd6ae683eec5c1c1d1fff5196b6b7, slots 1 and 2 zero.",
 "X Layer, deployment check: python3 r3_xlayer.py https://xlayer.drpc.org https://rpc.xlayer.tech https://xlayerrpc.okx.com out.json must report headerOk true, keccakEqualsProvenCodeHash true for every endpoint, code hash 0xe4b2759e456c9c4ef763e3b4e257c5105e1ba283d7de8b131dd321197de794a4, owner 0x044aaf330d7fd6ae683eec5c1c1d1fff5196b6b7, protocolFeeController zero and diffOutsideImmutables 0. With this in hand the unit's reason for holding X Layer back (no storage fact tied to a state root) no longer applies at grade B; the tie to Ethereum in the lead for chain 196 completes it.",
 "X Layer, monitor on Ethereum: besides the values the finding lists, watch the access manager 0x98ba64d8c8dd33bd75f2154214bfd849d0d5c17b for ProposerPermissionUpdated and ChallengerPermissionUpdated events and for a change of owner(), and the nonce of the guardian account 0x6ee7bda7af04f61ccf93ab4b8db2289abe76c6aa. Threshold: any event or change.",
 "Celo, monitor: compare the block hash served by the celo-reth and the op-geth backend for every block; op-geth is out of support and follows celo-reth through an exception list, so a difference means the two no longer agree and reads from the Go backend should be dropped."]
v["replication"]["sources"] = [
 {"url": "https://raw.githubusercontent.com/ethereum/tests/develop/TrieTests/trieanyorder.json", "supports": "outside test of the verifier's trie writer, 7 of 7 roots (sha256 92404d5c2076524e62f02e9657a684aa0561067d49f3b489b78b5033c6fc3e2d)"},
 {"url": "https://github.com/celo-org/op-geth/releases", "supports": "release celo-v2.2.5 (commit 24a6235): op-geth is no longer supported, celo-reth should be used; the release exempts a transaction in mainnet block 75,046,581 from the fee currency max fee check"},
 {"url": "https://raw.githubusercontent.com/celo-org/op-geth/celo-v2.2.5/core/state_transition.go", "supports": "Prepare at line 602, preCheck at 605, buyGas ends in subFees at 393, evm.Call at 695, CreditFees at 824"},
 {"url": "https://raw.githubusercontent.com/celo-org/op-geth/celo-v2.2.5/core/celo_state_transition.go", "supports": "subFees calls DebitFees with msg.From (lines 69-82); the max fee exception comment (lines 39-45)"},
 {"url": "https://raw.githubusercontent.com/celo-org/op-geth/celo-v2.2.5/contracts/fee_currencies.go", "supports": "DebitFees and CreditFees switch the tracer off unless TraceDebitCredit is set (lines 74-77, 130-133); creditGasFees is called with the sender, the tip receiver and the base fee receiver (line 166)"},
 {"url": "https://raw.githubusercontent.com/celo-org/op-geth/celo-v2.2.5/core/vm/celo_evm.go", "supports": "CallWithABI calls from the zero address (line 20)"},
 {"url": "https://raw.githubusercontent.com/celo-org/celo-kona/refs/tags/celo/reth-v1.0.10/crates/celo-revm/src/handler.rs", "supports": "the debit's transient storage is cleared before the main call (lines 665-668); 3,093 lines, sha256 prefix 8df14f9143f8c281"},
 {"url": "https://docs.celo.org/cel2/contract-addresses", "supports": "Celo's Ethereum addresses: OptimismPortalProxy 0xc5c5D157928BDBD2ACf6d0777626b6C75a9EAEDC, DisputeGameFactoryProxy 0xFbAC162162f4009Bb007C6DeBC36B1dAC10aF683"},
 {"url": "https://celo.drpc.org", "supports": "eth_getProof and headers for Celo blocks 82,990,490 to 83,295,508 and for the game blocks of the ties"},
 {"url": "https://xlayer.drpc.org", "supports": "eth_getProof for the X Layer PoolManager and its owner at the latest state"},
 {"url": "https://rpc.ankr.com/celo", "supports": "eth_getLogs of the Celo PoolManager over blocks 43,985,163 to 84,146,000; eth_getCode binary search for the first block with code"},
 {"url": "https://celo-rpc.publicnode.com", "supports": "eth_getBlockReceipts for 136 Celo blocks and batched eth_getTransactionByHash"}]
out = os.path.join(HERE, "..", "op-stack-custom-gas.verdicts.json")
json.dump(v, open(out, "w"), indent=1)
print("written", os.path.abspath(out), "leads", len(leads), "early", early is not None, early_done, early_all_ok)
