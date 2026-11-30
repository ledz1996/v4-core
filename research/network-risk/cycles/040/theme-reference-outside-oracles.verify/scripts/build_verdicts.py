"""Builds ../theme-reference-outside-oracles.verdicts.json from the outputs in out/."""
import json, os, re
V = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
R = json.load(open(os.path.join(V, '..', 'theme-reference-outside-oracles.research.json')))
ALL = R['findings'][0]['chainIds']
C = R['cleared']

fact = (
 "Route other than the researcher's. I downloaded the 476 old VM test files and the 706 filled state test files again and ran every test whose code holds MULMOD or ADDMOD on a go-ethereum node "
 "(Geth/v1.17.8-stable-a5790770 at docs-demo.quiknode.pro, debug_traceCall with state overrides at block 26529513, hash 0x97ff6c49e63927acd29b999084e189a95a178dfb7b450418cdf8b5678cf86761), reading the operands from the node's stack at each step. "
 "32 old VM tests and 297 state test cases were traced with no error. MULMOD ran 164 times: with modulus 2^256-1 never, with modulus 0 in 43, with the top bit of the modulus set in 4, with a product above 2^256 in 17. "
 "The distinct moduli are 0, 2, 3, 5, 100, 128 and 2^256-3. These are the researcher's numbers, reached with a production client in place of pyevm.py and the execution specification. "
 "The cited mulmodFiller.yml holds 16 mulmod expressions with moduli 2, 3, 5, 100, 2^256-3 and 0. A text scan of 1,394 fillers finds a mulmod expression only in mulmodFiller, twoOpsFiller and divByZeroFiller. "
 "I looked for a source that contradicts the claim. The benchmark tests of ethereum/execution-specs run MULMOD with one modulus of 129 bits and with random moduli of 63 to 255 bits; the constant 2^256-1 there is a factor and never the modulus. "
 "The inherited statement about the library under revm holds: the ruint changelog lists for 1.21.0 of 2026-10-20 a mul_mod path for a 2^BITS-1 modulus (#647) and afterwards the fix of a wrong mul_mod result (#681), and crates.io shows 1.21.0 yanked and 1.21.1 published on 2026-10-23. "
 "Limits. Neither the researcher nor I read stRandom, stRandom2, stArgsZeroOneBalance, stZeroKnowledge or the Python tests outside the one benchmark file, so the claim stands for the files fetched. "
 "Client libraries carry their own tests for this modulus: holiman/uint256 v1.3.2 shared_test.go has three ternary cases with modulus 2^256-1, and ruint v1.21.1 modular.rs tests (a, MAX) and MAX*MAX mod MAX. "
 "Grade of the census after my run: [B], three interpreters that share no code agree (pyevm.py, the execution specification, go-ethereum)."
)
code = (
 "src/libraries/FullMath.sol:24 reads let mm := mulmod(a, b, not(0)) and line 25 builds prod1 from it. Line 27 requires denominator > prod1. Line 31 returns div(prod0, denominator) when prod1 is 0; the finding gives line 28 for this branch. "
 "Lines 48 and 112 are the two mulmod(a, b, denominator) calls. src/libraries/SqrtPriceMath.sol:250-252 calls mulDiv and mulmod for amount1, src/libraries/SwapMath.sol:51 opens computeSwapStep, "
 "src/libraries/Pool.sol:362 calls it inside the swap loop and src/PoolManager.sol:368 is _accountDelta. I looked for a guard between a wrong MULMOD word and the booked delta and found none that would stop it: "
 "the require at FullMath.sol:27 bounds prod1 only, the toInt128 casts at Pool.sol:455 and 459 bound the size only, and the delta count check at PoolManager.sol:112 is satisfied by settling the wrong amount. "
 "So a client with that fault would let any account trade against wrong amounts in pools without hooks, as the finding says, and no such client is known. "
 "My own runs show the path is exercised and correct on the clients tested: 14,585 battery vectors with modulus 2^256-1 agree on go-ethereum's and evmone's integer libraries and on go-ethereum and reth nodes, "
 "and 1,978 one step swaps through the PoolManager runtime equal v4math.py on both clients."
)
corr = (
 "Three corrections, none changes the verdict. First, the 256 bit branch of mulDiv is at FullMath.sol:31; the finding says line 28. "
 "Second, the sentence that the review's battery is the only test that gives a signal is too wide. It holds among the tests this review runs and the Ethereum tests fetched. "
 "The integer libraries of go-ethereum and revm test the modulus 2^256-1 in their own unit tests, which is where a client team would first see such a fault. "
 "Third, the gap in the reference tests is wider than MULMOD. A SIGNEXTEND fault that I planted (byte index 2 or 15, sign bit set, a higher bit already set, which is the shape of src/types/Slot0.sol:49, src/types/BalanceDelta.sol:69 and src/types/BeforeSwapDelta.sol:35) "
 "passes the old VM tests, the state test fillers and the step comparison with the specification, and only the battery notices it (964 vectors). The title should say that the reference tests miss operand shapes the PoolManager uses, with MULMOD by 2^256-1 as the first example. "
 "The actor value operator is right: the hazard needs a faulty client release run by the node operators, and no ordinary account can bring that about."
)
src = [
 {"url": "https://raw.githubusercontent.com/ethereum/legacytests/master/src/LegacyTests/Cancun/GeneralStateTestsFiller/VMTests/vmArithmeticTest/mulmodFiller.yml", "supports": "Fetched 2026-11-30: 16 mulmod expressions, moduli 2, 3, 5, 100, 2^256-3 and 0, none 2^256-1."},
 {"url": "https://raw.githubusercontent.com/ethereum/execution-specs/master/tests/benchmark/compute/instruction/test_arithmetic.py", "supports": "Benchmark tests: MULMOD arguments end in the modulus 0x100000000000000000000000000000033, and test_mod_arithmetic uses moduli of 63, 127, 191 and 255 bits; 2^256-1 is the fixed factor."},
 {"url": "https://raw.githubusercontent.com/alloy-rs/ruint/main/CHANGELOG.md", "supports": "1.21.0 of 2026-10-20: optimize mul_mod for a 2^BITS-1 modulus (#647). Later entry: wrong mul_mod result when the product's top limbs equal the modulus's (#681)."},
 {"url": "https://crates.io/crates/ruint", "supports": "Version history: 1.21.0 published 2026-10-20 and yanked, 1.21.1 published 2026-10-23."},
 {"url": "https://raw.githubusercontent.com/alloy-rs/ruint/v1.21.1/src/modular.rs", "supports": "Line 121: the end-around carry path for modulus MAX. Lines 387 to 404: the library's own tests with modulus MAX."},
 {"url": "https://sum.golang.org/lookup/github.com/holiman/uint256@v1.3.2", "supports": "Hash h1:a9EgMPSC1AAaj1SZL5zIQD3WbwTuHrMGOerLjGmM/TA= of the module whose shared_test.go holds three ternary test cases with modulus 2^256-1 and which recomputed the battery here."},
 {"url": "rpc: https://docs-demo.quiknode.pro debug_traceCall at block 26529513", "supports": "Operand census by go-ethereum: 164 MULMOD executions in the fetched tests, none with modulus 2^256-1 (research/network-risk/cycles/040/theme-reference-outside-oracles.verify/out/f0_census.json)."},
 {"url": "src/libraries/FullMath.sol:24", "supports": "mulmod(a, b, not(0)) on every mulDiv call."},
]
n1 = (
 "Route: no interpreter and no endpoint of the researcher. (a) Every arithmetic vector was recomputed from its operands with holiman/uint256 v1.3.2, go-ethereum's integer library, called as core/vm/instructions.go of tag v1.17.9 calls it, "
 "and with intx v0.13.0 called as evmone v0.15.0 instructions.hpp does: 184,874 of 184,874 words equal the battery's expected word on both, 14,585 of them MULMOD with modulus 2^256-1. "
 "(b) The dispatcher bytes and calldata were sent by eth_call with a code override to Ethereum nodes: Geth/v1.17.9 at blockpi (block 26529411) and reth/v2.10.0 at blastapi (block 26529382) each return 185,529 of 185,529 expected words, as does a third run at stakely. "
 "My harness measured: 12 of 12 faults planted in the reference functions are seen by the library route, two of them by a single vector each (SDIV and SMOD of -2^255 by -1). It cannot catch a wrong expected word for a JUMPI, KECCAK, MCOPY or CALLDATALOAD vector (655 vectors, covered by the node runs only) or an operand shape absent from the vector set. "
 "Grade I give: [B], four implementations that share no code with evm.py or with each other agree. The node runs alone would be [D]: the client string is self reported, and stakely answered web3_clientVersion with three different strings in this session. "
 "The researcher's result (185,529 of 185,529 under the execution specification) agrees."
)
n2 = (
 "Route: go-ethereum in place of the specification, and a driver, token stubs, hook stubs and a script generator written fresh. For 160 scripts (80 generator seeds, each run once unsettled and once with exact settlement; 61 runs end with unlock returning normally) "
 "the debug_traceCall struct log of Geth/v1.17.8 at docs-demo.quiknode.pro (block 26529410) was compared with the pyevm.py trace at every step: depth, pc, opcode and the whole stack, with the GAS word taken from the node. "
 "1,598,219 steps, 0 divergences, and the returned bytes equal on go-ethereum and on reth/v2.10.0. The runtime bytes are the deployed ones: their keccak256 with the immutable set equals the code hash 0x785f1014... proven by Merkle proof against the state root of block 26529596, a header that go-ethereum and reth providers both serve. "
 "What the sample cannot show: of the 10,418 instruction positions and 387 JUMPI that a linear sweep of the runtime finds, 1,828 positions and 52 JUMPI were never executed, 181 JUMPI went one way only, 25 seeds longer than 30,000 steps were skipped, and gas limits were never reached. "
 "My harness measured: of 22 faults planted in a copy of pyevm.py in memory, 14 are caught on 24 traces, 1 was an equivalent mutant of mine, and 7 pass (MULMOD wrong only for a product that is a multiple of 2^256, TLOAD without the address, overlapping MCOPY, SHR count of 256 or more, DIV by zero, RETURNDATACOPY bounds, a write in a static call). "
 "A trace comparison on the PoolManager sees an opcode fault only on operands the PoolManager produces. Grade I give: [B] for the trace agreement, [A] for the identity of the bytes. The researcher's result (455 scripts identical to the specification, none different) agrees."
)
n3 = (
 "Route: the solc 0.8.26 output of the source itself executed by two clients, in place of quoted test values and fresh arithmetic. out/TickMathTest.sol (metadata source hashes equal keccak256 of src/libraries/TickMath.sol, BitMath.sol, CustomRevert.sol and src/test/TickMathTest.sol) was called through eth_call with code overrides: "
 "getSqrtPriceAtTick equals v4math.py on all 1,774,545 ticks and reverts on 6 inputs outside them, on reth/v2.10.0 and on Geth/v1.17.9 (block 26529425); getTickAtSqrtPrice equals v4math.py on 783,620 prices on reth and 207,065 on go-ethereum (each tick price, one below, one above, and 20,000 random prices). "
 "2,500 pools with one position and one swap built to run exactly one computeSwapStep went through the PoolManager runtime: the tick from initialize, the BalanceDelta of modifyLiquidity and of swap, and slot0 and liquidity read back equal v4math.py in all 1,978 swaps checked, on both clients; 109 swaps and 74 liquidity additions revert on both sides as predicted. "
 "My harness measured: 11 of 11 faults planted in v4math.py in memory are caught. It cannot show: swaps that need a second step (339 scenarios skipped), fee growth and position accounting, which v4math.py does not model, and whether solc compiled the source correctly. "
 "Grade I give: [B]. The researcher's result (82 of 82 authors' vectors, no mismatch against fresh arithmetic) agrees."
)
leads = [
 {"chainIds": ALL, "lens": "L1", "priority": "medium",
  "question": "Repeat the operand census of scripts/operand_census.py for every opcode and operand shape the PoolManager runtime uses, starting with SIGNEXTEND at byte index 2 and 15 on words whose bits above the sign bit are already set (src/types/Slot0.sol:49, src/types/BalanceDelta.sol:69, src/types/BeforeSwapDelta.sol:35), SAR by 128 and 255, SDIV and SMOD in src/libraries/TickBitmap.sol, and BYTE with a computed index in src/libraries/BitMath.sol.",
  "why": "The verifier planted one SIGNEXTEND fault of that shape in a copy of pyevm.py. The old VM tests, the state test fillers of 197 files and the step comparison with the specification all passed with it; only the battery saw it, in 964 vectors. The finding of this unit names MULMOD by 2^256-1 as the one shape without outside signal. There is at least a second, so the battery is the only gate for more than one operand shape and its vector set deserves a census against the runtime's own operands."},
 {"chainIds": [1], "lens": "L1", "priority": "low",
  "question": "go-ethereum in process, not fetched here because the session's permission system refused the module download as an installation: go mod init x && go get github.com/ethereum/go-ethereum@v1.17.0 && go test with tests.StateTest and core/vm/runtime, to run the battery dispatcher, the PoolManager scripts and the filled state tests in one binary whose build is tied to state roots.",
  "why": "The verifier's go-ethereum evidence for the PoolManager traces is a node's debug_traceCall answer plus the integer library compiled locally. An in-process run would remove the node from the argument. The owner decides whether the download is acceptable."},
 {"chainIds": [1], "lens": "L1", "priority": "low",
  "question": "Replace or pin any provider that answers web3_clientVersion with changing strings before using its build string as the gate for build unchanged, no rerun owed. ethereum-json-rpc.stakely.io returned Geth/v1.17.5, Geth/v1.17.9 and Tenderly/1.0 within one hour.",
  "why": "A load balancer in front of several clients makes the recorded build string describe one request only, so a rerun can be skipped although the answering client changed."},
]
out = {
 "unit": "theme-reference-outside-oracles",
 "verdicts": [{"findingIndex": 0, "verdict": "confirmed", "severity": "low", "factCheck": fact, "codeCheck": code, "corrections": corr, "sources": src}],
 "clearedSpotChecks": [{"check": C[0]['check'], "agrees": True, "note": n1}, {"check": C[3]['check'], "agrees": True, "note": n2}, {"check": C[7]['check'], "agrees": True, "note": n3}],
 "leads": leads,
 "replication": {
  "disagreements": 0,
  "faultPlanted": "In a temporary copy of pyevm.py (tools/opdiff/pyevm.py untouched): SIGNEXTEND with byte index 2 or 15 leaves the word unchanged when the sign bit is set and a higher bit is already set. This is none of the researcher's 20 faults. It was run through their four layers with their scripts. Old VM tests: 460 pass as before, 0 new failures. State test fillers on their 197 file subset: 1,029 pass, 0 new failures. Step comparison with the specification on the same subset: 1,232,694 steps, 0 new differences, SIGNEXTEND executed 17 times. The review's own battery: 964 mismatches (SIGNEXTEND 38, SIGNEXT_CHAIN 926).",
  "faultCaught": False,
  "faultCaughtNote": "False by the unit's own preregistered criterion, which asks that each planted fault be caught by at least one outside test. The battery layer of their harness does catch it, so the fault is not in the class caught by neither.",
  "regrades": [
   "cleared[4] (harness measurement, 19 of 20 planted faults caught by the outside tests): [B] to [D]. Its only support is faults its author planted, and a fault planted by the verifier passes all three outside layers. The counts themselves were not rerun.",
   "cleared[8] (x86-64 model against this processor): stays [B], with the note that five routines ran fewer than the 100,000 cases the preregistration asked for (keccak_f 96), so observationTrue of H2 is met in part only.",
   "cleared[0], [1], [2], [3], [5], [6], [7] and the finding's impact: stay [B]. Their outside checks are outside: the Ethereum project's specification tied to 3,285 filled state roots, the authors' expected storage, the repository authors' test values, OpenSSL. Three of them are now also reached by a second route (go-ethereum and evmone libraries, go-ethereum and reth nodes). cleared[6] has one more outside check from this verification: evm.py keccak equals the safe-pysha3 library on 2,121 inputs.",
   "No item of the unit is graded [A], and none should be: nothing in it is tied to consensus. The verifier's only [A] fact is the identity of the PoolManager runtime bytes with the code hash proven against an Ethereum state root."
  ]
 }
}
p = os.path.join(V, '..', 'theme-reference-outside-oracles.verdicts.json')
json.dump(out, open(p, 'w'), indent=1)
txt = json.dumps(out)
bad = [w for w in ('—', '–', 'crucial', 'robust', 'landscape', 'highlight', 'underscore', '**') if w in txt]
bad += re.findall(r'\bkey\b', txt)[:3]
bad += re.findall(r'\bnot [^.]{1,40} but\b', txt)[:3]
print('written', p, 'style hits:', bad)
