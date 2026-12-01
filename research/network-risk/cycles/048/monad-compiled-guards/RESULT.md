# monad-compiled-guards (cycle 048)

Lens: Monad's x86 compiler at the PoolManager's guards (comparison and branch lowering, non-literal shifts and
BYTE, the out-of-gas exit of a compiled block).

## Outcome

No break of an invariant and no divergence found in this lens. Every comparison, non-literal shift and
non-literal BYTE lowering the Monad emitter can produce was proved equal to the EVM predicate for all operands
and all operand layouts (83,823 z3 proofs, 0 SAT, 0 unknown). One intermediate difference from per-instruction
gas accounting exists and is closed: four `TSTORE` sites (`Lock.unlock`, `Lock.lock`, `NonzeroDeltaCount`,
`CurrencyReserves.resetCurrency`) can execute in compiled code after the point where an interpreter would
already be out of gas; the frame then always fails and `State::pop_reject` drops the write.

Nothing here was run against a network. Compiled code cannot be exercised read-only (per the brief `eth_call`
interprets), so every statement rests on the emitter source at commit `2690448babbf`.

## Provenance: rebuilt, checked and kept

The work directory did not exist when this run started, so there was no earlier draft of this unit.

| Item | Status |
|---|---|
| Monad sources saved by cycle 047 (`engine-map/src/monad-vm@2690448babba`) | Checked. Seven compiler files were re-fetched at the same commit and are byte-identical (`cmp`); the runtime and execution files were read from the 047 copy. Checksums in `RESULT.json`. |
| `047/arith-native/harness/monad_sites.py` | Reread and rerun (`results/arith_native_sites_rerun.json`); replaced by `harness/sites.py`, which cuts blocks as `basic_blocks.hpp:428` does and tracks deferred comparisons. The two agree on the non-literal shift, BYTE and MULMOD sites. |
| `047/arith-native/harness/z3_monad_emitter.py` | The multiplication port (everything above its `scenarios` function) was reread against `emitter.cpp:6452-7161` and kept as `harness/arith_native_emitter_port.py`. Its scenario enumeration, liveness argument and driver were not reused. |
| Everything else in `harness/` | Written in this cycle. |

Private tree: `tree/` (src without `src/test`, empty `test/`). Its PoolManager runtime is 24,009 bytes, sha256
`[build hash removed by the coordinator]`, identical to
`047/surface-map/results/ir/PoolManager.deployedBytecode.hex`.

## 1. Sites in the PoolManager runtime

`harness/sites.py` gives 913 basic blocks (610 jump destinations) and 387 JUMPI. Full list in
`results/sites.json`; named guards in `results/named_guards.txt`.

| Opcode | In blocks | Lowering sites | Fused jcc only | setcc only | Both |
|---|---|---|---|---|---|
| LT | 35 | 35 | 14 | 20 | 1 |
| GT | 46 | 46 | 33 | 13 | 0 |
| SLT | 67 | 67 (46 cmp/sbb chain, 21 sign test) | 57 | 10 | 0 |
| SGT | 13 | 13 | 8 | 4 | 1 |
| EQ | 86 | 67 (19 more are `EQ(cmp, 0)`, folded as a negation with no code) | 50 | 13 | 4 |
| ISZERO | 171 | 101 (70 more are negations of a deferred comparison, no code) | 52 | 37 | 12 |
| Total | | 329 | 214 | 97 | 18 |

- **Fused JUMPI:** 232 of 387 consume a deferred comparison (184 plain, 48 negated), all with literal
  destinations.
- **Generic JUMPI:** 155 test a plain word. These include `PoolManager.sol:105` (`TLOAD(IS_UNLOCKED_SLOT)`,
  pc 8923) and `PoolManager.sol:112` (`TLOAD(NONZERO_DELTA_COUNT_SLOT)`, pc 9084), which compile with no
  comparison opcode.
- **Literal limb classes the chains see:** BZZZ, UZZZ, ZBZZ, ZZBZ, ZZUZ, ZUZZ, ZUBB, UUUZ, BBBB, ZZZU
  (Z zero, B sign-extended imm32, U wider). All 81 classes were proved.
- **Instructions executed while a comparison is pending:** PUSH, DUP, SWAP, POP, RETURNDATASIZE and ISZERO emit
  no flag-writing code. SUB, AND, OR, GT, EQ, SLT, SGT, XOR, ADD, DIV, SDIV, SHL, MLOAD and MSTORE discharge
  with setcc first.
- **Non-literal shifts (28):** 20 SHR and 2 SHL with a dynamic value (TickMath 141-213, BitMath 15 and 34,
  Slot0 73, and two in optimizer-merged code); 6 with a literal value (SHL of `1` twice, of `0xffffffff<<224`, of the BitMath table
  `0x8040…7077`; SHR of `2^256-1` and of `0x8421…54be`).
