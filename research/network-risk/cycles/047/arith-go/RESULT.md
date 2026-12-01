# arith-go, cycle 047: targeted arithmetic differentials for the Go-family engines

**No break of any of the four invariants was found by this unit on unmodified `src/`.** Every answer obtained
from a Go-family endpoint for the 4,832 targeted probe calls equals the specification; no candidate, no lead.

Work directory: `research/network-risk/cycles/047/arith-go/`. It did not exist when this run started, so nothing
was inherited from an earlier run: everything below was built and executed in this run. Kept from other units
(only the files the brief names): `engine-map/engines.json` and `engine-map/src/` (the two `uint256` files of each
pin were refetched from `raw.githubusercontent.com` and are byte-identical to the engine-map copies),
`surface-map/sensitivity.json`, `surface-map/results/SrcProbe.runtime.hex` (sha256 of the file
`fe51176b…2888`), `SrcProbe.abi.json`, and the selector README of that directory. `SrcProbe.sol` was not opened;
the probe was treated as bytecode and validated against two specifications of my own (below).

## 1. What was compared

Three evaluations of the same probe call:

| side | what it is |
|---|---|
| S1 specification | `harness/evm.py`: my own minimal EVM running the SrcProbe runtime on python integers (Yellow Paper semantics). Defines the expected return or revert bytes of every case. |
| S2 specification | `harness/srcspec.py`: the functions written again from the text of `src/libraries/*.sol`, `src/types/*.sol` (floor(a·b/d), ceilings, the tick algorithm, …) with no EVM. S1 = S2 on 9,000 random calls (904 reverting; `xcheck_spec.py 4701 300`) and on all 16,894 distinct candidates, except `compress(-8388608,-1)`: negative tick spacing with an int24 wrap, outside the domain `[1, 32767]` that `PoolManager.initialize` enforces. |
| local reference | `anvil 1.5.1` (`--hardfork cancun`), `eth_call` with the probe in a state override. |
| networks | `eth_call` with the same override at `0x…b0b0cafe` on the endpoint of `state/networks.json`, JSON-RPC batches of 16 or 24, pinned block (re-pinned when the node no longer serves it). |

A fourth evaluation is a model of the engines: `harness/u256go.py` is a limb-level transliteration of
holiman/uint256 **v1.3.2** (`a17fcfb6f8b0`: `uint256.go`, `mod.go`, `div.go`) and **v1.2.4** (`f24ed59bea89`), behind the
handlers of the five forks, with a tag on every implementation-specific branch and switches that plant faults.
It is used to (a) know which branch each operand set reaches at which opcode of the probe, (b) compare the published
source with the specification, (c) run the negative controls. `div.go` (`reciprocal2by1`, `udivrem2by1`) is not in
engine-map's copy and was fetched (identical in both versions, sha256 `41e10ab7…`).

## 2. Engine facts read in this run

* Handlers (`results/handler_groups.json`, from `core/vm/instructions.go` of each fork in `engine-map/src`): every
  arithmetic handler is a one-line call into holiman/uint256. Three structural variants: nitro
  (`pop1Peek1`/`pop2Peek1`, pointers into the stack, `instructions.go:46-232`), bsc / celo op-geth / libevm
  (copy-pop), bor. Library pins from each `go.mod`: v1.3.2 for nitro `0e446032d5b5`, bor `6976194f9eef`, bsc `54afaff4da31`,
  celo op-geth `c69d62ac387b`; v1.2.4 for libevm `d398bc4dbe41` (Avalanche). No `replace` directive touches uint256.
* **bor has a fork-specific MULMOD path** that `engines.json` does not list (it gives `instructions.go:200` only).
  Sparse clone of `0xPolygon/bor` tag `v2.13.0-beta2` = `6976194f9eef…` (excerpts kept in `src/bor-v2.13.0-beta2@6976194f9eef/core/vm/`, clone removed):
  * `core/vm/mulmod_memo.go:55-66`: a one-entry memo `(modulus, Reciprocal(modulus))` per EVM instance; for a modulus with
    `z[3] != 0` it calls `MulModWithReciprocal` with the cached reciprocal when `mm.mod == *z` (full 256-bit compare,
    line 57), otherwise recomputes. `evm.go:217-219`; `instructions.go:200-204`.
  * `core/vm/interpreter_dispatch.go` (generated): when no tracer is attached the interpreter runs `runSwitch`
    (`interpreter.go:211`) with the hot opcodes inlined; MULMOD at lines 134-143 goes through the memo, DIV/SDIV/MOD/SMOD/
    SIGNEXTEND/BYTE/SHL/SHR/SAR at lines 92-311 call the same uint256 methods as `instructions.go`.
  * FullMath L24 (`mulmod(a,b,not(0))`) and L48/L112 with a denominator ≥ 2^192 go through that memo on Polygon.
    Inside one `computeSwapStep` the sequence is miss(2^256-1) … hit … miss(denominator) … hit … miss(2^256-1).
  * Out of my lens, recorded for the coordinator: the same tree has `core/vm/keccak_cache.go` and
    `instructions.go:264-304` (a shared, bounded memo of KECCAK256 over 64-byte inputs, i.e. mapping-slot hashing, keyed
    by the full 64 bytes in the published source) and `ecrecover_cache.go`; they are consulted only when
    `evm.Config.Keccak256Cache != nil`, which I did not trace to the `eth_call` path.
