"""Writes ../established-l1.verdicts.json from the outputs in out/. Figures are read from the output files
where they exist, so the text cannot drift from the runs."""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
L = lambda p: json.load(open(os.path.join(HERE, p)))
R = L("../established-l1.research.json")
cov = L("out/coverage.json"); canon = L("out/canonical.json"); s3 = L("out/step3_fault.json")["byChain"]; tr = L("out/step4_transient.json")
cross = {c: L(f"out/cross_{c}.json")[str(c)] for c in (137, 56, 43114)}
own = L("out/own_faults.json")
c56, c137, cav = cov["56"], cov["137"], cov["43114"]
x_caps = sum(v["captures"] for v in cross.values()); x_closed = sum(v["closedByModel"] for v in cross.values())
x_none = sum(v["nothingModelled"] for v in cross.values()); x_words = sum(v["wordsCompared"] for v in cross.values())
x_bad = sum(v["wordMismatch"] + v["logMismatch"] + v["otherError"] for v in cross.values())
exp = sum(b["exposed"] for b in s3.values()); cau = sum(b["caught"] for b in s3.values())
tb = sum(b["txBoundaries"] for b in tr.values()); tn = sum(b["boundariesWithNonzeroTransientWord"] for b in tr.values())
tc = sum(b["closeWithLeak"] for b in tr.values()); tt = sum(b["transitions"] for b in tr.values())
own_exposed = sum(1 for r in own if any(b["exposed"] for b in r["byChain"].values()))
own_caught = sum(1 for r in own if any(b["caught"] for b in r["byChain"].values()))
own_never = [r["fault"] for r in own if not any(b["exposed"] for b in r["byChain"].values())]

route_common = ("New code only: my own keccak, RLP and Merkle Patricia proof walker (vlib.py) and a model of Pool.swap, Pool.modifyLiquidity, "
                "Pool.initialize, protocol fee accrual and the ERC-6909 balance written from the Solidity text of src/ with Python integers (model.py). "
                "It never executes bytecode, so it shares no interpreter with sevm.py or pyevm.py and it also covers the compiler. Call inputs come from the mined call tree and are used as inputs only. ")

