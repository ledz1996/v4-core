"""Write research/network-risk/cycles/040/arbitrum-family.verdicts.json from the result files in out/."""
import json
J = lambda p: json.load(open(p))
research = J("../arbitrum-family.research.json")
C = [c["check"] for c in research["cleared"]]
mut = J("out/r1_mutants_summary.json"); ref = J("out/r1_reftests.json"); eng = J("out/r1_second_engine.json"); st3 = J("out/step3_faults.json")
r3 = {c: J(f"out/r3_{c}.json") for c in ("42161", "4663", "99901")}; a = {c: J(f"out/r2c_assertion_{c}.json") for c in ("42161", "4663", "99901")}
f23 = J("out/r23_faults.json")
assert ref["match"] == 300 and ref["total"] == 302 and not ref["mismatch"] and eng["equal"] == eng["run"] == 53045 and not eng["traps"]
assert mut["caughtOnFullVectorsWithReturnValueChecks"] == 134 and mut["survive"] == 32 and mut["surviveNeverExecuted"] == 5
k1 = st3["summary"]["K1 address-like constant changed"]; others = sum(v["caught"] for k, v in st3["summary"].items() if k[:2] in ("K2", "K3", "K4", "K5", "K6", "K7", "K8"))
assert k1 == {"caught": 0, "missed": 4} and others == 273

ROOT = "0xc10cd7ec6acaf1c441a3f6bd0900ad20f15855ba775a96f1939118cbc629dc97"
SHA = "9d6d28c4810cfc220b5fdbc4a7a675ee333dc86a5e998a6380c1c62a59b260af"