* The Polygon endpoint answered from **five** bor builds, none published: `10da891d4169`, `1e6d300eaca7`, `c7de5655ad3b`,
  `1fb8158d19b7`, `ac523db4cc40` (engine-map saw three). One batch is always served by one build.
* Robinhood and Celo endpoints route each call of a batch separately (first and last `web3_clientVersion` of one batch
  differ). On Celo (proxyd, header `x-proxyd-cache-status`) answers come from `reth/v2.2.0-74cc8bb` and
  `Geth/v0.1.0-untagged-c7ed55b8`; the geth share of the interleaved version probes was 4-12 % at pinned blocks and 15-17 % at
  `latest`. A single answer cannot be attributed to a backend.

## 3. Branches, operand predicates, reachability

Sites are those of `sensitivity.json`; probe program counters come from the traces of `evm.py`.

| kernel | implementation-specific branches (v1.3.2 line; v1.2.4 where different) | operand predicate | reached from `src/` by |
|---|---|---|---|
| `Div` 583 / `Mod` 605 [590] early exits | `y==0 or y>x` → 0; `x==y` → 1 (0); `x` fits 64 bits → native | as written | every DIV/MOD/SDIV/SMOD site; `compress`, `tickSpacingToMaxLiquidityPerTick` (signed part), BitMath L45, ProtocolFeeLibrary L44 stay on the 64-bit path |
| `udivrem` 520 [509] | `dLen` 1..4; shift 0 / 1..62 / 63; `uLen` 2..7; `uLen<dLen` | limbs of divisor and dividend | FullMath L35, L62, L67, L73; UnsafeMath L14, L26; SqrtPriceMath L43, L52, L62, L96, L104, L209; TickMath L104; Pool L580 |
| `udivrem2by1` div.go:19 | `r > ql` → q−1; `r >= d` → q+1 | one-limb divisors and every Knuth digit | 1e6, 1e6−fee, numTicks, prices < 2^64 |
| `udivremKnuth` 481 | (i) `u2 >= dh` → q̂ = 2^64−1; (ii) one correction when `q̂·dl > r̂:u0`; (iii) add-back when the borrow exceeds `u2` | (i) partial remainder with top limb = dh (only after the first digit; never for 4 limbs); (ii),(iii) on the normalised window: add-back ⇔ q̂c·d > window. Two classes: estimate two too large (correction and add-back; needs dh≈2^63, dl≈2^64, q̂≥~0.9·2^64) and three-by-two estimate one too large (no correction, add-back; needs ≥ 3 limbs) | 2-limb: prices in [2^64,2^128) as modulus (FullMath L48/L112) or divisor (SqrtPriceMath L209, TickMath L104), liquidity as divisor (SqrtPriceMath L96/L104, UnsafeMath L26) or modulus (L97/L105); 3-limb: prices ≥ 2^128, denominators n1 ± amount·P; 4-limb: denominators ≥ 2^192 (L35), `product / amount` with amount ≥ 2^192 (L43) |
| `MulMod` 720 [688] | zero operand; `m[3]!=0` → `Reciprocal` + `reduce4`; product < 2^256 → `Mod`; else `udivrem` over 8 limbs | as written | L24 always Barrett; L48/L112/SqrtPriceMath L252 by denominator size |
| `Reciprocal` mod.go:17 | power of two (31); `yh == 0x80000000` (56); `r1`/`r2` saturation (72, 103); final decrement (288); `p<0` doubling (302, only `m[3]==1`); `p>0` shift | bit patterns of the modulus | every 4-limb modulus m is exactly reachable as `n1 + amount·P` of SqrtPriceMath L47: P odd in [MIN_SQRT_PRICE, min(2^63, m>>96)), L = m·(2^96)^-1 mod P, amount = (m − L·2^96)/P (165/165 constructions confirmed) |
| `reduce4` mod.go:334 | borrow → `r += m` (440); 0..3 final subtractions (450) | for m = 2^256−1 the reciprocal is exactly 2^256 (limbs `[0,0,0,0,1]`), so q3 = ⌊x/2^256⌋: add-m ⇔ limb 4 of a·b is zero and a·b ≥ 2^320; one more subtraction ⇔ low256 + high256 ≥ 2^256−1 | L24 with any a, b; general m: L47/L71 form a = L<<96, b < 2^160 |
| `Mul` 386 [373] | limb carries (`umulHop`, `umulStep`, three carries into limb 3) | — | FullMath L21, L75, L82-99; TickMath L80-100, L142-225 |
| `SDiv` 789 / `SMod` 665 | four sign paths, then `Div`/`Mod` | operands are sign-extended int24: \|x\| ≤ 2^23 | TickBitmap L24-26, L57, L64; Pool L577-578; TickMath L41/L48 |
| `ExtendSign` 1260 [1289] | v1.3.2: index > 30 → identity, else word index 0..3; v1.2.4: index > 31 → identity, else mask | index | only indices 1, 2, 15 occur |
| `Lsh`/`Rsh`/`SRsh` 1042/1075/1110 [1008/1067/1128] | v1.3.2: 0, ≥192, ≥128, ≥64, <64; v1.2.4: multiples of 64, >192, >128, >64, <64; handlers: SHL/SHR ≥ 256 → 0, SAR > 256, SAR = 256 | shift count | SHL/SHR: every count 0..255 occurs (bitPos, BitMath); SAR: only 8, 128, 255 |
| `Byte` 1187 [1223] | index ≥ 32 → 0; limb 0..3 | index | BitMath L22, L45: 0..31 |
| bor memo | hit / miss / narrow modulus bypass | previous full-width modulus of the same EVM | L24 followed by L48/L112 with a 4-limb denominator |

