import json, os
R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
f = json.load(open(os.path.join(R, 'results', 'final_numbers.json')))
celo = json.load(open(os.path.join(R, 'results', 'celo_statistics.json')))
bt = json.load(open(os.path.join(R, 'results', 'branch_table.json')))
nets = f['networks']
summary = ("No break of any of the four invariants was found by this unit on unmodified src/. 4,832 targeted probe calls "
           "(4,700 main + 132 supplement; z3 models, constructions and structured search covering every reachable branch of "
           "holiman/uint256 v1.3.2 and v1.2.4 behind DIV, MOD, SDIV, SMOD, MULMOD, MUL, SIGNEXTEND, SAR, SHL, SHR, BYTE and bor's "
           "MULMOD memo) returned the specification's value on every Go-family endpoint that answered: Avalanche, Arbitrum One, "
           "BNB Smart Chain (2 builds), Polygon (5 unpublished bor builds), Celo (geth and reth backends, routed per call), "
           "Robinhood Chain (3,792 cases before HTTP 429) and Elysium (2,030 cases, the rest rate-limited). No candidate, no lead.")
clean = [
 {'surface': 'Knuth long division in uint256 udivrem (normalisation shift, quotient-digit estimate and its single correction, add-back, overflow digit) behind DIV/MOD/MULMOD at FullMath L35/L48/L62/L67/L73/L112, UnsafeMath L14/L26, SqrtPriceMath L43/L52/L96/L104/L209, TickMath L104, Pool L580',
  'method': 'z3 bit-vector model of the iteration solved with the site reachability constraint (51 models of 183 queries) plus port-confirmed constructions through getAmount0Delta, getNextSqrtPrice*, mulDiv(RoundingUp), divRoundingUp, simpleMulDiv and getSqrtPriceAtTick; python exact integers vs anvil vs eth_call with state override',
  'cases': 'add-back: 463 distinct cases (DIV: 240 two-limb, 22 three-limb, 37 four-limb; MOD: 39/13/22; MULMOD: 97 two-limb, 97 three-limb); correction 684+130+72 (DIV); overflow digit 65+44 (DIV), 126+117 (MULMOD); all answered in agreement on anvil, Avalanche, Arbitrum, BSC, Polygon (each of 5 builds), Robinhood, Celo; Elysium 97/240 etc. 18,629 of 887,272 positive ticks take the add-back at TickMath L104 (port scan)',
  'negativeControl': 'model with add-back removed: 351 cases change; correction removed: 289; overflow digit off by one: 223; z3 at 4-bit limbs proves every add-back input is wrong without the add-back (unsat) and the right model exact; z3 at 64-bit limbs on 559 concrete add-back windows of the case set: 0 failures; corrupted expectation reported on anvil and Avalanche'},
 {'surface': 'Barrett reduction (Reciprocal + reduce4) behind MULMOD: modulus 2^256-1 at FullMath L24 and four-limb denominators n1 +- amount*P at FullMath L48/L112',
  'method': 'predicates derived from mod.go (for 2^256-1 the reciprocal is exactly 2^256), z3 and constructions under the caller forms; every four-limb modulus built exactly as n1 + amount*P through getNextSqrtPriceFromAmount0RoundingUp',
  'cases': 'modulus 2^256-1: add-m 147, one extra subtraction 123, two 48; general modulus: add-m 45, x1 163, x2 2 (+10 supplement), power-of-two modulus 138, final decrement 16, r2 saturation 166, m[3]==1 doubling 78; agreement on all endpoints that answered',
  'negativeControl': 'Barrett limited to one final subtraction: 24 cases change, to none: 184. NOT exposed (0 cases): removing the r+=m step and removing the Reciprocal final decrement; both appear neutral in the port, so those two branches are covered only by agreement of the calls that take them'},
 {'surface': "bor (Polygon) MULMOD reciprocal memo core/vm/mulmod_memo.go:55-66 and switch dispatch interpreter_dispatch.go:134-143, on FullMath L24 followed by L48/L112",
  'method': 'calls whose single execution contains miss/hit/switch-back sequences with denominators sharing the top limb, the low limb or three limbs with 2^256-1 (computeSwapStep, getNextSqrtPriceFromAmount0RoundingUp); run until each of the 5 live builds answered',
  'cases': 'memo hit 415 (L24) + 526 (denominator) cases, miss 2,089 + 785; all 1,021 rare-subset cases answered in agreement by each of 10da891d4169, 1e6d300eaca7, c7de5655ad3b, 1fb8158d19b7, ac523db4cc40; 25,921 agreeing answers in total; model of the published source with the memo kept across 4,700 calls in 3 orders: 0 mismatches',
  'negativeControl': 'memo comparing only the top limb: 21 cases change; only the low limb: 49; never refreshed: 635'},
 {'surface': 'udivrem2by1 / one-limb divisors (1e6, 1e6-fee, numTicks, prices below 2^64), MUL limb carries (FullMath L21/L75/L82-99, TickMath L80-100/L142-225)',
  'method': 'structured search; exact integers vs anvil vs networks', 'cases': 'fix-up branch 173 (DIV) + 48 (MOD) + 24 (MULMOD) cases; MUL at 83 probe sites with every carry tag',
  'negativeControl': 'no up-fix: 66 cases change; no down-fix: 1,622; MUL dropping one carry: 749'},
 {'surface': 'SDIV/SMOD on ticks (TickBitmap L24-26/L57/L64, Pool L577-578, TickMath L41/L48), SIGNEXTEND (indices 1, 2, 15), SAR (8, 128, 255), SHL/SHR (all counts 0..255), BYTE (0..31)',
  'method': 'direct z3 on the compress predicates, all 256 shift counts through flipThenNext, all single-bit BitMath inputs, packing and cast edges; first-operand ranges measured over 16,894 candidates',
  'cases': 'SDiv negative/positive 334, SMod negative 314, SAR 255: 471, SIGNEXTEND 56 probe sites; full agreement on anvil, Avalanche (v1.2.4 code paths), Arbitrum, BSC, Polygon, Celo; partly on Robinhood and Elysium',
  'negativeControl': 'SDIV rounding to minus infinity: 160 cases change; SMOD with divisor sign: 102; SAR without sign fill: 599; SIGNEXTEND without high fill: 51; BYTE reversed: 1,090'},
 {'surface': 'published holiman/uint256 v1.3.2 (a17fcfb6f8b0) and v1.2.4 (f24ed59bea89) source against the specification on the src/ operand domain',
  'method': 'limb-level python port run under the probe bytecode', 'cases': '16,894 distinct candidate calls, 0 mismatches; 1,260,000 opcode-level comparisons, 0 mismatches; all 887,272 ticks and 32,767 tick spacings at op level',
  'negativeControl': 'the same port with each planted fault produces mismatches (see above); unmodified port: 0'},
]
residual = [
 'Block producers of all seven networks were not exercised: eth_call reaches RPC nodes only (nitro sequencers of Arbitrum One, Robinhood Chain, Elysium; Polygon and BSC validators; Celo producer; Avalanche validators, where at least the RPC node is the published avalanchego 1.15.3).',
 'Polygon: the five answering bor builds are unpublished; the memo persists across the transactions of a block in production, which eth_call (fresh EVM per call) cannot reproduce; checked on the published source model only.',
 'Celo: answers cannot be attributed to the geth or reth backend (proxyd routes each call); about 7,400 of 59,209 answers are expected from geth; a rare-subset case missed geth with probability about 0.9 %, the other cases about 57 %.',
 'Robinhood Chain: 908 cases (ids 3792-4699: BitMath, part of the bitmap sweep, packing/cast and zero-division cases) not run after HTTP 429; Elysium: 2,670 calls refused by rate limit; the 132 supplementary calls were not sent to Arbitrum, Robinhood, Elysium.',
 'Arbitrum One: run r1 retried 24 batches after HTTP 429 before the runner was changed to stop on refusal; an earlier Robinhood run also retried transport errors whose codes were not recorded.',
 'Two engine branches have no negative control with teeth: reduce4 r+=m and the Reciprocal final decrement (planted faults changed no result).',
 'z3: 88 of 183 Knuth queries timed out; universal statements decided only at 4-bit limbs (4 of 14 timed out at 6 bits).',
 'Out of lens, seen in bor v2.13.0-beta2: core/vm/keccak_cache.go and instructions.go:264-304 memoise KECCAK256 of 64-byte inputs (mapping slots) in a shared bounded cache, and ecrecover_cache.go; not traced here; engine-map/src lacks these files and mulmod_memo.go, interpreter_dispatch.go, uint256 div.go.',
]
out = {'unit': 'arith-go', 'cycle': 47, 'invariant_break': None, 'summary': summary, 'candidates': [], 'leads': [], 'clean': clean, 'residual': residual,
       'rebuilt_or_kept': 'work directory did not exist: everything built in this run; inputs of other units limited to the files named in the brief (uint256.go and mod.go refetched and byte-identical)',
       'numbers': f, 'celo_statistics': celo, 'branch_table_rows': len(bt['rows']), 'branch_table': 'results/branch_table.json',
       'case_files': {'main': 'results/cases_v1.jsonl sha256 0676e5aa64e860a7edb28a759e133d3210fa6686f3cdc5b11bd38acf691f0292', 'supplement': 'results/cases_extra.jsonl (102 + 30)'},
       'seeds': {'selftest_port': 47047, 'xcheck_spec': 4701, 'gen_knuth_z3': [4722, 4723], 'gen_cases': 4747, 'gen_backsolve': 4750, 'gen_barrett_general': 4771, 'label': 4760},
       'commits': {'holiman/uint256 v1.3.2': 'a17fcfb6f8b0245533928fa96aace2cd4c2e9b18', 'holiman/uint256 v1.2.4': 'f24ed59bea89c23941cf073aeb3f702514f3b371',
                   '0xPolygon/bor v2.13.0-beta2': '6976194f9eef8bee1613b8964f72169ae9dbfb66', 'OffchainLabs/go-ethereum': '0e446032d5b559aae5f45b4a49a630d17dabdcd6',
                   'bnb-chain/bsc v1.8.2': '54afaff4da31ac9e49ba646a4f65104edac5a2f3', 'celo-org/op-geth celo-rebase-19': 'c69d62ac387bd3f90e76ce13702cf3f781ec0faa',
                   'ava-labs/libevm': 'd398bc4dbe412582a1eef24dee3262cab510777c'},
       'commands': 'see RESULT.md section 9'}
json.dump(out, open(os.path.join(R, 'RESULT.json'), 'w'), indent=1)
print('RESULT.json written', os.path.getsize(os.path.join(R, 'RESULT.json')))