v0 = {
 "findingIndex": 0, "verdict": "confirmed", "severity": "info",
 "factCheck": (
  "Machine root. I proved storage slot 104 of the Arbitrum One and Robinhood Chain rollup proxies against the state root of finalized Ethereum block 26,528,528 "
  "(hash 0x6c76ffed64a0793e8478573b8d1ff1f1a4dd8a329131e0eb9216a9ca7930a652) with trie code written for this verification. The proofs came from rpc.mevblocker.io and public-eth.nownodes.io. "
  "Four endpoints that report four client builds (geth v1.17.8, reth v2.10.0, geth v1.17.10, geth v1.16.7) serve that header and its hash recomputes from the RLP of its fields. "
  f"Both slots hold {ROOT}. For Elysium three HyperEVM providers return the same word by eth_call, and the AssertionCreated log of its newest confirmed assertion carries the same root in its data. "
  "Release. The consensus-v61 release page states this root, line 206 of the v3.12.4 Dockerfile pairs it with consensus-v61 and line 73 installs go1.25.9. "
  f"Binary. I downloaded replay.wasm from the release (27,178,379 bytes, sha256 {SHA}, the same file the researcher read). It has no custom section and no Go build information header, so I read the "
  "runtime version string go1.25.9, the module table (GOOS=wasip1, GOARCH=wasm, github.com/holiman/uint256 v1.3.2 h1:a9EgMPSC1AAaj1SZL5zIQD3WbwTuHrMGOerLjGmM/TA=, go-ethereum replaced by a local directory) "
  "and the Go function table of 14,494 entries from its data segments with my own parser. sum.golang.org returns the same h1 hash. The start lines the function table records for opAdd, opSdiv, opExp, "
  "opSignExtend, opByte, opAddmod, opMulmod and opSAR (33, 57, 75, 81, 171, 177, 183, 220) equal instructions.go at fork commit f1c5f02. "
  "Compiler faults. Go issues 78303, 79874, 80517 and 82839 exist and describe the fault shapes as the finding does. Issue 82839 is open, names any GOARCH and has change 858581 proposed. "
  "The researcher's three builds of the issue program print 0 1 (go1.25.9), 0 0 (with the proposed fix) and 1 1 (go1.25.13) when I run them under Node WASI, so the fault does reach the wasm target. "
  "go.dev lists go1.25.10 (2026-05-07) and go1.25.13 (2026-08-13) with compiler fixes and names no issue there, so I did not confirm which release holds which fix. "
  "Unchanged bodies. I did not rebuild any compiler. Their comparison script, run by me on my download against their builds, reports 133 of 133 uint256 bodies equal for go1.25.9 and for the build with the proposed fix, "
  "and 130 of 133 for go1.25.13 with Lt, Reciprocal and Sqrt differing, as stated. "
  "Independent of all rebuilds, I ran the shipped bodies themselves: 2,325,535 vectors through the 25 handlers and the uint256 entry points inside replay.wasm return the reference word, each handler returns no data and no error, "
  f"and {ref['match']} of {ref['total']} Cancun arithmetic, comparison and shift tests of ethereum/legacytests end in the storage their postState fixes (2 skipped, 0 different)."),
 "codeCheck": (
  "FullMath.mulDiv executes mulmod(a, b, not(0)) at src/libraries/FullMath.sol:24 and mulmod(a, b, denominator) at src/libraries/FullMath.sol:48, and mulDivRoundingUp calls mulmod again at "
  "src/libraries/FullMath.sol:112. Pool.swap calls SwapMath.computeSwapStep at src/libraries/Pool.sol:362 and stores the price and tick at src/libraries/Pool.sol:439. PoolManager.swap "
  "(src/PoolManager.sol:187-250) books the resulting deltas. These are the words that would differ if the dispute machine computed an opcode differently from the native node. "
  "The source has no check that could notice such a difference and the finding claims no loss path, so there is no guard to miss. An ordinary account cannot choose which machine decides a dispute. "
  "The actor is operator and the severity info, both as recorded."),
 "corrections": (
  "The released replay.wasm has no name section, which the preregistration expected; function names come from the Go function table in the data segments. "
  "The body comparison treats any two constants inside the data address range as equal whatever their values. AddMod, Exp and Reciprocal hold such constants (they point to a zero word, to the word one and to type data), "
  "and 4 of 4 faults that I planted by moving such a constant by 8 bytes pass the comparison. The researcher lists this limit. My run of the shipped bytes with the shipped data closes it for the uint256 routines and the 25 handlers. "
  "It stays open for the 7 memory routines and the jump destination analysis, which I did not run. "
  "The release that fixed issues 78303 and 80517 is not confirmed by the pages I fetched; issue 80517 showed state open in the copy I read. "
  "The link from the bytes of replay.wasm to the root on chain is the publisher's release page and Dockerfile line; neither the researcher nor I computed the module root."),
 "sources": [
  {"url": "https://rpc.mevblocker.io eth_getProof 0x4DCeB440657f21083db8aDd07665f8ddBe1DCfc0 and 0x23A19d23e89166adedbDcB432518AB01e4272D94 slot 0x68 at block 26528528", "supports": f"slot 104 of both rollup proxies holds {ROOT}; proof verified against the header state root with own trie code"},
  {"url": "https://public-eth.nownodes.io eth_getProof, same accounts and block", "supports": "a second provider (geth v1.17.10) gives proofs that verify against the same state root"},
  {"url": "https://github.com/OffchainLabs/nitro/releases/tag/consensus-v61", "supports": "release page states WAVM module root 0xc10cd7ec...dc97 and lists replay.wasm of 25.9 MB"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/nitro/v3.12.4/Dockerfile", "supports": "line 73 installs go1.25.9; line 206 downloads consensus-v61 with root 0xc10cd7ec...dc97"},
  {"url": "https://github.com/OffchainLabs/nitro/releases/download/consensus-v61/replay.wasm", "supports": f"27,178,379 bytes, sha256 {SHA}; strings go1.25.9, GOOS=wasip1, GOARCH=wasm, holiman/uint256 v1.3.2 and its h1 hash; function table of 14,494 entries"},
  {"url": "https://sum.golang.org/lookup/github.com/holiman/uint256@v1.3.2", "supports": "h1:a9EgMPSC1AAaj1SZL5zIQD3WbwTuHrMGOerLjGmM/TA= for uint256 v1.3.2"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/go-ethereum/f1c5f02/core/vm/instructions.go", "supports": "start lines of eight handlers equal the lines recorded in the binary; opMulmod calls z.MulMod(&x, &y, z)"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/go-ethereum/f1c5f02/core/vm/stack.go", "supports": "Stack is one slice of uint256.Int (lines 34-36), the layout my direct handler calls use"},
  {"url": "https://github.com/golang/go/issues/82839", "supports": "prove pass carries a wide constant through a sign extension; open; any GOARCH; change 858581 proposed"},
  {"url": "https://github.com/golang/go/issues/78303", "supports": "wrong loop trip count, closed, present since Go 1.22"},
  {"url": "https://github.com/golang/go/issues/79874", "supports": "32 bit constant emitted for a 64 bit slice mask; effect depends on how the target loads a 32 bit constant"},
  {"url": "https://github.com/golang/go/issues/80517", "supports": "prove pass fault that removes a bounds check, shown on amd64"},
  {"url": "https://go.dev/doc/devel/release", "supports": "go1.25.9 released 2026-04-07, go1.25.10 2026-05-07, go1.25.13 2026-08-13, each with compiler fixes; no issue numbers"},
  {"url": "https://raw.githubusercontent.com/ethereum/legacytests/master/Cancun/BlockchainTests/GeneralStateTests/VMTests/vmArithmeticTest/mulmod.json", "supports": "one of 56 reference test files whose contract code I ran with the shipped handlers; expected storage taken from postState"},
 ],
}

v1 = {
 "findingIndex": 1, "verdict": "confirmed", "severity": "high",
 "factCheck": (
  "Elysium rollup 0x508C173dFe5F737B3493195Bf785d71fA76fD217 on HyperEVM, read on rpc.hypurrscan.io, rpc.hyperliquid.xyz/evm and hyperliquid.drpc.org: chainId() is 99901, getValidators() returns the one account "
  "0x8e87f7c65750c25c6708de33823124cf457676b2 (no code, nonce 994, staked), validatorWhitelistDisabled() is 0, validatorAfkBlocks() is 2^50, confirmPeriodBlocks() is 86,400, baseStake() is 0.1 of "
  "0x5555555555555555555555555555555555555555, owner() is 0xdd45a7a06cc21cfe442cf13dffeb8252b18c1441 with 2,242 bytes of code. The loser stake escrow is the validator account itself. "
  "The newest confirmed assertion at my reading (0x6e5ba705...d1a3) was created in HyperEVM block 52,564,033 and confirmed in block 52,651,875 by a transaction from that account, 87,842 blocks later; "
  "86,400 HyperEVM blocks spanned 84,983 seconds, 23.6 hours. HyperEVM headers carry a zero state root on all three providers and eth_getProof is absent or refused. Their receipts roots are real: the root I rebuilt from the "
  "three receipts of block 52,651,875 equals the header, and the header hash recomputes from RLP. "
  "Source. RollupUserLogic.sol lines 21-26, 42-53 and 64-68 and EdgeChallengeManager.sol lines 196-205 on the main branch of nitro-contracts say what the finding says: only a whitelisted account may stake, assert, confirm or open a challenge "
  "while the whitelist is on, and the whitelist can be lifted by anyone only when the newest confirmed assertion or its first child is older than validatorAfkBlocks. "
  "Deployed challenge managers. The finding left this link open. I sent createLayerZeroEdge by eth_call with well formed arguments: from an unrelated address the Elysium manager 0xe9e62b91917b4a1930c2f638cb67c19387ac57c8 and the "
  "Robinhood Chain manager 0x6f38fc91105fc9a43931dca33450ab3315e3d4fa revert with NotValidator(address) (0xed3db8ac and the caller), on two providers each; from the whitelisted validator the same call passes that check and reverts later with "
  "EmptyEdgeSpecificProof() (0xc9ccac50); on Arbitrum One the unrelated address passes the check. "
  "Robinhood Chain rollup 0x23A19d23e89166adedbDcB432518AB01e4272D94 on Ethereum, read on rpc.mevblocker.io and eth-mainnet.public.blastapi.io: two validators without code (0xa0a1d8cd...ec4c staked, 0x992d8d50...8aa0 not staked), whitelist on, "
  "validatorAfkBlocks 201,600, baseStake 1 WETH, confirm period 45,818 blocks. Arbitrum One: whitelist off, stake 3,600 WETH. "
  "New fact. The Elysium confirm period was 483,840 blocks in every AssertionCreated log from 2026-10-19 to 2026-11-09 18:02 UTC. A ConfirmPeriodBlocksSet(86400) log was emitted by the rollup in HyperEVM block 50,992,114 on 2026-11-11 16:03:39 UTC, "
  "in transaction 0xcbc80a1d59c4adcb53853ecc0fa2384c98ebae2a71f546744643d0231b364b25 sent to Safe 0xc030cee9e03a6dfbda0a817c8bdb4ba44d6d61d0 (threshold 4 of 11 owners) and passed through the upgrade executor in the same transaction. "
  "The chain's documentation, dated 2026-11-09, still states a challenge period of about 5.5 days."),
 "codeCheck": (
  "The PoolManager takes no part in the mechanism, as the finding says. take debits the caller and calls currency.transfer (src/PoolManager.sol:291-297), and _settle credits msg.value or the rise of balanceOf since sync "
  "(src/PoolManager.sol:349-364, src/libraries/CurrencyReserves.sol:17-36). Both keep working on tokens whose backing on the parent chain has been withdrawn, and nothing in src/ reads the rollup or the bridge, so no guard in the "
  "source applies. Every step needs the whitelisted validator account or the rollup owner. An ordinary account cannot assert, confirm or challenge on Elysium or Robinhood Chain. The actor operator is right: the least privileged "
  "party is the single validator account; the owner path through the 4 of 11 Safe would be governance. The scale puts a loss that needs a validator set at high."),
 "corrections": (
  "The title and the difference field say that nothing can be proved on HyperEVM. That holds for contract storage only. Receipts tries on HyperEVM recompute to the header roots, and each AssertionCreated log carries the machine root, "
  "the required stake, the challenge manager and the confirm period in its data, so these four values and every confirmed block hash can be shown by a receipt proof; the validator list, the whitelist flag and validatorAfkBlocks cannot. "
  "The finding gives the confirm period as 86,400 blocks without saying that the owner cut it from 483,840 blocks on 2026-11-11, two days after mainnet opened, in one transaction with no delay, while the documentation still says about 5.5 days. "
  "The mitigation should add an alert on ConfirmPeriodBlocksSet and should size the reaction time of the monitor to less than 23.6 hours. In the source setConfirmPeriodBlocks only requires a value above zero. "
  "rpc.hyperliquid.xyz/evm and rpc.hypurrscan.io answer eth_call with a historical block tag from the newest state (both returned 86,400 at blocks 48,957,737 and 50,823,682, where the logs and hyperliquid.drpc.org say 483,840), "
  "so the finding's phrase at block 52636107 for its rpc.hyperliquid.xyz reads describes the head at the time of the call. "
  "The open link about the deployed challenge manager is now closed by the eth_call results above. Earlier cycles already noted the single Elysium validator inside F-136."),
 "sources": [
  {"url": "https://rpc.hypurrscan.io eth_call getValidators(), validatorWhitelistDisabled(), validatorAfkBlocks(), confirmPeriodBlocks(), baseStake(), stakeToken(), owner(), loserStakeEscrow() on 0x508C173dFe5F737B3493195Bf785d71fA76fD217 at latest (near block 52654134)", "supports": "one validator 0x8e87f7c6..., whitelist on, validatorAfkBlocks 2^50, confirm period 86,400, stake 0.1; same answers from rpc.hyperliquid.xyz/evm and hyperliquid.drpc.org"},
  {"url": "https://rpc.hypurrscan.io eth_getLogs 0x508C173dFe5F737B3493195Bf785d71fA76fD217 blocks 50955566 to 50998764", "supports": "ConfirmPeriodBlocksSet(86400) in block 50992114, transaction 0xcbc80a1d...4b25 to Safe 0xc030cee9...61d0"},
  {"url": "https://rpc.hypurrscan.io eth_getLogs AssertionCreated at blocks 48956737, 49813766, 50739700, 50823682, 51303188, 51800830, 52203463, 52501811", "supports": "confirmPeriodBlocks word in the log data is 483840 in the first four and 86400 in the last four"},
  {"url": "https://hyperliquid.drpc.org eth_call confirmPeriodBlocks() at blocks 48957737, 50823682 and 51303188", "supports": "483840, 483840 and 86400; the other two HyperEVM endpoints return 86400 for all three block tags"},
  {"url": "https://rpc.hypurrscan.io eth_getBlockReceipts 0x3236763", "supports": "AssertionConfirmed of 0x6e5ba705...d1a3 sent by 0x8e87f7c6...; receipts root rebuilt from 3 receipts equals the header"},
  {"url": "https://rpc.hypurrscan.io eth_call createLayerZeroEdge on 0xe9e62b91917b4a1930c2f638cb67c19387ac57c8 from 0x00000000000000000000000000000000000a11ce and from 0x8e87f7c65750c25c6708de33823124cf457676b2", "supports": "NotValidator(0x...a11ce) for the unrelated caller, EmptyEdgeSpecificProof() for the validator"},
  {"url": "https://rpc.mevblocker.io eth_call on 0x23A19d23e89166adedbDcB432518AB01e4272D94 and createLayerZeroEdge on 0x6f38fc91105fc9a43931dca33450ab3315e3d4fa", "supports": "Robinhood Chain: two validators, whitelist on, validatorAfkBlocks 201,600; NotValidator for an unrelated caller"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/nitro-contracts/main/src/rollup/RollupUserLogic.sol", "supports": "onlyValidator, _validatorIsAfk and removeWhitelistAfterValidatorAfk"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/nitro-contracts/main/src/challengeV2/EdgeChallengeManager.sol", "supports": "createLayerZeroEdge checks the whitelist first and reverts NotValidator"},
  {"url": "https://raw.githubusercontent.com/OffchainLabs/nitro-contracts/main/src/rollup/RollupAdminLogic.sol", "supports": "setConfirmPeriodBlocks requires a value above zero and emits ConfirmPeriodBlocksSet (lines 256-263)"},
  {"url": "https://elysiumkinetiq.com/docs", "supports": "documentation dated 2026-11-09: one sequencer, withdrawals with a challenge period of about 5.5 days, permissionless proving planned later"},
  {"url": "https://docs.robinhood.com/chain/protocol-contracts/", "supports": "Robinhood Chain rollup, bridge and inbox addresses on Ethereum"},
 ],
}

note_r1 = (
 "Route: the shipped bytes, where the researcher used a rebuild. I downloaded replay.wasm of consensus-v61 from the publisher (sha256 9d6d28c4...60af), parsed it with my own reader, took function names from the Go function table in its data "
 "segments (the export _start falls on _rt0_wasm_wasip1, which checks the index mapping) and wrote a copy whose only change is 261 added export entries; code and data sections are byte identical. In V8 every import throws and _start is never called. "
 "The 25 opcode handlers from opAdd to opSAR were called in place on a hand built stack, and the uint256 methods directly. "
 "Observed: 2,325,535 vectors (seed 40040; edge products, limb patterns of 1 to 4 limbs, modulus 2^256-1 as FullMath.sol:24 uses it, products next to multiples of the modulus, division built from quotient and remainder, signed cases, "
 "shifts and byte indexes past the width) all return the word that Python integer arithmetic gives; 6,181 library shift calls outside the handlers' guard were left out. Every handler returned no data, no error and one stack word. "
 f"Outside references: {ref['match']} of {ref['total']} Cancun tests of ethereum/legacytests (vmArithmeticTest, vmBitwiseLogicOperation, stShift), run with every arithmetic opcode executed by the shipped handler, end in the storage of their postState, "
 "2 skipped, 0 different; 3,399 vectors built from the operand tables of the library's own shared_test.go at v1.3.2 all match. Second engine: an interpreter I wrote from the WebAssembly specification ran 53,045 of the handler vectors on the "
 "shipped bodies (398 million instructions) with the same words. Faults: 166 single opcode faults planted in 42 shipped bodies, 134 caught on the full vectors (112 on a one in eight sample; 11 more only after I added the check of handler return values). "
 "Of the 32 survivors 5 sit on instructions the vectors never execute and 27 execute without changing an output: 18 change the address of a Go stack slot, 5 change an or, 2 change an unsigned comparison at equality only (shift count 256 in opSHL gives zero either way) "
 "and 2 change a sum. Two of the or faults are in carry code of Reciprocal, where an all ones limb would be needed to see them. What this cannot show: code outside the bodies called, faults whose trigger the vectors do not build, and the WAVM "
 "translation, since V8 and my interpreter are not the dispute machine. Grade B (shipped binary run in two models, with reference tests agreeing). The researcher's result agrees. My run also covers the static data that their body comparison ignores.")
note_r2 = (
 "Route: own keccak, RLP and trie code, other Ethereum providers and a later block than the researcher. Slots were found by scanning the proxy storage for the eth_call answers, which gave 104 and 116, the slots the researcher names. "
 "Observed: at finalized Ethereum block 26,528,528 (hash 0x6c76ffed...a652; served by geth v1.17.8, reth v2.10.0, geth v1.17.10 and geth v1.16.7 endpoints, hash recomputed from RLP) proofs from rpc.mevblocker.io and public-eth.nownodes.io give "
 "wasmModuleRoot 0xc10cd7ec...dc97 for both rollups and latestConfirmed 0x12405354...9b5b (Arbitrum One) and 0x18522281...557b (Robinhood Chain). The AssertionCreated logs (Ethereum blocks 26,482,512 and 26,482,516) hash to those values by "
 "keccak(parent, keccak(abi.encode(afterState)), inbox accumulator), and the block hashes inside equal keccak of the RLP of L2 headers 526,997,399 and 121,931,016, whose extra data is the send root. Arbitrum One's header is served alike by the rc.9 arm64 node, "
 "a go1.25.12 amd64 build at publicnode and drpc. The researcher's three assertions (0x8b490600..., 0x1b88ef2c..., 0x9ffa549e...) are older ones: my providers show them confirmed in parent blocks 26,526,927, 26,526,968 and 52,633,576 with L2 blocks 526,934,126, "
 "121,767,650 and 12,725,202, as stated. 64 of 64 faults planted in proofs, headers and receipts were rejected by my code. Not shown by either of us: beacon chain signatures for the finalized header. Grade A. The researcher's result agrees.")
note_r3 = (
 "Route: own trie builder and proof walk, swaps chosen by me under my own confirmed blocks. Arbitrum One: swap 0x4c7f9986...43ac in block 526,997,369, 30 blocks below confirmed block 526,997,399; 31 headers hash and link to the committed hash; the receipts "
 "root rebuilt from 5 receipts equals the header; storage proofs from arb1.arbitrum.io at the swap block and at the confirmed block give slot0 price 0x1887a12d08eac1db2c4458da78, tick 64000 and liquidity 0x14b5e08146 for pool 0x80c735c5...f500, equal to the Swap "
 "event. The event's fee 625 equals calculateSwapFee(125, 500) of src/libraries/ProtocolFeeLibrary.sol:38-46 on the proven slot0 fee fields. publicnode and drpc serve the same swap block hash. Elysium: swap in block 12,892,342, 12 below confirmed block 12,892,354; "
 "13 headers link; 7 receipts rebuild the root; slot0 and liquidity of pool 0xd17d4e22...f926 proven at both blocks equal the event. PoolManager code hashes e4b2759e... and bb5fb209... are in the proven accounts, code length 24,009. "
 "Grade A for both, with one limit for Elysium: the party that confirmed the assertion is the chain's own single validator, so the parent chain record shows what the operator posted. It does not show that anyone else could have objected. The researcher's result agrees.")
note_r3b = (
 "Same limit met from my side: rpc.mainnet.chain.robinhood.com serves state for about the newest 100 blocks only (a proof 10 blocks back works, 128 blocks back fails). Under my confirmed block 121,931,016 the swap sits in the confirmed block itself and the "
 "receipts root rebuilt from 62 receipts equals the header, which ties price, tick and liquidity of the Swap event to the assertion. Storage was proven only at block 126,589,423 for five pools, each equal to its newest Swap event; that block is not yet under a "
 "confirmed assertion. Grade D for storage and A for the event words, as the researcher graded. Agrees.")
note_c9 = (
 "Regraded. As written this item is grade D by the rule of the depth standard: the expected words come from the unit's own Python function and its own BigInt copy, no outside test is named, and the module run is the unit's rebuild, tied to the shipped "
 "binary by a body comparison that ignores address constants. The claim itself now stands at grade B on this verifier's evidence: the shipped bodies run in V8 and in a second engine, with 300 of 302 Ethereum reference tests and the library's own "
 "test operands agreeing. My fault measure on the shipped bodies (134 of 166) is close to theirs on the rebuild (133 of 214) and has the same main class of survivors, stack slot stores.")
note_c5 = (
 "Step 3 on the harness this unit leaned on most, scripts/wasmdis.py. I planted faults of kinds the researcher did not plant (they planted single opcode changes) in an in-memory copy of replay.wasm and judged them with their norm and same functions "
 "against their go1.25.9 build. Caught: 273 of 273 across seven kinds (small constant minus one, memory offset plus 8, local index, branch depth, call target, return address resume point, br_table entry). Missed: 4 of 4 faults that move a constant inside "
 "the data address range to another address (AddMod, Exp, Reciprocal twice), and by construction any change of static data content. The unit declares this limit. Grade B stays: the outside check is a second build of the checksum-verified source, and the "
 "controls with another compiler and another library version report real differences between builds. Agrees.")

out = {
 "unit": "arbitrum-family",
 "verdicts": [v0, v1],
 "clearedSpotChecks": [
  {"check": C[5], "agrees": True, "note": "R1. " + note_r1},
  {"check": C[0], "agrees": True, "note": "R2, with cleared item 1. " + note_r2},
  {"check": C[3], "agrees": True, "note": "R3, with cleared item 2. " + note_r3},
  {"check": C[4], "agrees": True, "note": note_r3b},
  {"check": C[9], "agrees": True, "note": note_c9},
  {"check": C[6], "agrees": True, "note": note_c5},
 ],
 "leads": [
  {"chainIds": [99901], "lens": "L6",
   "question": "The Elysium rollup owner cut confirmPeriodBlocks from 483,840 to 86,400 HyperEVM blocks in block 50,992,114 (2026-11-11 16:03:39 UTC, transaction 0xcbc80a1d59c4adcb53853ecc0fa2384c98ebae2a71f546744643d0231b364b25, Safe 0xc030cee9e03a6dfbda0a817c8bdb4ba44d6d61d0 with 4 of 11 owners, no delay). Does any delay, notice or lower bound apply to a further cut, and who are the eleven owners?",
   "why": "The time between a wrong assertion by the single validator and its confirmation is all a monitor has to react. It is now 23.6 hours while the chain's documentation says about 5.5 days, and the source lets the owner set any value above zero. Defence: alert on ConfirmPeriodBlocksSet, ValidatorAfkBlocksSet and any OwnerFunctionCalled log of 0x508C173dFe5F737B3493195Bf785d71fA76fD217, and read confirmPeriodBlocks() at deployment expecting 86400.",
   "priority": "medium"},
  {"chainIds": [999, 99901], "lens": "L5",
   "question": "rpc.hyperliquid.xyz/evm and rpc.hypurrscan.io answer eth_call with a historical block tag from the newest state: both return 86,400 for confirmPeriodBlocks() of 0x508C173dFe5F737B3493195Bf785d71fA76fD217 at blocks 48,957,737 and 50,823,682, where the AssertionCreated logs and hyperliquid.drpc.org give 483,840. Which earlier results of this review for chain 999 and for the Elysium rollup rest on an eth_call or eth_getStorageAt at a named HyperEVM block from these two endpoints?",
   "why": "Evidence recorded as read at block N from these endpoints describes the head at the time of the call. A value that changed later was then read wrong without any error. Defence: take historical HyperEVM values from logs or from an archive endpoint, and test each endpoint once with this call before trusting a block tag.",
   "priority": "medium"},
  {"chainIds": [42161, 4663, 99901], "lens": "L1",
   "question": "Extend scripts/wasmdis.py of this unit so that a constant inside the data address range is compared by the bytes it points to in each module (32 bytes at each of the 90 such sites in uint256, then the sites in the 33 handler, memory and jump analysis bodies), and rerun the comparisons. Then run Memory.Set, Set32, Resize, GetCopy, GetPtr, Copy and codeBitmapInternal of the shipped replay.wasm in place with the export copy made by arbitrum-family.verify/r1_patch.py.",
   "why": "4 of 4 planted faults that move such a constant to another address pass the body comparison. This verification ran the shipped uint256 routines and the 25 handlers with the shipped data, which closes the gap for them; the memory routines and the jump destination analysis of the shipped binary have been compared and have never been run.",
   "priority": "low"},
  {"chainIds": [42161, 4663, 99901], "lens": "L1",
   "question": "Two planted carry faults in the shipped body of uint256.Reciprocal (an or changed to an and at body offsets 7042 and 10287, after an i64.load and before an i64.and) execute for every modulus of four limbs and change no MULMOD result in 2.3 million vectors. Read mod.go at v1.3.2 lines 17 onward against the body and say whether the changed carry can ever differ, and if it can, build the modulus that makes it differ and add it to the vectors.",
   "why": "If the carry differs only when an intermediate limb is all ones, random and patterned moduli reach it with a chance near 2^-64, so neither this verification's vectors nor the unit's would notice a wrong result there. MULMOD with a modulus at or above 2^192 takes this path (src/libraries/FullMath.sol:24 always does, with modulus 2^256-1). The body comparison against the compiler's output is what covers it today.",
   "priority": "low"},
 ],
 "replication": {
  "disagreements": 0,
  "faultPlanted": "In an in-memory copy of replay.wasm, a constant inside the data address range moved by 8 bytes in uint256 AddMod, Exp and Reciprocal (4 sites), judged by the researcher's scripts/wasmdis.py against their go1.25.9 build. Seven other kinds were planted beside it (273 faults).",
  "faultCaught": False,
  "faultNote": "0 of 4 address constant faults are reported, a limit the unit declares; 273 of 273 faults of the seven other kinds are reported. Execution of the shipped bytes by this verifier covers the address constants for the uint256 routines and the 25 handlers.",
  "regrades": [
   "cleared[9] (edge vectors on the local module): B as graded becomes D as written, because the expected words are the unit's own two references and the module is the unit's rebuild; the claim stands at B on this verifier's run of the shipped bodies against Ethereum reference tests.",
   "finding[1] impact: D for all Elysium values becomes A for four of them (machine root, required stake, challenge manager, confirm period), which sit in AssertionCreated log data inside receipts tries that recompute to HyperEVM header roots; the validator list, whitelist flag and validatorAfkBlocks stay D.",
   "cleared[1], cleared[2], cleared[3], Elysium legs: A kept for the tie to the parent chain; noted that the confirming party is the operator's single validator, so the record is not a statement by anyone outside the operator.",
   "cleared[0], cleared[5], cleared[6], cleared[7]: A and B kept."
  ],
  "replications": {
   "R1": {"target": "cleared[5], cleared[6], cleared[9]", "agrees": True, "grade": "B", "vectors": 2325535, "referenceTests": {"run": ref["total"], "match": ref["match"], "skipped": 2, "different": 0}, "libraryTestVectors": 3399,
          "secondEngineVectors": eng["run"], "faults": {"planted": 166, "caught": 134, "neverExecuted": 5, "executedNoEffect": 27}},
   "R2": {"target": "cleared[0], cleared[1]", "agrees": True, "grade": "A", "ethereumBlock": 26528528, "l2Blocks": {c: [v for v in a[c]["l2"].values() if isinstance(v, dict)][0]["number"] for c in a}, "faults": {"planted": f23["planted"], "caught": f23["caught"]}},
   "R3": {"target": "cleared[3], cleared[2], cleared[4]", "agrees": True, "grade": "A for 42161 and 99901, D for storage on 4663", "swapBlocks": {c: r3[c]["swapBlock"] for c in r3}, "confirmedBlocks": {c: r3[c]["confirmedBlock"] for c in r3}},
  },
 },
}
BAD = ["—", "–", "crucial", "robust", "landscape", "highlight", "underscore", " key ", "**"]
txt = json.dumps(out, ensure_ascii=False)
for b in BAD:
    assert b not in txt.lower(), b
json.dump(out, open("../arbitrum-family.verdicts.json", "w"), indent=1, ensure_ascii=False)
print("written", len(txt), "chars")