Not reachable from the `src/` sites (first operands observed over all 16,894 candidates,
`results/coverage.json:first_operand_ranges_over_all_candidates`, and the source text): shift counts ≥ 256, SAR counts
other than 8/128/255, SIGNEXTEND index other than 1/2/15 (so "index 31 and above" never occurs), BYTE index ≥ 32, SDIV/SMOD
of −2^255 (operands are int24), `udivrem` with 8 dividend limbs and three Barrett subtractions with a general modulus (both
need ⌊a·b/d⌋ ≥ 2^256, which FullMath L30 rejects before L48; 0 hits in 400,000 structured trials under the L47 form; 188 hits in
250,000 free-form trials, none with a product of 384 bits or fewer), the Knuth overflow branch with four limbs, ADDMOD and EXP (absent from the
runtime).

Reachability that matters for ordinary pools, measured on the port: **18,629 of the 887,272 positive ticks** take the Knuth
add-back in `div(not(0), price)` of TickMath L104 (`results/tick_div_scan.json`; port = exact on all 887,272), so every use
of such a tick as a position bound or swap target runs that branch on a Go engine. The add-back with a price as modulus or
divisor needs a price `2^(64+k) + δ` with δ close to 2^(k+1) (for example within 2^33 of 2^96), which a dust swap in a pool
initialised at 2^96 produces; cases S1/S1b use exactly that shape through `getAmount0Delta`.

## 4. Operand generation

* z3 (4.12.6), bit-vector model of one Knuth iteration (`harness/z3knuth.py`), 64-bit limbs, solved together with the
  reachability constraint of the site ("form"): free 256-bit dividend with a price divisor (L208/L209), `amount<<96 / liquidity`
  (L96/L104), `L<<96` dividend (L52), `fee<<128 / liquidity` (UnsafeMath L26), `(amount<<96) mod liquidity` with amount > 2^160−1
  and quotient < 2^256 (L97/L105), `(L<<96)·b mod B` with b concrete (L208), `(L<<96)·P mod (n1 + amount·P)` with P concrete
  and the product/overflow checks of L43-45. 183 queries (`results/z3_knuth_n{2,3,4}.jsonl`, seeds 4722/4723, 45 s and 30 s
  timeouts on a loaded machine): **51 sat, 44 unsat, 88 unknown**. Every model became probe calls (plus perturbations of the
  dividend bits below the window); the port confirms the wanted branch pair at an opcode of the call for 162 of the 172 calls
  in the main set and all but 6 of the 102 supplementary calls. unsat here means "no model with this concrete b or P, this shift and
  this window position (and, where marked, with the narrowing hints)", not unreachability.