spot = [
 {"check": R["cleared"][2]["check"], "agrees": True, "note":
  "R1. Route: " + route_common +
  "Proofs from avalanche.api.onfinality.io, which the researcher used for three captures of 135; headers from api.avax.network, publicnode and onfinality, identical in hash and state root for all 22 headers; call trees from avax.api.pocket.network. "
  "Premise first (cleared item 5): for 8 of 8 fresh headers the PoolManager account proof at height settledHeight verifies against the header's stateRoot, and the proofs at settledHeight minus one, plus one and at the header's own number do not (out/avax_semantics.json). ACP-194 says the proposed block must include the stateRoot produced by the execution of the most recently settled block. "
  "The first run stopped: a proof requested for a raw slot index came back as a valid proof of absence while the same node's value field held the word. The C-Chain clears bit 248 of every slot index before it reaches the trie (F-040), so the walker now requests and walks the cleared index; the raw run is kept in out/43114-hist.json. "
  f"Observed: {cav['ranges']} of {cav['ranges']} ranges close, among them the five the check text names (exact output swap 0xbaf8b10a in the range 101409368 to 101409374, removal with fees 0x2e78e390 in 101551251 to 101551252, burn 0xe3543514 in 101292640 to 101292642, and the two swaps that run to the minimum tick, three and nine loop steps). "
  f"{cav['words']} modelled words equal the words proven under the later settled root ({cav['wordsChanged']} of them changed), over {cav['swaps']} swaps with {cav['ticksCrossed']} initialised ticks crossed, {cav['adds'] + cav['removes']} liquidity changes ({cav['feesOwed']} with fees owed), {cav['mint']} mints, {cav['burn']} burn and {cav['initialize']} initialize. Every modelled Swap result equals the mined Swap log. No word differs. "
  f"After opening the researcher's work I ran the same walker and model on their {cross[43114]['captures']} saved Avalanche captures: {cross[43114]['closedByModel']} close with {cross[43114]['wordsCompared']} words equal, {cross[43114]['nothingModelled']} hold only pools with a hook, which the model leaves out, and none differs. "
  "Grade I give: [A]. The roots are in settled headers served identically by three operators, the words are tied to them by proof, and the transactions are mined. The researcher's result agrees. What my route cannot show: amounts owed on liquidity changes, settlement transfers and transient words, which appear in no persistent word or Swap log; their replay checks those against the mined call tree."},
 {"check": R["cleared"][1]["check"], "agrees": True, "note":
  "R2. Route: " + route_common +
  "The researcher's blocks are pruned, so I captured fresh blocks inside the proof window. Proofs from bsc-mainnet.nodereal.io and public-bsc.nownodes.io (bsc geth 1.8.2 builds 4e1c8247 and 54afaff4), where the researcher used blastapi and zan; headers from nodereal, bsc.blockrazor.xyz and bsc-dataseed1.bnbchain.org. "
  f"Observed: {c56['ranges']} of {c56['ranges']} single block ranges between blocks {canon['56']['first']} and {canon['56']['last']} close. {c56['words']} modelled words equal the words proven under the block's own state root ({c56['wordsChanged']} changed), starting from words proven under the parent's root, over {c56['swaps']} swaps ({c56['exactOut']} exact output, {c56['ticksCrossed']} initialised ticks crossed, {c56['protocolFeeSwaps']} with a protocol fee accrued), {c56['adds'] + c56['removes']} liquidity changes ({c56['feesOwed']} with fees owed), {c56['mint']} mint and {c56['initialize']} initialize in {c56['txs']} transactions. Every modelled Swap result equals the mined log. No word differs. "
  f"All {canon['56']['headers']} headers were served with the same hash and state root by the two other providers at capture time, and at {canon['56']['checkedAt']} all were still canonical and at or below the finalized block {canon['56']['finalizedBlock']}. "
  f"On the researcher's {cross[56]['captures']} saved captures my walker and model close {cross[56]['closedByModel']} with {cross[56]['wordsCompared']} words equal; {cross[56]['nothingModelled']} hold only hooked pools; none differs. "
  "Grade I give: [A]. Their header pair is publicnode on reth-bsc and dataseed on bsc geth, two client implementations serving one header, and their proofs from a third operator connect to that root. The researcher's result agrees. Not shown by my fresh blocks: a claim burn and a donate; the burn is covered through their capture, the donates sit in hooked pools."},
 {"check": R["cleared"][0]["check"], "agrees": True, "note":
  "R3. Route: " + route_common +
  "No provider outside the researcher's three still serves proofs at blocks 98219636, 98219712 and 98221104 (bor keeps 128 blocks), so I captured fresh blocks. Proofs from api.zan.top, which the researcher did not use on Polygon; headers from zan, polygon.gateway.tenderly.co and publicnode; logs from tenderly; call trees from polygon.drpc.org. "
  f"Observed: {c137['ranges']} of {c137['ranges']} single block ranges between blocks {canon['137']['first']} and {canon['137']['last']} close. {c137['words']} modelled words equal the proven words ({c137['wordsChanged']} changed) over {c137['swaps']} swaps ({c137['ticksCrossed']} initialised ticks crossed, {c137['protocolFeeSwaps']} with a protocol fee accrued) and {c137['adds'] + c137['removes']} liquidity changes in {c137['txs']} transactions. Every modelled Swap result equals the mined log. No word differs. One further block was dropped because the trace endpoint answered 429. "
  f"All {canon['137']['headers']} headers were identical on the two other providers, and at {canon['137']['checkedAt']} all were still canonical and at or below the finalized block {canon['137']['finalizedBlock']}. "
  f"My fresh blocks hold no exact output swap, no removal with fees owed and no claim operation. Those kinds are covered through the researcher's captures: on their {cross[137]['captures']} saved Polygon captures, which include the three transactions of the check text, my walker and model close {cross[137]['closedByModel']} with {cross[137]['wordsCompared']} words equal and none differs. "
  "Grade I give: [A]. Their second header provider is the drpc gateway in 167 of 180 header reads, and its backend is not identified, so that pair alone would not count as two providers. The grade holds because their proofs come from quiknode on bor v2.11.1 and connect to the root in the header that publicnode serves from bor v2.11.2, and because my headers from zan and tenderly are a third and fourth operator. The researcher's result agrees."},
 {"check": R["cleared"][3]["check"], "agrees": False, "note":
  "Grade audit, not one of the three replications. The first half stands at [A]: the storage root transition and the balance are tied to proven roots. The second half, that transient storage does not carry over between transactions, is not shown by this check. "
  f"In an in-memory copy of verify.py I removed the line that empties the transient store before each transaction. {tc} of {tt} transitions still close (Polygon {tr['137']['closeWithLeak']} of {tr['137']['transitions']}, BNB Chain {tr['56']['closeWithLeak']} of {tr['56']['transitions']}, Avalanche {tr['43114']['closeWithLeak']} of {tr['43114']['transitions']}), although a nonzero transient word is left behind at {tn} of {tb} transaction boundaries. "
  "The word is the synced reserves: resetCurrency clears the currency word only (src/libraries/CurrencyReserves.sol:21-25), and the reserves are read only when a currency is synced (src/PoolManager.sol:349-364). The lock, the delta count and the deltas are zeroed by the code itself before a transaction ends (src/PoolManager.sol:104-114). A network that kept transient storage across transactions would therefore close every captured transition. "
  "Regrade of the transient half: [A] becomes [D], inherited from earlier cycles and not rechecked here. A lead names the observation and the deployment check that would settle it."},
 {"check": R["cleared"][4]["check"], "agrees": True, "note":
  "Grade audit. I fetched eth_getCode from tenderly (Polygon), blockrazor (BNB Chain) and onfinality (Avalanche), hashed it with my own keccak and compared it with the codeHash of the account leaf in my own verified proofs: equal on all three (cfd0bc71..80f7, 48752321..a005, 0e589063..bc60), 24,009 bytes each, equal to the bytes in the researcher's captures and to research/network-risk/build/PoolManager.json with the PoolManager address at offset 13,606 (out/code_identity.json). "
  "[A] holds for the statement that the deployed bytes are the ones the state root commits to. The link from the build file to this checkout is the review's own compiler run, as the researcher states; solc is not installed here and I could not recompile. My source model gives that link an independent support on the paths it covers: 920 fresh words and 3,123 words of their captures computed from the Solidity text equal the proven words."},
 {"check": R["cleared"][5]["check"], "agrees": True, "note":
  "Grade audit, rechecked as the premise of R1 through publicnode and my own walker: 8 of 8 headers, proof at settledHeight verifies, proofs at the neighbouring heights and at the header's own number do not. The ACP-194 text and header_ext.go at tag v1.15.3 (fields TimeMilliseconds, MinDelayExcess, TargetExponent, MinPriceExponent, SettledHeight, SettledGasUnix, SettledGasNumerator, SettledExcess, in that order) say the same. [A] kept. I did not recompute the header hash or the receipts trie."},
 {"check": R["cleared"][7]["check"], "agrees": True, "note":
  "Grade audit and step 3. As submitted the item rests only on faults its author planted, which is not an outside check, so [B] becomes [D] as submitted. My own fault is the first test the author did not choose: LT and GT compare as signed numbers, planted in an in-memory copy of sevm.py and run through verify.verify on all 362 captures. "
  f"The check notices it on every network: Polygon {s3['137']['caught']} of {s3['137']['exposed']} transitions that execute a changed comparison, BNB Chain {s3['56']['caught']} of {s3['56']['exposed']}, Avalanche {s3['43114']['caught']} of {s3['43114']['exposed']}; {cau} of {exp} in total. Each catch is a PoolManager frame that reverts, returns other data or emits other logs than mined. "
  f"The {exp - cau} misses are executions whose wrong result is discarded, which is the explanation the researcher gives: in the 24 missed transitions I traced, 46 of 76 changed executions sit at program counter 22991, gt(remainder, prod0) in FullMath.mulDiv, whose result is multiplied by a factor that is zero for an odd denominator (src/libraries/FullMath.sol:59-75), and the other 30 in the five LT steps of BitMath.mostSignificantBit on a word with bit 255 set, which moves the next tick only for a swap that reaches it (src/libraries/BitMath.sol:14-28, src/libraries/TickBitmap.sol:92-99). "
  "With this fault the statement that a fault which changes an output is noticed has one outside test, and I grade it [B]; the per model catch rates remain the author's own figures."},
]