- **Non-literal BYTE (2):** pc 21416 and 23652, both in BitMath with the lookup table as a literal.
- **MULMOD by a literal power of two (2):** by 2^96 and 2^128, `mul_mod2 -> mul_with_bit_size(exp, reg|mem)`.

Named guards located by source map: FullMath 30 and 33; SafeCast 50 and 57; Pool 95, 96, 97, 165, 167, 209,
218, 498; TickMath 70, 127, 136, 235; TickBitmap 19 (the `slt(smod, 0)` of line 26), 101, 114; PoolManager 97,
110, 119, 120; Hooks 137, 152; Currency 51, 55, 82.

Not attributable to a line: 118 comparison sites map only to `PoolManager.sol:80` (optimizer-merged code).
`PoolManager.sol:314`, the SafeCast `y != x` checks, `LiquidityMath.sol:13` and `TickBitmap.sol:57` are among
these or are generic JUMPIs. The proofs are over all layouts, so they are covered regardless.

BitMath's two tables were also checked against the functions' own NatSpec in exact arithmetic
(`harness/bitmath_spec.py`, 102,968 inputs over all 256 bit positions, seed 48): 0 mismatches for both functions.
With one used table byte flipped the same check reports 2,466 and 1,608 mismatches.

## 2. Comparison lowering (`harness/z3_cmp.py`)

The port follows `emitter.cpp` statement by statement: the wrappers (2415-2444), `lt` (4008), `slt` (4054),
`eq` (2912), `iszero` (2974), `issigned` (3030), `jumpi_comparison` (3767), the operand preparation
(5643, 5723, 1161, 1781, 5872, 5917, 6061), `general_bin_instr` (5771), `avx_or_general_bin_instr` (6111),
`discharge_deferred_comparison` (1728), `conditional_jmp` (3730), and `negate_comparison`
(`virtual_stack.hpp:100`).

Each layout proof carries four obligations: the jcc on the element, the jcc on its ISZERO-negated element, and
the setcc value of each.

| Section | Layouts proved | SAT | Unknown |
|---|---|---|---|
| LT | 10,360 | 0 | 0 |
| GT | 10,360 | 0 | 0 |
| SLT | 10,360 | 0 | 0 |
| SGT | 10,360 | 0 | 0 |
| EQ | 37,464 | 0 | 0 |
| ISZERO, generic JUMPI condition, sign tests | 504 | 0 | 0 |
| Flag survival | 3 | 0 | 0 |
| Total | 79,411 | 0 | 0 |

Layout space: each operand in every non-empty subset of {general register, stack offset, AVX register}, on the
stack or dead, with and without a free general register; a literal on either side in all 81 limb classes
(INT_MIN, 0 and the `+1` rewrite of a left-hand literal included).

**Flag loss.** `harness/flag_inventory.py` lists the 74 instruction emission sites reachable between
`push_deferred_comparison` and the consuming jcc or setcc: only mov, movbe, movzx, lea, setcc, jcc and AVX
moves. The 10 flag-writing sites (`xor` at 3923, 3948, 3978-3980, 4000-4002; `add` at 1377-1378) sit in the arm
not taken while flags are live.

**Stack slots at block exits.** `harness/final_stack_sim.py` ports `write_to_final_stack_offsets` (1384-1692)
and runs 300,000 random virtual-stack states (77,600 with no free AVX register): every stack index ends with
its element's value and the temporary spill is undone, 0 failures (seed 48).

## 3. Non-literal shifts and BYTE (`harness/z3_shift_byte.py`)

| Section | Result |
|---|---|
| `destructive_mov_stack_elem_to_bounded_rax` (4122), bounds 256 and 31 | 40 layouts, `rax == min(count, bound)` |
| `shift_literal_by_non_literal` (5254) with the `add96` table (362) | SHL, SHR, SAR (both signs), symbolic literal, every bounded count 0..256, plus the five PoolManager literals at every count: 9 proofs over 2,313 cases; no load leaves the 96-byte table |
| `shift_general_reg_by_non_literal` (5329) | 4,050 layouts, 30 distinct result expressions each proved in 5 count ranges; live elements, rbx, rcx and the register table preserved |
| `shift_avx_reg_by_non_literal` (5479) | SHL, SHR, SAR, every count 0..256, symbolic value |
| BYTE with literal or stack source (4228), general-register source (4334), AVX source (4434) | 160 layouts, including the bounds obligation on the indexed load |
| Total | 4,412 proofs, 0 SAT, 0 unknown |

## 4. The four excluded `mul_mod2` layouts (`harness/z3_mulmod2.py`)

The layout space was re-derived from `emitter.cpp:8210-8223` and `6919-6979`: 30 layouts for each of exp 96 and
128.