* Where z3 timed out, constructions with the same predicates, each call confirmed by the port
  (`harness/gen_backsolve.py`, seed 4750, `results/backsolve.jsonl.stats.json`): add-back through `getAmount0Delta` with a
  2-limb price as modulus (40) and as divisor (31), three-limb price with the three-by-two estimate one too large (40),
  `n1 + amount·P` denominators (40), overflow branch at `divRoundingUp` (60), at `(amount<<96) mod liquidity` (30 + 60 caller
  calls) and through `getAmount0Delta` (40), Barrett 2^256−1 add-m (40) and add-m with two subtractions (24 + 24), four-limb
  divisors at L43 and free (66), exact four-limb denominators covering 20 `Reciprocal` branch signatures (165 caller calls + 165 FullMath calls),
  general-modulus Barrett with two subtractions (10) and add-m (20).
* Direct z3 on small predicates: `compress` for every (sign of tick, |tick| <,=,> spacing, remainder zero or not) with
  tick ∈ [−887273, 887272], spacing ∈ [1, 32767] (32 calls); Barrett 2^256−1 predicates under the L97 and Position forms
  (9 calls; the `(L<<96)·b` form timed out at 20 s and was replaced by the construction above).
* Structured search and enumeration (`harness/gen_cases.py`, seed 4747): sparse-limb FullMath/UnsafeMath operands in every
  caller form, callers (`getAmount0/1Delta`, signed helpers, the four `getNextSqrtPrice*`, `computeSwapStep`, 124 of them
  built to produce the memo sequences with denominators sharing limbs with 2^256−1), a scan of all 887,272 ticks and all
  32,767 tick spacings on the port to pick ticks/spacings per branch signature, all 256 shift counts through `flipThenNext`,
  all 256 single-bit inputs of BitMath, sign-extension and packing edges, division-by-zero cases.
* Selection (`harness/label.py`, seed 4760): 17,954 candidates, 16,894 distinct, **4,700 cases** kept
  (`results/cases_v1.jsonl`, sha256 `0676e5aa…0292`, 255 expected reverts) so that every (library version, opcode, probe pc,
  branch tag) has at least 16 / 8 / 3 cases (rare / sensitive opcode / other) where candidates exist. Supplement:
  102 further calls from the complete z3 result set (later models and new perturbations) and 30 general-modulus Barrett calls (`results/cases_extra.jsonl`).
* Published source versus specification: the port of both library versions (and the bor memo path) returns the expected
  value for **all 16,894 distinct candidates**; port self-test 1,260,000 opcode comparisons, 0 differences
  (`selftest_port.py 47047 20000`); bor memo with the state kept across all 4,700 calls in three shuffled orders: 0 mismatches
  (`results/memo_persist_model.json`).

## 5. Operand counts per kernel and branch, and networks checked

Complete table for every (opcode site class, branch): `results/branch_table.md` / `.json` (205 rows; columns = number of
cases answered in agreement per network). Rare and sign-related branches (operand sets = distinct cases of the main set;
for Celo and for the Polygon builds see §6):