verdicts = [
 {"findingIndex": 0, "verdict": "confirmed", "severity": "low",
  "factCheck":
   "BNB Chain: I sampled 600 headers over blocks 136636175 to 136639769 through bsc.blockrazor.xyz, a provider the researcher did not use for the tally, and decoded the vanity field myself. All 600 carry the bsc geth compact form with version word 1.8.2 (commits 54afaff4, 0a1dc5d8, e730fd4d, 1ebcaa13), from 33 distinct miner addresses; the researcher counts 34 over 6,000 headers. "
   "bsc v1.8.2 eth/backend.go lines 562 to 583 write version word, eight characters of the commit, Go version and operating system, as cited. parlia.go lines 563 to 566 reject an attestation with fewer votes than two thirds of the validators in the snapshot, counted by number, as cited. The BNB Chain blog page says validator migration to BSC-Reth is planned to begin by the end of 2026. "
   "Polygon: 300 headers over blocks 98219849 to 98231809 through polygon.gateway.tenderly.co all carry version word 1.16.8, the string bor, go1.26.11 and linux, the form bor v2.11.2 eth/backend.go lines 600 to 609 writes. The validator page says validators run Heimdall and Bor and that non-producing validators verify on Bor. The README of 0xPolygon/erigon says Polygon Labs support ended on 1 August 2026 and calls block production experimental for Polygon; the Polygon overview page still says Erigon is also supported, which is out of date. "
   "Avalanche: the Glacier network endpoint reports 599 validators, all on avalanchego 1.15.0 to 1.15.3 or offline, with 86.42 percent of stake on 1.15.3. The researcher's 88.2 percent comes from another join at another time; both are above two thirds. I did not fetch a source for the absence of a second Avalanche client. "
   "I found no primary source that shows a second independently written client holding more than one third of stake on any of the three networks. The header field is set by the operator, as the finding says.",
  "codeCheck":
   "The cited lines are the writes the finding names: src/libraries/Pool.sol:439-448 stores slot0, liquidity and the fee growth of the input side; src/libraries/Position.sol:88 stores position liquidity; src/ERC6909.sol:79-88 are the claim mint and burn; src/libraries/FullMath.sol:24-25 rebuild the high half of a product with MULMOD by 2^256-1. No guard in src/ can detect a word the client computed wrongly, since the contract only sees its own execution. The finding claims no path to funds and I found none.",
  "corrections":
   "The actor value operator is right: nothing can be triggered by an ordinary account unless the validator set runs a build with a fault on a path the PoolManager takes, and no such fault is known. "
   "The two interpreters of the unit both execute the compiled bytecode, so they are one check on the client and none on the compiler. This verification adds a check that shares neither: a model written from the Solidity text agrees with proven words on 920 fresh words and on 3,123 words of the unit's captures. "
   "The Avalanche stake share on 1.15.3 read 86.42 percent on Glacier at verification time against 88.2 percent in the finding. The BNB Chain tally found 33 producers in my shorter sample against 34. Severity low and grade [C] for the stake shares stand.",
  "sources": [
   {"url": "https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/eth/backend.go", "supports": "makeExtraData writes version word, commit, Go version and operating system (lines 562 to 583, fetched)"},
   {"url": "https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/consensus/parlia/parlia.go", "supports": "an attestation needs votes of two thirds of the snapshot validators by count (lines 563 to 566, fetched)"},
   {"url": "https://raw.githubusercontent.com/0xPolygon/bor/v2.11.2/eth/backend.go", "supports": "makeExtraData writes version word, the string bor, Go version and operating system (lines 600 to 609, fetched)"},
   {"url": "https://www.bnbchain.org/en/blog/making-reth-fast-on-bsc-from-faster-sync-to-sustained-validator-performance", "supports": "validator migration to BSC-Reth is planned to begin by the end of 2026"},
   {"url": "https://docs.polygon.technology/pos/get-started/becoming-a-validator", "supports": "validators run Heimdall and Bor; non-producing validators verify blocks on Bor"},
   {"url": "https://github.com/0xPolygon/erigon", "supports": "Polygon Labs support for the Erigon fork ended on 1 August 2026; block production was experimental for Polygon"},
   {"url": "https://glacier-api.avax.network/v1/networks/mainnet", "supports": "stake by avalanchego version: 86.42 percent on 1.15.3, saved in established-l1.verify/raw/findings/glacier_network.json"},
   {"url": "rpc: eth_getBlockByNumber on https://bsc.blockrazor.xyz and https://polygon.gateway.tenderly.co", "supports": "header tallies in established-l1.verify/raw/findings/f0_headers_56.json and f0_headers_137.json"}]},
 {"findingIndex": 1, "verdict": "confirmed", "severity": "low",
  "factCheck":
   "I ran eth_getProof for the PoolManager and slot 0 at latest, eth_getStorageAt for slot 0 and web3_clientVersion on nine BNB Chain endpoints (raw/findings/bsc_getproof_endpoints.json). bsc.blockrazor.xyz (Geth/v1.8.2-72cea04a-20261130) and rpc-bsc.48.club return accountProof null, storageHash equal to the empty trie root 0x56e81f17..., value 0x0 and no proof nodes, while eth_getStorageAt on the same endpoint returns the owner 0x341c1511141022cf8ee20824ae0ffa3491f1302b. nodereal, nownodes and publicnode return nine account nodes, seven storage nodes and the owner, and those proofs verify in my walker. "
   "bsc v1.8.2 internal/ethapi/api.go lines 401 to 431: when the storage root from the state database is the empty root the storage trie stays nil and each slot is answered with a zero value and an empty proof. cmd/utils/flags.go lines 271 to 281 describe tries-verify-mode none as no merkle state root verification at all. core/state/statedb.go lines 1182 to 1184 say that in NoTries mode the root is always the empty root and hash verification is skipped. That the endpoints run with this flag is inferred from the answers, as the finding says.",
  "codeCheck":
   "lib/solmate/src/auth/Owned.sol:17 is the owner in slot 0, the word the endpoints fail to prove. src/Extsload.sol:10-12 returns any slot, so a state read through the contract works on these nodes and only the proof path fails. No function of the PoolManager depends on eth_getProof; the hazard is confined to tools that read state through unverified proofs or through such a node's own execution.",
  "corrections":
   "Two more public endpoints give the same answer today: bsc.rpc.blxrbdn.com (Geth/v1.8.2-7599d16c-20261118) and bsc.api.pocket.network, which is the endpoint the unit used for call trees on BNB Chain. Pocket answered one earlier probe with a real proof five blocks back, so it routes to more than one backend. The unit's use of its call trees as inputs checked against the transactions root is unaffected. "
   "rpc-bsc.48.club now reports Geth/v1.8.2-132104cd-20261116/linux-amd64/go1.25.5, another build than the 9b93ce23 in the finding. "
   "For the mitigation: bsc-mainnet.nodereal.io and public-bsc.nownodes.io also serve real proofs today, and my BNB Chain replication ran on them. "
   "Severity: by the scale in SCHEMA.md this is an operational hazard for deployment checks and monitors with no loss path, which is low; info is for a difference that creates no hazard. The actor value operator is right, since the party that must act is whoever runs the endpoint, and the item stays out of scope.",
  "sources": [
   {"url": "https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/internal/ethapi/api.go", "supports": "GetProof answers every slot with zero and an empty proof when the storage trie is nil (lines 401 to 431, fetched)"},
   {"url": "https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/cmd/utils/flags.go", "supports": "tries-verify-mode none: no merkle state root verification at all (lines 271 to 281, fetched)"},
   {"url": "https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/core/state/statedb.go", "supports": "NoTries mode: the root is always the empty root and hash verification is skipped (lines 1182 to 1184, fetched)"},
   {"url": "rpc: eth_getProof, eth_getStorageAt and web3_clientVersion on nine BNB Chain endpoints", "supports": "raw answers in established-l1.verify/raw/findings/bsc_getproof_endpoints.json"}]},
]