- With the liveness value the source gives, all 60 layouts are UNSAT (result equals `a*b mod 2^exp`; left,
  right and stack-held registers, and rbx, preserved; pushes balanced). The row lemma holds 20 of 20.
- With `is_live(rdx_general_reg, live)` forced false where the source gives true, 12 of 20 are SAT.
- Exactly four of those have the right operand `b` in the volatile register {rcx, rsi, rdx, rdi} with nothing
  else keeping it live: exp ∈ {96, 128} × (left, dst) ∈ {(0,1), (1,0)}. These are the excluded layouts.

They cannot occur. `mul_mod2` passes `live = std::make_tuple(b_elem)` (8214), `b_elem` holds its general
register under `GeneralRegReserv` for the whole call (8212), and `is_live` (1258-1265) returns true when any
live-tuple member's `general_reg()` equals the register. So `preserve_stack_rdx` is set and rdx is pushed and
popped around the mulx sequence. `swap_general_reg_indices` has no caller in `emitter.cpp`, so rdx stays at
index 2 and the dead branch at 7030-7057 is never taken for a register right operand (`dst_word_count <= 2`).

## 5. Gas per block, out-of-gas exit, compile rule

**How gas is charged** (`x86.cpp:409`, `emitter.cpp:1054-1071` and `1307`, `emitter.hpp:57`):

- A jump-destination block does `sub [gas], base+1; jl Error`.
- Any other block does `sub [gas], base` and tests the sign only once 1000 gas of static work has accumulated
  since the last check.
- In this bytecode 302 of 913 blocks are unchecked; the longest unchecked run is 708 gas. Nine unchecked blocks
  contain TSTORE, SSTORE or CALL.

**Runtime guards:**

- `tstore` has none (`storage.hpp:47-59`).
- `sstore` exits when `gas_remaining + remaining_block_base_gas + min_gas <= 2300` (`storage.cpp:71`).
- `call_impl` exits when `gas_remaining + remaining_block_base_gas < 0`, before `host->call` (`call.cpp:137-141`).
- `deduct_gas` exits on a negative balance (`types.hpp:252`). LOG reaches it only with data bytes
  (`log.cpp:45`).
- `copy_result_data` turns any RETURN, REVERT or STOP with `gas_remaining < 0` into `EVMC_OUT_OF_GAS`
  (`context.cpp:174`).
- Any non-success status goes through `post_call -> reject_frame -> State::pop_reject`
  (`execute_message.cpp:143-162`, `165-179`), which pops the whole versioned `AccountState`, transient storage included
  (`version_stack.hpp:99`, `account_state.hpp:70`).

**Model** (`harness/gas_model.py`): 611 chains over the real blocks, every exit point, every entry gas, plus
sampled dynamic costs; 229,246 runs.

- P1: when the interpreter runs out of gas, the compiled frame fails. 0 violations.
- P2: when the interpreter leaves a chain, the compiled code leaves with the same gas and effects. 0 violations.
- P3: an out-of-gas compiled run never reaches CALL, SSTORE or CREATE. 0 violations.

Instructions a compiled run can execute after the interpreter's out-of-gas point:

| pc | Source |
|---|---|
| 2783 | `CurrencyReserves.sol:22` `tstore(CURRENCY_SLOT, 0)` |
| 8969 | `Lock.sol:11` `tstore(IS_UNLOCKED_SLOT, true)` |
| 9128 | `Lock.sol:18` `tstore(IS_UNLOCKED_SLOT, false)` |
| 12704 | `NonzeroDeltaCount.sol:29` |

In each case the frame fails (P1) and the write is undone. The frame may end with `Error` rather than
`OutOfGas`; both return `gas_left = 0` and no output (`context.cpp:156`), so a caller cannot tell them apart.

**Compile rule** (`vm.cpp:141-190`, `x86.hpp:53`, `compiler.cpp:106`, `varcode_cache.hpp:32`):

- A code hash is queued for asynchronous compilation at first execution while the varcode cache is cold (below
  75% of 4 GB), otherwise once the interpreter has spent `10240 + 32 * codesize` gas on it (778,528 for this
  PoolManager).
- If the native size estimate exceeds the same number of bytes, or the emitter throws, the contract stays
  interpreted.
- `cmd/monad/main.cpp:488` runs `InterpreterOnly` when call tracing is on.
- The choice is made once per call frame (`execute_raw`). A frame is never partly compiled; two frames of the
  same contract in one transaction can differ if the compile job finishes in between.

## Negative controls