| opcode site class | branch | operand sets | anvil | celo (either backend) | arbitrum | robinhood | elysium | polygon | bsc | avalanche |
|---|---|---|---|---|---|---|---|---|---|---|
| BYTE | Byte.limb0 | 212 | 212 | 212 | 212 | 92 | 82 | 212 | 212 | 212 |
| BYTE | Byte.limb3 | 285 | 285 | 285 | 285 | 128 | 141 | 285 | 285 | 285 |
| DIV | 2by1.fix_up | 173 | 173 | 173 | 173 | 173 | 74 | 173 | 173 | 173 |
| DIV | Div.equal | 190 | 190 | 190 | 190 | 176 | 85 | 190 | 190 | 190 |
| DIV | knuth2.add_back | 240 | 240 | 240 | 240 | 240 | 97 | 240 | 240 | 240 |
| DIV | knuth2.overflow_qhat_max | 65 | 65 | 65 | 65 | 65 | 24 | 65 | 65 | 65 |
| DIV | knuth3.add_back | 22 | 22 | 22 | 22 | 22 | 8 | 22 | 22 | 22 |
| DIV | knuth3.overflow_qhat_max | 44 | 44 | 44 | 44 | 44 | 19 | 44 | 44 | 44 |
| DIV | knuth4.add_back | 37 | 37 | 37 | 37 | 37 | 14 | 37 | 37 | 37 |
| DIV | knuth4.qhat_dec | 72 | 72 | 72 | 72 | 72 | 27 | 72 | 72 | 72 |
| DIV | udivrem.dLen4 | 397 | 397 | 397 | 397 | 397 | 163 | 397 | 397 | 397 |
| DIV | udivrem.shift_zero | 657 | 657 | 657 | 657 | 657 | 295 | 657 | 657 | 657 |
| MOD | 2by1.fix_up | 48 | 48 | 48 | 48 | 48 | 24 | 48 | 48 | 48 |
| MOD | Mod.zero_or_equal | 50 | 50 | 50 | 50 | 37 | 20 | 50 | 50 | 50 |
| MOD | knuth2.add_back | 39 | 39 | 39 | 39 | 39 | 15 | 39 | 39 | 39 |
| MOD | knuth2.overflow_qhat_max | 41 | 41 | 41 | 41 | 41 | 15 | 41 | 41 | 41 |
| MOD | knuth3.add_back | 13 | 13 | 13 | 13 | 13 | 4 | 13 | 13 | 13 |
| MOD | knuth3.overflow_qhat_max | 31 | 31 | 31 | 31 | 31 | 15 | 31 | 31 | 31 |
| MOD | knuth4.add_back | 22 | 22 | 22 | 22 | 22 | 10 | 22 | 22 | 22 |
| MOD | knuth4.qhat_dec | 32 | 32 | 32 | 32 | 32 | 14 | 32 | 32 | 32 |
| MOD | udivrem.dLen4 | 75 | 75 | 75 | 75 | 75 | 26 | 75 | 75 | 75 |
| MOD | udivrem.shift_zero | 74 | 74 | 74 | 74 | 74 | 32 | 74 | 74 | 74 |
| MUL | Mul.carry2 | 1478 | 1478 | 1478 | 1478 | 1387 | 654 | 1478 | 1478 | 1478 |
| MUL | umulStep.carry2 | 1814 | 1814 | 1814 | 1814 | 1812 | 795 | 1814 | 1814 | 1814 |
| MULMOD mod 2^256-1 | bor.memo_hit | 415 | 415 | 415 | 415 | 405 | 183 | 415 | 415 | 415 |
| MULMOD mod 2^256-1 | bor.memo_miss | 2089 | 2089 | 2089 | 2089 | 2053 | 923 | 2089 | 2089 | 2089 |
| MULMOD mod 2^256-1 | reduce4.final_sub_x1 | 123 | 123 | 123 | 123 | 104 | 59 | 123 | 123 | 123 |
| MULMOD mod 2^256-1 | reduce4.final_sub_x2 | 48 | 48 | 48 | 48 | 48 | 19 | 48 | 48 | 48 |
| MULMOD mod 2^256-1 | reduce4.negative_add_m | 147 | 147 | 147 | 147 | 145 | 67 | 147 | 147 | 147 |
| MULMOD mod 2^256-1 | umulStep.carry2 | 702 | 702 | 702 | 702 | 702 | 306 | 702 | 702 | 702 |
| MULMOD mod denominator | 2by1.fix_up | 24 | 24 | 24 | 24 | 24 | 5 | 24 | 24 | 24 |
| MULMOD mod denominator | Mod.zero_or_equal | 10 | 10 | 10 | 10 | 10 | 5 | 10 | 10 | 10 |
| MULMOD mod denominator | Reciprocal.final_decrement | 16 | 16 | 16 | 16 | 16 | 9 | 16 | 16 | 16 |
| MULMOD mod denominator | Reciprocal.p_neg_double | 78 | 78 | 78 | 78 | 78 | 33 | 78 | 78 | 78 |
| MULMOD mod denominator | Reciprocal.pow2 | 138 | 138 | 138 | 138 | 138 | 57 | 138 | 138 | 138 |
| MULMOD mod denominator | Reciprocal.r2_saturate | 166 | 166 | 166 | 166 | 166 | 74 | 166 | 166 | 166 |
| MULMOD mod denominator | Reciprocal.yh_min | 264 | 264 | 264 | 264 | 264 | 115 | 264 | 264 | 264 |
| MULMOD mod denominator | bor.memo_hit | 526 | 526 | 526 | 526 | 525 | 237 | 526 | 526 | 526 |
| MULMOD mod denominator | bor.memo_miss | 785 | 785 | 785 | 785 | 784 | 344 | 785 | 785 | 785 |
| MULMOD mod denominator | knuth2.add_back | 97 | 97 | 97 | 97 | 97 | 47 | 97 | 97 | 97 |
| MULMOD mod denominator | knuth2.overflow_qhat_max | 126 | 126 | 126 | 126 | 126 | 56 | 126 | 126 | 126 |
| MULMOD mod denominator | knuth3.add_back | 97 | 97 | 97 | 97 | 97 | 39 | 97 | 97 | 97 |
| MULMOD mod denominator | knuth3.overflow_qhat_max | 117 | 117 | 117 | 117 | 117 | 44 | 117 | 117 | 117 |
| MULMOD mod denominator | reduce4.final_sub_x1 | 163 | 163 | 163 | 163 | 163 | 73 | 163 | 163 | 163 |
| MULMOD mod denominator | reduce4.final_sub_x2 | 2 | 2 | 2 | 2 | 1 | 1 | 2 | 2 | 2 |
| MULMOD mod denominator | reduce4.negative_add_m | 45 | 45 | 45 | 45 | 45 | 20 | 45 | 45 | 45 |
| MULMOD mod denominator | udivrem.shift_zero | 144 | 144 | 144 | 144 | 144 | 68 | 144 | 144 | 144 |
| MULMOD mod denominator | udivrem.uLen7 | 13 | 13 | 13 | 13 | 13 | 3 | 13 | 13 | 13 |
| MULMOD mod denominator | umulStep.carry2 | 690 | 690 | 690 | 690 | 690 | 300 | 690 | 690 | 690 |
| SAR | SRsh.ge128 | 75 | 75 | 75 | 75 | 38 | 28 | 75 | 75 | 75 |
| SAR | SRsh.ge192 | 471 | 471 | 471 | 471 | 463 | 203 | 471 | 471 | 471 |
| SAR | SRsh.lt64 | 212 | 212 | 212 | 212 | 164 | 92 | 212 | 212 | 212 |
| SDIV | Div.equal | 12 | 12 | 12 | 12 | 12 | 4 | 12 | 12 | 12 |
| SDIV | SDiv.nonpos_nonneg | 334 | 334 | 334 | 334 | 284 | 144 | 334 | 334 | 334 |
| SDIV | SDiv.pos_pos | 455 | 455 | 455 | 455 | 385 | 205 | 455 | 455 | 455 |
| SIGNEXTEND | ExtendSign.word0_neg | 322 | 322 | 322 | 322 | 270 | 133 | 322 | 322 | 322 |
| SIGNEXTEND | ExtendSign.word1_neg | 106 | 106 | 106 | 106 | 25 | 35 | 106 | 106 | 106 |
| SMOD | Mod.zero_or_equal | 31 | 31 | 31 | 31 | 29 | 14 | 31 | 31 | 31 |
| SMOD | SMod.xneg_ynonneg | 314 | 314 | 314 | 314 | 265 | 135 | 314 | 314 | 314 |