leads = [
 {"chainIds": [137, 56, 43114], "lens": "L2", "priority": "medium",
  "question": "Does a mined pair of transactions on Polygon, BNB Chain or Avalanche show that transient storage is wiped at the transaction boundary: one transaction that ends with the synced currency word nonzero (a sync of a token with no settle after it), followed in the same block by a native settle with value and no sync before it that succeeds?",
  "why": f"cleared[3] of this unit grades the transient statement [A], and its check cannot see it: with the wipe removed in memory, {tc} of {tt} transitions still close while a nonzero transient word is left at {tn} of {tb} boundaries. Without the wipe a stale synced currency would make the next native settle revert with NonzeroNativeValue (src/PoolManager.sol:349-356), which blocks integrations that settle native without a sync. The statement now rests on earlier cycles (inherited, not rechecked). "
         "Defence, a deployment check on each network: the deployer sends one transaction that calls sync(token) and nothing else, then in a following transaction of the same block reads exttload(0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9) through a contract that stores the answer. The value to read back is zero. On Avalanche the pair must also be tried inside one settled range."},
 {"chainIds": [43114], "lens": "L1", "priority": "low",
  "question": "Add the Avalanche slot rule to tools/opdiff/anchor.py and to the unit's defence text beside the settled header rule: request and walk the proof for the slot index with bit 248 cleared.",
  "why": "For a raw slot index whose first byte is odd, every Avalanche endpoint I tried returns a valid proof of absence together with the real word in the value field (out/avax_semantics.json). About half of all mapping slots are of this kind. A tool that walks the proof reports a zero word or a false alarm for them; the unit's capture.py handles it, and its written defence names only the settled header rule and slot 0. Defence: the endpoint check for Avalanche should prove one pool slot with an odd first byte under the cleared index and read back the word eth_getStorageAt gives."},
 {"chainIds": [137, 56], "lens": "L1", "priority": "low",
  "question": "After Jenner and Salvador on 8 December 2026, run established-l1.verify/replay.py live for 56 and 137 beside the unit's capture.py and verify.py, and require zero differing words.",
  "why": "The source model shares no code with the unit's interpreters and also covers the compiler, so two methods then stand behind the first post-fork blocks. It runs on proof endpoints the unit does not use (nodereal and nownodes on BNB Chain, zan on Polygon). Defence: hold liquidity incentives on the two networks until both methods close twenty transitions each on the post-fork builds."},
]