| Check | Planted fault | Result |
|---|---|---|
| z3_cmp LT | pushes Less instead of Below (`signed`) | 1,096 SAT of 1,160 |
| z3_cmp SLT | pushes Below instead of Less (`unsigned`) | 1,096 SAT |
| z3_cmp GT | wrapper calls `lt(left, right)` (`swapped`) | 392 SAT of 392 |
| z3_cmp LT | limb-2 instruction dropped (`droplimb`) | 1,032 SAT |
| z3_cmp LT | zero literal limb skipped mid-chain (`skipcarry`) | 384 SAT |
| z3_cmp LT | wide literal limb passed as imm32 (`imm32`) | 480 SAT |
| z3_cmp LT | ZF-reading condition codes (`zfabove`) | 1,096 SAT |
| z3_cmp EQ | or-reduction leaves out limb 3 (`eqlimb`) | 376 SAT |
| z3_cmp ISZERO | negation keeps polarity (`nonegate`) | 420 SAT |
| z3_cmp flag survival | `xor` zeroing as if no comparison were deferred (`xorzero`) | 6 SAT, clobber list non-empty |
| flag_inventory | else-arms counted as reachable | 10 flag-writing sites reported |
| final_stack_sim | no dependency order / no cycle pass / no spill write | 15,485 / 1,318 / 7,268 failures of 60,000 |
| z3_shift_byte | `bound`, `carry`, `fill`, `word`, `signedshr`, `countlive`, `norestore`, `avxmask`, `byteswap`, `bytehigh` | 12, 788, 1, 54, 8, 1,368, 2,450, 2, 40, 160 SAT |
| z3_mulmod2 | `is_live` forced false | 12 SAT of 20, the four excluded layouts among them |
| gas_model | no exit check / no call guard / no jump-destination check | P1 1,817 / P3 335 / P1 77,666 |

The comparison controls ran on the `--quick` layout sample of the named section. One planned shift control
(`samelive`: count and value the same element, not treated as live) gave 0 SAT and is not a fault: the
destroyed limb only changes when limbs 1..3 are non-zero, and then the count is at least 2^64 and every result
limb is the fill. It was replaced by `countlive`.

## Not covered

- Behaviour of a running Monad node. No RPC call was made: read-only calls interpret, so there is no
  differential for compiled code.
- Whether this PoolManager's native code fits the 778,528-byte estimate bound, i.e. whether it is compiled at
  all on Monad.
- Faithfulness of the ports to the C++ (hand-ported, line-referenced), asmjit encoding, and CPU semantics
  beyond the modelled instructions.
- The register allocator is over-approximated (every layout, not only reachable ones). The allocator's own
  invariants (unique register ownership, reservation counts) are assumed.
- Other opcodes' lowering: ADD, SUB, AND, OR, XOR, NOT, SIGNEXTEND, literal shifts, MUL, DIV, memory and call
  argument marshalling. Literal shifts, SIGNEXTEND and MUL were the earlier unit's subject.
- The non-literal jump table (no fused JUMPI in this bytecode has a non-literal destination) and
  `sdiv_by_sar` / `smod_by_mask` (no site in this bytecode).
- The interpreter side is modelled as plain per-instruction charging; `interpreter/` was not ported.
- Monad revisions other than this commit.

## Commands

Run from `research/network-risk/cycles/048/monad-compiled-guards/`:

```
mkdir tree && cp -r /home/user/v4-core/{src,test,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib
rm -rf tree/test tree/src/test && mkdir tree/test && (cd tree && forge build --offline)
python3 -I harness/sites.py tree/out/PoolManager.sol/PoolManager.json results/sites.json
python3 -I harness/z3_cmp.py --only LT,GT                                  # 33 min
python3 -I harness/z3_cmp.py --only SLT,SGT,EQ,ISZERO,flag-survival        # 38 min
sh harness/run_negctl_cmp.sh
python3 -I harness/flag_inventory.py src/monad@2690448babbf/category/vm/compiler/ir/x86/emitter.cpp [--negctl]
python3 -I harness/final_stack_sim.py 300000 48 [--negctl nodeps|nocycle|nospillwrite]
python3 -I harness/z3_shift_byte.py                                        # 2 min
sh harness/run_negctl_shift_byte.sh
python3 -I harness/z3_mulmod2.py
python3 -I harness/gas_model.py tree/out/PoolManager.sol/PoolManager.json [--negctl noexitcheck|nocallguard|nojdcheck]
python3 -I harness/bitmath_spec.py [--negctl]
```

Seeds: `gas_model.py` and `bitmath_spec.py` use `random.Random(48)`; `final_stack_sim.py` takes its seed as the
second argument (48). z3 4.12.6, solc 0.8.26 (via_ir, 44,444,444 runs, cancun). Monad commit
`2690448babbf78f664611aa7c4382446ad1a174e`.

`tree/out` and `tree/cache` were deleted at the end; the first two commands rebuild them (about 4 s here).