Opcode sites in the probe covered by the table: DIV 22 pcs, MOD 6, MULMOD 16 (6 with modulus 2^256−1), MUL 83, SDIV 7,
SMOD 4, SAR 20, SIGNEXTEND 56, SHL 27, SHR 90, BYTE 2.

## 6. Differential results

No answer differed from the specification on any endpoint, so no second-endpoint or pinned-block rerun of a difference was
needed. All runs are recorded under `raw/<network>/<run>/` (calls and verbatim responses) and can be recomputed from the
raw files with `harness/answered.py`.

| network (engine) | endpoint build(s) that answered | cases answered / 4,700 | answers agree / differ | block | notes |
|---|---|---|---|---|---|
| local anvil 1.5.1 | — | 4,700 (+132 supplement) | 4,832 / 0 | latest | reference |
| Avalanche (libevm, uint256 v1.2.4) | `avalanchego/1.15.3 commit 983815fd` | 4,700 (+132) | 4,832 / 0 | pinned `0x6132f0e` | — |
| Arbitrum One (nitro) | `nitro/v3.13.0-rc.9+b72783f linux-arm64` | 4,700 | 4,700 / 0 | pinned `0x1f8b48bf` | 24 × HTTP 429 during the run, see §8 |
| Robinhood Chain (nitro) | same build, arm64 and amd64 mixed per call | 3,792 | 3,792 / 0 | pinned `0x799ec24`, `0x799f8fb` | stopped on HTTP 429; ids 3792-4699 (BitMath, part of the bitmap sweep, packing and cast cases, zero-division cases) not run |
| Elysium (nitro, local build) | `nitro/vlocal+unknown-unknown linux-amd64` | 2,030 | 2,030 / 0 | pinned `0xe0bae9` | 2,670 calls answered `-32017 Rate Limit Exceeded`; every rare branch of §5 still has answered cases |
| Polygon (bor) | 5 unpublished builds | 4,700 (+132) | 25,921 / 0 (+1,524 / 0) | 11 pinned blocks | all 1,021 rare-subset cases answered by **each** of the 5 builds |
| BNB Smart Chain (bsc) | `Geth/v1.8.2` (4,444 cases), `Geth/v1.8.2-4e1c8247` (528 cases) | 4,700 (+132) | 8,124 / 0 (+132 / 0) | 10 pinned blocks | the unpublished build left the rotation during the run |
| Celo (celo op-geth + celo reth) | `Geth/v0.1.0-untagged-c7ed55b8`, `reth/v2.2.0-74cc8bb`, routed per call | 4,700 (+132) | 57,889 / 0 (+1,320 / 0) | 3 pinned blocks and `latest` | every case sent 3 to 84 times; about 7,400 of the 59,209 answers are expected to have been computed by the geth backend (§8) |