out = {
 "unit": "established-l1",
 "verdicts": verdicts,
 "clearedSpotChecks": spot,
 "leads": leads,
 "replication": {
  "disagreements": 0,
  "faultPlanted": "LT and GT compare their operands as signed numbers (wrong when exactly one operand has bit 255 set), planted in an in-memory copy of the researcher's sevm.py; their verify.verify was then run on all 362 saved captures. Their 18 models hold no fault on LT or GT.",
  "faultCaught": True,
  "faultNote": f"Caught on each network: {s3['137']['caught']} of {s3['137']['transitions']} Polygon transitions fail, {s3['56']['caught']} of {s3['56']['transitions']} on BNB Chain and {s3['43114']['caught']} of {s3['43114']['transitions']} on Avalanche. Of the {exp} transitions that execute a changed comparison, {cau} fail and {exp - cau} close, because the wrong result is discarded before it reaches storage, a log, return data or a call. A network with this fault would be noticed by the suite and by fewer than one transition in three that runs into it.",
  "regrades": [
   f"cleared[3], transient half: [A] becomes [D]. With the transient wipe removed in memory {tc} of {tt} transitions still close; the storage root and balance half keeps [A].",
   "cleared[7]: [B] becomes [D] as submitted, since its only test was faults its author planted; with the verifier's fault it stands at [B] for the statement that an output-changing fault is noticed on each network.",
   "cleared[0], cleared[1], cleared[2], cleared[5]: [A] kept. On Polygon the second header provider is a gateway with an unidentified backend; the grade holds through the quiknode proofs and the verifier's headers from two further operators.",
   "cleared[4]: [A] kept for the deployed bytes against the proven code hash; the link from the build file to the checkout stays inherited, with independent support from the source model on the modelled paths.",
   "cleared[6]: [B] kept. The reference test files in the unit's dl directory are byte identical to ethereum/tests (mulmod.json at v14.1 sha256 8b866722..., trietest.json sha256 0ce5e115...).",
   "finding[0] and finding[1] impact: [C] kept."],
  "comparison": f"After the replications the verifier's walker and model were run on the researcher's {x_caps} captures: {x_closed} close with {x_words} words equal, {x_none} hold only hooked pools, {x_bad} differ.",
  "ownHarness": f"{len(own)} fault models planted in the verifier's model over 103 saved ranges: {own_exposed} were executed and all {own_caught} of those were caught in at least one range; never executed: " + "; ".join(own_never) + ". The proof walker agrees with tools/opdiff/anchor.py on 566 of 566 saved storage proofs, rejects 566 of 566 proofs with one flipped bit and never returns another slot's word for 522 swapped proofs (out/walker_check.json); anchor.py selftest prints OK. A fault this route cannot catch: a wrong amount owed on a liquidity change, a wrong settlement transfer or a wrong transient word, because none of them reaches a persistent word or a Swap log.",
  "buildStrings": "bsc geth v1.8.2, reth-bsc v0.1.4-hotfix-23b510f, bor v2.11.2 (zan also answers from v2.11.1, as quiknode did for the unit) and avalanchego 1.15.3 commit 983815fd, as last recorded. Build unchanged, no rerun owed.",
  "manifest": "research/network-risk/cycles/040/established-l1.verify/MANIFEST.json"}
}

# style guard: no dashes of the long kinds, no banned words
txt = json.dumps(out, ensure_ascii=False)
for bad in ["—", "–", "crucial", "robust", "landscape", "highlight", "underscore"]:
    assert bad not in txt, bad
assert not re.search(r"\bkey\b", txt, re.I), re.findall(r".{30}\bkey\b.{30}", txt, re.I)[:3]
json.dump(out, open(os.path.join(HERE, "..", "established-l1.verdicts.json"), "w"), indent=1, ensure_ascii=False)
print("written", len(txt))