## 7. Negative controls

1. **Corrupted expectation** (`results/negctl_corrupt_planted.json`): three expected values corrupted in a 60-case file
   (last hex digit, first hex digit, a revert turned into a zero return; ids 175, 189, 2113). The comparison reported exactly
   those three on anvil and on Avalanche (`results/{anvil,avalanche}.negctl1.summary.json`).
2. **Planted faults in the engine model** (`harness/negctl_faults.py`, `results/negctl_faults.json`): number of the 4,700
   cases whose answer changes — unmodified model 0; add-back removed 351 (v1.3.2 and v1.2.4); q̂ correction removed 289;
   overflow branch using 2^64−2: 223; `udivrem2by1` without the up fix 66, without the down fix 1,622; Barrett limited to one
   final subtraction 24, to none 184; memo comparing only the top limb 21, only the low limb 49, never refreshed 635;
   MUL dropping one carry 749; SDIV rounding to −∞ 160; SMOD with the divisor's sign 102; SAR without sign fill 599;
   SIGNEXTEND without high fill 51; BYTE reversed 1,090.
   Two planted faults are **not** exposed by any case: Barrett without the `r += m` step and `Reciprocal` without its final
   decrement. In the port the first is neutral (the 320-bit wrapped difference is already the right residue; adding m only
   costs one more subtraction) and the second only makes q3 one too large, which the `r += m` step then repairs; I could not
   construct an input on which either changes a result, so for those two branches the statement is only "the calls that take
   them agree" (16 calls take the final decrement).
3. **z3 on a wrong model** (`harness/z3_negctl.py`, `z3_negctl_w64.py`): at 4-bit limbs, 2 and 3 limbs, all 14 queries as
   expected — right model: no input with a wrong digit or remainder (unsat); add-back removed: wrong inputs exist (sat) and
   **no** add-back input keeps a right digit or remainder (unsat); correction removed: wrong inputs exist and no input of the
   correction-and-add-back class stays right. At 6-bit limbs 10 of 14 decided the same way, 4 timed out at 120 s. At 64-bit
   limbs, on the concrete windows of the case set that take the add-back (300 of 504 two-limb, 200 three-limb, 59 four-limb
   windows from 312 cases): right model exact and the model without add-back wrong on every one, 0 failures. Exhaustive
   python enumeration at 3- and 4-bit limbs and 200,000-400,000 samples at 8 and 64 bits agree
   (`results/knuth_small_exhaustive.json`).

## 8. Not covered, deviations from plan

* **Block producers.** `eth_call` exercises the RPC node only. None of the seven networks' block producers was exercised:
  Arbitrum One, Robinhood Chain and Elysium sequencers (nitro, build not observable; the RPC builds `v3.13.0-rc.9+b72783f`
  and `vlocal` are not public), Polygon validators (five unpublished RPC builds, validator builds not observable), BNB Smart
  Chain validators, Celo's producer (not established by engine-map; the RPC mixes two engines), Avalanche validators (the RPC
  node is the published `avalanchego 1.15.3`, the only case where the RPC build is a pinned public commit).
* **bor memo across transactions.** The memo lives in the EVM instance, which block processing reuses across the
  transactions of a block; `eth_call` builds a fresh one. Sequences inside one call were exercised on all five builds
  (hit, miss, switch back); carry-over between transactions was checked only on the model of the published source.
* **Celo geth backend.** Calls are routed one by one and cannot be attributed. Coverage is statistical
  (`results/celo_statistics.json`): the 1,021 rare-subset cases were each sent 25 times at `latest` (geth share of the
  interleaved version probes 15-16 %) and 3 more times in the full pass (17 %), so a given rare case never reached geth with
  probability ≈ 0.9 %; the other 3,679 cases were sent 3 times (≈ 57 % never reached geth). About 7,400 of the 59,209 Celo
  answers are expected to come from geth; none differed. The reth answers belong to the Rust lens.
* **Rate limits.** Arbitrum returned HTTP 429 on 24 batches of run r1; the first version of my runner backed off and
  retried, which rule 2 of HUNT.md does not allow. From then on the runner stops at the first 403/429
  (`run_diff.py`, `stopped_on_refusal`) and the Arbitrum endpoint was not used again. Robinhood: the first run (killed by me
  at batch 235 of 294) had retried transport errors whose codes were not recorded; the follow-up for the remaining ids stopped
  at its first 429 after two batches. Elysium refused 2,670 calls at JSON-RPC level; not retried. The supplement (132 calls)
  was therefore not sent to Arbitrum, Robinhood and Elysium.
* **Pinned blocks.** Polygon (publicnode) answers "Archive requests require a personal token" for blocks older than about
  128, BSC "missing trie node"; the runner then pins a fresh block and repeats the batch (11 and 10 blocks used). The probe is
  stateless, so the block does not enter the result.
* **z3.** 88 of 183 Knuth queries timed out; the product forms with a three- or four-limb divisor produced few models
  (covered by constructions instead). The universally quantified statements are decided only at 4-bit limbs.
* `engines.json` gaps relevant to other units: bor `mulmod_memo.go`, `interpreter_dispatch.go`, `keccak_cache.go`,
  `ecrecover_cache.go`, `bounded_cache.go`, `shared_cache.go` are not in `engine-map/src`; uint256 `div.go` neither.

## 9. Commands and seeds

All from `harness/` (python 3, z3 4.12.6, anvil 1.5.1; nothing installed; fetched sources are only read).

```
python3 -I extract_handlers.py ../../engine-map/src ../results/handler_groups.json
python3 selftest_port.py 47047 20000
python3 xcheck_spec.py 4701 300
python3 gen_knuth_z3.py 4722 45000 ../results/z3_knuth_n2.jsonl /n2/        # n3, n4: seed 4723, 30000 ms
python3 gen_cases.py 4747 ../results/candidates.jsonl                       # includes the tick and spacing scans
python3 gen_backsolve.py 4750 ../results/backsolve.jsonl
python3 gen_barrett_general.py 4771 ../results/barrett_general.jsonl
python3 label.py 4760 ../results/candidates.jsonl ../results/cases.jsonl ../results/coverage.json ../results/backsolve.jsonl
#   cases_v1.jsonl is the stored copy used for every run (label.py reads whatever z3 results exist when it runs)
anvil --hardfork cancun --port 8747 --silent
python3 run_diff.py anvil ../results/cases_v1.jsonl r1 --url http://127.0.0.1:8747 --block latest --batch 24 --sleep 0
python3 run_diff.py <arbitrum|avalanche|robinhood|elysium> ../results/cases_v1.jsonl r1 --block pin --batch 16 --sleep 0.5
python3 run_diff.py bsc ../results/cases_v1.jsonl r1c --block pin --batch 16 --sleep 0.6
python3 run_diff.py polygon ../results/cases_v1.jsonl r3full --block pin --batch 24 --sleep 0.6
python3 run_diff.py polygon ../results/cases_v1.jsonl r4rare --block pin --batch 24 --sleep 0.6 --until-clients 5 --max-tries 20 --only-ids ../results/rare_ids.json
python3 run_diff.py celo ../results/cases_v1.jsonl r4rare --block latest --batch 24 --sleep 0.5 --repeat 10 --only-ids ../results/rare_ids.json   # r5rare: --repeat 15; r6full: all cases, --repeat 3; r3rare: pinned, --repeat 24, celo_priority_ids.json
python3 run_diff.py <net> ../results/cases_v2_extra.jsonl r1x ... ; python3 run_diff.py <net> ../results/cases_v3_extra.jsonl r1y ...
python3 answered.py <net> <run,run,...> ../results/cases_v1.jsonl          # comparison recomputed from raw/ only
python3 report.py ../results/cases_v1.jsonl ../results/branch_table.json ../results/branch_table.md anvil,celo,arbitrum,robinhood,elysium,polygon,bsc,avalanche
python3 negctl_faults.py ../results/cases_v1.jsonl ../results/negctl_faults.json
python3 run_diff.py anvil ../results/cases_negctl_corrupt.jsonl negctl1 --url http://127.0.0.1:8747 --block latest --batch 24 --sleep 0
python3 z3_negctl.py 4 120000 ../results/z3_negctl_W4.json ; python3 z3_negctl_w64.py ../results/cases_v1.jsonl ../results/z3_negctl_w64.json 300
python3 knuth_small_exhaustive.py ../results/knuth_small_exhaustive.json
python3 memo_persist_model.py ../results/cases_v1.jsonl ../results/memo_persist_model.json
python3 collect.py                                                          # results/final_numbers.json
```

Sources cited: holiman/uint256 `a17fcfb6f8b0245533928fa96aace2cd4c2e9b18` (v1.3.2) and
`f24ed59bea89c23941cf073aeb3f702514f3b371` (v1.2.4) in `src/uint256-*`; 0xPolygon/bor
`6976194f9eef8bee1613b8964f72169ae9dbfb66` (`src/bor-v2.13.0-beta2@6976194f9eef`, ten `core/vm` files and `go.mod`); the other forks' `instructions.go`, `stack.go`,
`go.mod` in `engine-map/src`. No forge tree was built (no `tree*/out` or `tree*/cache` to delete).
