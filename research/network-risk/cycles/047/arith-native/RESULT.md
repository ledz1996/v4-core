# arith-native, cycle 47: arithmetic differentials for the Rust, C++ and compiled engines

No break of an invariant is claimed, and no lead: no engine in scope returned or was proved to produce a value
different from the EVM specification on any operand shape `src/` can reach for MULMOD, DIV, MOD, SDIV, SMOD, MUL,
SIGNEXTEND, SAR, SHL, SHR, BYTE (and KECCAK256 through the position key).

The work directory was empty at the start. Everything here was built in this run; nothing was kept from an
earlier draft.

## Scope and what eth_call can and cannot see

Networks whose engine is not a Go interpreter (engine-map `engines.json`): Ethereum (reth RPC, evm2 66687c1 +
ruint 1.21.1), Tempo (evm2 7c9f3b6 + ruint 1.21.1), Optimism / Unichain / Ink / Soneium (revm-interpreter 43.0.2 +
ruint 1.20.0), Base (revm 42.0.0 + ruint 1.19.0), Zora / World Chain (revm 42.0.0 + ruint 1.20.0), X Layer (revm
37.0.3 + ruint 1.18.0), MegaETH (revm 37.0.3 + ruint 1.19.0 in mega-evm), Celo majority backend and Arc (revm
35.0.1 + ruint 1.20.0), HyperEVM (closed; public proxy nanoreth: revm 43.0.2 + ruint 1.20.1), Monad (own
interpreter + x86 compiler).

Stated first, as the brief requires:
- **Monad**: `eth_call` runs `InterpreterOnly` (`category/rpc/monad_executor.cpp:1309`), blocks run `Dual`
  (`cmd/monad/main.cpp:488`). The differential below therefore tests the interpreter and the shared integer runtime
  only. The compiler was checked on its emitter source with z3 (section 4).
- **HyperEVM, MegaETH**: producer (and for MegaETH the RPC binary) are closed. The differential shows what the public
  endpoint answers, nothing about the producer's code.
- **Ethereum**: blocks come from many clients; the endpoint is reth/evm2. **Celo**: one endpoint, two engines (revm
  fork and op-geth); every call agreed, which backend answered each call is not known. **reth, Tempo**: the JIT
  (`evm2-jit`, default off) cannot be observed read-only. **World Chain**: two revm generations in one binary.
  Unpublished builds (Zora, Arc `arc/v1`, the Optimism dev build) are covered by the live calls only.

Correction to an input: engine-map names "intx 0.12.0 + monad x86" as Monad's integer kernel. The VM sources it
saved contain no reference to intx (`grep -rl intx engine-map/src/monad-vm@2690448babba` gives only SOURCE.txt).
DIV, MOD, SDIV, SMOD, MULMOD, shifts, SIGNEXTEND and BYTE use `monad::uint256_t` from
`category/core/runtime/uint256.hpp` and `uint256/intrinsics.hpp`; I fetched both at commit 2690448babbf
(`src/monad@2690448babbf/`, sha256 in SOURCE.txt). No network in scope runs evmone or intx for these opcodes, so
intx.hpp was not analysed.

## 1. Kernels and their implementation-specific branches

Handlers: revm `instructions/arithmetic.rs`, `bitwise.rs`, `i256.rs` (35.0.1, 37.0.3, 42.0.0, 43.0.2: the bodies
are identical, only signatures changed; celo-org/revm bd28f94 is byte-identical to 35.0.1); evm2
`interpreter/instructions/{arithmetic,bitwise,i256}.rs` (66687c1 and 7c9f3b6 identical files). Integer library,
by `diff` of the saved sources:

| generation | versions | DIV/MOD path | MULMOD path | shifts |
|---|---|---|---|---|
| A | ruint 1.18.0, 1.19.0, 1.20.0, 1.20.1 (algorithms/div identical up to renames) | `div_inlined`: trim, numerator<divisor, 1x1, `div_nx1` (MG10 reciprocal, shift/normalised), `div_nx2`, `div_nxm` (implicit normalisation, 3x2 estimate, q=MAX overflow case, add-back) | `addmul` (zero-limb trimming) + 8-limb `div_inlined` | 1.18: limb loop; 1.19/1.20: u128-pair branch |
| B | ruint 1.21.1 | new front end `div_rem_inlined` (numerator<divisor, single-limb numerator, power-of-two divisor), then `div_nxn` (u128 or 3x2 estimate + correction loop), `div_n1xn` (two 3x2 digits + correction loop), `div_nx1` with x86 `div` (or MG10 with skipped top limb off x86), `div_nx2` (top limb as first remainder), `div_nxm` | modulus == 2^256-1: lo+hi with end-around carry; all top limbs non-zero: `rem_nxm_spare_limb` (9-limb product, explicit normalisation, `div_nxm_normalized`); else generic | `shl_select` / `shr_select` barrel shifter |
| Monad | uint256.hpp | `udivrem`: m<n, m==1, `long_div` (x86 div), `knuth_div` (normalisation shift 0 / non-zero, q_hat=MAX, q_hat=0 skip, one pre-adjust, add-back) | `truncating_mul<8,4,4>` (mulx/adc templates) + `udivrem<8,4>` | shld/shrd by quadrant |

MUL: ruint `addmul_n_small` (all versions), Monad `monad_vm_runtime_mul` (math.S). None has a data-dependent branch.
Signed: revm `i256_div/i256_mod` (sign/complement, special case MIN/±1), evm2 branch-free `negate_if`, Monad
`sdivrem`.

All of these were ported line by line to python with a tag on every branch (`harness/ruint_port.py`,
`harness/monad_port.py`, handlers in `harness/kernels.py`).

## 2. Operands per branch, inside the reachability bounds of the `src/` sites

`harness/sites.py` has 20 seeded generators, one per caller shape of the sensitivity.json sites (S-FM-01..07,
S-UM-01/02, S-SPM-02..11, S-SM-01..04, S-TM-01..08, S-TB-01, S-BM-01, S-POOL-11, S-POS-01/02, S-BD/LM/S0, S-PFL-01).
`select_cases.py 1500 47047 2` evaluated 30 000 probe calls on the exact reference and on five kernel ports
(revm+ruint 1.18.0, revm+ruint 1.20.0, evm2+ruint 1.21.1 x86, evm2+ruint 1.21.1 non-x86, Monad): 0 divergences;
per kernel 40 940 DIV, 3 739 MOD, 30 532 MULMOD, 153 168 MUL, 6 000 SDIV, 3 000 SMOD, 160 087 shift, 16 112
SIGNEXTEND, 3 000 BYTE kernel calls. Branch hit counts (operands inside src/ bounds; full table with the sites per
branch in `results/branch_coverage.json`):

| kernel | branch: operand count |
|---|---|
| ruint gen A (1.18/1.20) | 1x1 8223; num<div 7662; num=0 1220; nx1 shift 9668 / normalised 95; div_2x1 dec 8829 / inc 111; nx2 shift 7819 / normalised 546; div_3x2 dec 12066 / inc 352; nxm shift 4888 / noshift 5281 / q=0 5626 / add-back 312 / q=MAX 52; reciprocal_2 corrections 8487 / 464 / 1892 / 226; addmul zero operand 287 / 589; mulmod generic 12176 |
| ruint 1.21.1 (x86) | front end: lt 2880, single limb 8223, pow2 8817; nx1 x86 top<d 3351 / top>=d 4287; nx2 shift 6920 / normalised 529; nxn u128 714 / 3x2 319 / len-2 fall-through 215 / 0 corrections 928 / 1 correction 66; n1xn 0 corrections 1117 / 1 correction 55; nxm shift 2702 / noshift 8 / add-back 45 / q=MAX 3; mulmod modulus=MAX 12176 / generic 9324 |
| ruint 1.21.1 (non-x86) | as above, plus nx1 MG10: shift 7156 / normalised 79 / skipped top limb 3290, div_2x1 dec 6603 / inc 111 |
| Monad uint256.hpp | m<n 5830; m==1 8697; long_div 9721; knuth shift 11395 / shift0 8771; q_hat=0 skip 10015; pre-adjust 4572; q_hat=MAX 610; add-back 427 |

z3 (`z3_operands.py`, results/z3_cases.json): 18 instances of "branch predicate AND reachability constraint" for
the FullMath.sol:35 division shapes (b = 1e6 - fee = 1) and TickMath.sol:104; all 18 hit the intended branch in
the instrumented port and the port equals the exact value. 7 queries are UNSAT: ruint 1.21.1
`rem_nxm_spare_limb` (needs a, b, modulus all >= 2^192) cannot be reached from any of the seven FullMath caller
shapes of `src/` (one multiplicand is always < 2^160). That branch and its sub-branches (shift / no shift, skip /
no skip, normalised add-back, q = MAX) were still exercised through the probe's `mulDiv` with out-of-domain
operands (16 cases in results/extra_cases.json, flagged `reachable_from_src: false`).
Constructed in-domain cases: `mulmod(a, b, 2^256-1)` with lo+hi == 2^256-1 (fee growth k*(2^128+1) times
liquidity 2^128-1, k = 1, 3, 0xffff, 2^127-1, and delta = 2^256-1) and with lo+hi carrying past 2^256 (6 cases).

Operand bounds measured on the exact reference with an operation log (`operand_bounds.py`, 81 505 kernel
operations): shift counts <= 255 (SHL max 252, SHR/SAR max 255), BYTE index <= 31, SIGNEXTEND indices 2 and 15
(the bytecode also has index 1), no zero modulus, no INT_MIN operand of SDIV/SMOD (operands are sign-extended
int24). So the out-of-range arms (count >= 256, index >= 31/32, MIN/-1) are not reachable from `src/`; they were
proved in z3 anyway (section 4).

## 3. Three-way differential (python exact, local anvil, eth_call with the probe in a state override)

Cases: 663 (645 branch-directed, seed 47047, + 18 z3) and 102 extra (boundaries, constructions, out-of-domain
branch cases). Expected values: `harness/ref.py`, a transcription of this checkout's `src/` libraries.
anvil 1.5.1 (`--hardfork cancun`): 663/663 and 102/102 agree, which also shows the SrcProbe runtime computes what
`src/` says.

| network | endpoint | main 663 | extra 102 |
|---|---|---|---|
| Ethereum | https://ethereum-rpc.publicnode.com | 663 agree, 0 differ, 0 errors (2026-12-01T18:30:54Z) | 102 agree, 0 differ |
| Optimism | https://mainnet.optimism.io | 663 agree, 0 differ, 0 errors (2026-12-01T18:32:06Z) | 102 agree, 0 differ |
| Base | https://mainnet.base.org/ | 663 agree, 0 differ, 0 errors (2026-12-01T18:32:56Z) | 102 agree, 0 differ |
| Unichain | https://mainnet.unichain.org | 663 agree, 0 differ, 0 errors (2026-12-01T18:33:43Z) | 102 agree, 0 differ |
| Zora | https://rpc.zora.energy/ | 663 agree, 0 differ, 0 errors (2026-12-01T18:34:41Z) | 102 agree, 0 differ |
| Worldchain | https://worldchain-mainnet.g.alchemy.com/public | 663 agree, 0 differ, 0 errors (2026-12-01T18:35:41Z) | 102 agree, 0 differ |
| Ink | https://rpc-gel.inkonchain.com | 663 agree, 0 differ, 0 errors (2026-12-01T18:37:21Z) | 102 agree, 0 differ |
| Soneium | https://rpc.soneium.org | 663 agree, 0 differ, 0 errors (2026-12-01T18:38:10Z) | 102 agree, 0 differ |
| Celo | https://forno.celo.org | 663 agree, 0 differ, 0 errors (2026-12-01T18:39:15Z) | 102 agree, 0 differ |
| X Layer | https://rpc.xlayer.tech | 663 agree, 0 differ, 0 errors (2026-12-01T18:40:39Z) | 102 agree, 0 differ |
| Monad | https://rpc.monad.xyz | 663 agree, 0 differ, 0 errors (2026-12-01T18:41:37Z) | 102 agree, 0 differ |
| MegaETH | https://mainnet.megaeth.com/rpc | 663 agree, 0 differ, 0 errors (2026-12-01T18:43:24Z) | 102 agree, 0 differ |
| Tempo | https://rpc.mainnet.tempo.xyz | 663 agree, 0 differ, 0 errors (2026-12-01T18:44:22Z) | 102 agree, 0 differ |
| Arc | https://rpc.mainnet.arc.io | 663 agree, 0 differ, 0 errors (2026-12-01T18:45:12Z) | 102 agree, 0 differ |
| HyperEVM | https://rpc.hyperliquid.xyz/evm | 663 agree, 0 differ, 0 errors (2026-12-01T18:46:19Z) | 102 agree, 0 differ |

Raw calldata and returned bytes per call: `raw/diff_<network>_mainraw.json`, `raw/diff_<network>_extra.json`.
MegaETH answers HTTP 413 to a batch of 8 calls (each carries the 27 KB override); batches of 4 are accepted and were
used (the first main pass, `raw/diff_MegaETH_main.json`, shows the 663 errors; the recorded pass replaced it). No endpoint refused state overrides.

## 4. z3 proofs

`z3_shifts.py` (256-bit vectors, all values, every count 0..255 case-split, out-of-range arm symbolic): 3 840
UNSAT results for SHL/SHR/SAR over ruint 1.18.0 limb loops, ruint 1.19/1.20 u128-pair branch and its limb-loop
fallback, ruint 1.21.1 `shl_select`/`shr_select`/`arithmetic_shr`, Monad `operator<<` and `shift_right`; 66 UNSAT
for SIGNEXTEND (revm/evm2 mask form, Monad word form, indices 0..32); 68 UNSAT for BYTE; evm2 `negate_if`,
`i256_lt` and Monad `slt` equal the signed definitions. 34 s.

`z3_monad_emitter.py`: the emitter functions for the paths this checkout's PoolManager bytecode takes, ported
statement by statement onto a symbolic x86 state and run for every register-allocation scenario of the three
general 256-bit registers (destination, temporary, spill register, operands in registers or memory, rdx owner):

| emitter path (emitter.cpp) | sites in PoolManager runtime | proof |
|---|---|---|
| `mul_optimized` -> `mul_with_bit_size(256, x, literal)` (:7163, :6900) | 23 MUL sites, 22 distinct literals (19 TickMath multipliers, 2^128 xor K0, 3, 255738958999603826347141) | row lemma 360/360 UNSAT (45 (width, word) pairs x 8 operand/register layouts); composition 153/153 scenarios UNSAT |
| `mul_mod2` -> `mul_with_bit_size(96 / 128, x, reg or mem)` (:8171) | 2 MULMOD sites (pc 22639 modulus 2^96, pc 22378 modulus 2^128) | 68/68 scenarios UNSAT |
| `shift_general_reg_or_stack_offset_by_literal` (:4944) | 136 sites (SHL 13 counts, SHR 26 counts, SAR 8/128/255) | all counts 1..255, 3 x 1530 UNSAT |
| `signextend_general_reg_or_stack_offset_by_int8` (:4555) | 114 sites (index 1, 2, 15) | indices 0..30, 186 UNSAT |
| runtime calls: `runtime::mul` (57), `udiv` (22), `sdiv` (4), `umod` (3), `smod` (3), `mulmod` (11, incl. modulus 2^256-1 and 1e6) | | same routines as the interpreter: ports + live Monad eth_call |

The multiplication proof is in two families that compose: a row lemma (the emitted row code equals the schoolbook
row `(x * word) mod 2^width`, 64x64 products as uninterpreted functions on both sides) and a composition proof
(rows added into the destination with the emitted add/adc chains equal the sum of rows, including the rdx/rbx
save and restore, preservation of live operands and balanced pushes). Stated limits: products are uninterpreted,
the 32-bit imul of the 96-bit path is modelled as the low half of the 64-bit product, x86 instruction semantics
are my model, and asmjit encoding is out of scope. A single 256-bit proof without the row split did not finish
in 2 minutes for two-word literals and was abandoned.
The first run reported 4 SAT scenarios for `mul_mod2` (right operand in the volatile register, rdx not
restored). That was my scenario generator, not the emitter: `is_live(rdx_general_reg, live)` (emitter.cpp:1258)
is true whenever a member of the live tuple holds the volatile register and `mul_mod2` passes `live = {b_elem}`,
so `preserve_stack_rdx` saves rdx. With that constraint all 68 scenarios are UNSAT. The first log is kept as
`results/z3_monad_emitter.first_run_with_model_gap.log`.

Compile rule (vm.cpp:167-187, compiler.cpp): a contract is compiled whole, asynchronously, once the gas
interpreted on its code hash reaches `max_code_size(10 KiB offset, code size)`, or at first execution while the
code cache is cold; every block of the PoolManager would then run the paths above.
`results/monad_emitter_sites.PoolManager.json` lists every site (pc, operands known as literals, path); the
bytecode analysed is my own build (`forge build`, default profile), identical to surface-map's runtime except the
20 immutable bytes.

Branch-free multipliers (`mul_exhaustive.py`): all 5^8 = 390 625 limb patterns over {0, 1, 2^63, 2^64-1,
0xffffffff00000001} plus 20 000 random pairs (seed 4747), 0 mismatches for math.S `monad_vm_runtime_mul` (no
alias, result==left, result==right, all three equal), `monad_vm_runtime_mul_192`, Monad `truncating_mul<4>` and
`<8>`, ruint `addmul_n_small`, `addmul`, 1.21.1 `Product::new`.

## 5. Negative controls

| check | planted fault | result |
|---|---|---|
| python vs anvil comparison | low bit of one expected value flipped | 662 agree, 1 difference reported (`raw/diff_anvil_negctl.json`) |
| python vs live network comparison | same, Ethereum endpoint, first 40 cases | 39 agree, 1 difference reported (`raw/diff_Ethereum_negctl40_negctl.json`) |
| port vs exact (`port_negctl.py 800 47047`) | Monad knuth_div without add-back; ruint div_3x2 without the decrement | 63 and 1 689 divergences of 3 200 (0 unplanted) |
| `z3_shifts.py --negctl` | carry dropped in ruint 1.18 shl; shld dropped in Monad `<<`; sign fill dropped in Monad signextend | SAT for 189, 63 and 24 of the cases; all other kernels still UNSAT |
| `z3_monad_emitter.py --negctl` | carry dropped in one adc of the row code; shld replaced by shl; sar 62 instead of 63 | 1 328 counterexamples (22 width-256 row lemmas, 1 134 SHL proofs, 18 SIGNEXTEND proofs) |
| `mul_exhaustive.py --plant` | one `adc` of math.S replaced by `add` | 64 730 mismatches |

## 6. Read, not modelled

- Monad emitter: AVX variants (`shift_avx_reg_by_literal`, `signextend_avx_reg_by_int8`), shifts by a
  non-literal count (22 sites; `shift_general_reg_by_non_literal` and `shift_literal_by_non_literal` were read,
  and `shift_avx_reg_by_literal` was checked by hand for both directions and the SAR fill), BYTE with non-literal
  index (2 sites, read), comparisons and their deferred-flag mechanism, bitwise ops, the runtime-call ABI and stack
  spilling. No z3 model for these.
- evm2-jit (`const_fold.rs`, `peephole.rs`): the folds and the peepholes for DIV/SDIV/MOD/SMOD/MULMOD by constants
  were read and match the specification (x/INT_MIN, x/-1, x%-1, power-of-two moduli); LLVM lowering of i256
  multiplication and division was not analysed. JIT is off by default on reth and not built by default on Tempo.
- MCOPY (2 sites) and RETURNDATACOPY (6 sites): handlers read in revm 43.0.2 `memory.rs`/`system.rs` and Monad
  `runtime/data.cpp`. `src/` copies with source offset 0 and length `returndatasize()` exactly
  (Hooks.sol:148, CustomRevert.sol:109), so the out-of-bounds and zero-length-at-huge-offset arms are not reached;
  no differential was run for them (the probe functions that take `bytes` were not exercised).
- The CBOR trailer of the runtime contains the bytes 0x08 and 0x1a; they are data, not ADDMOD/BYTE sites.

## 7. Commands (from `harness/`, python 3.13, z3 4.12.6, anvil 1.5.1; no installs)

```
python3 -I ref.py                                  # reference self-test
python3 -I port_selftest.py 20000 4747             # ports vs exact, branch list
python3 -I select_cases.py 1500 47047 2            # results/cases.json, branch_coverage.json
python3 -I z3_operands.py                          # results/z3_cases.json
python3 -I extra_cases.py 470047                   # results/extra_cases.json
python3 -I operand_bounds.py                       # results/operand_bounds.json
anvil --hardfork cancun --port 18647 --silent &
python3 -I run_diff.py anvil [--negctl]
python3 -I run_diff.py all --files cases.json,z3_cases.json mainraw
python3 -I run_diff.py all --files extra_cases.json extra
python3 -I z3_shifts.py [--negctl]
python3 -I monad_sites.py ../results/PoolManager.deployedBytecode.mybuild.hex ../results/monad_emitter_sites.PoolManager.json
python3 -I z3_monad_emitter.py [--negctl]
python3 -I mul_exhaustive.py 20000 4747 [--plant]
python3 -I port_negctl.py 800 47047
python3 -I summarize.py
```
Sources: engine-map `src/` (commits in its SOURCE.txt files): revm v107 d629331, v112 bf2ce71, v114 bc8ab33, v120
6b2e655; celo-org/revm bd28f94; evm2 66687c1 and 7c9f3b6; ruint 1.18.0 95594bd, 1.19.0 e617c1d, 1.20.0 0fccc10,
1.20.1 8a24203, 1.21.1 be3f805; monad v0.16.7 2690448. Fetched here: category-labs/monad 2690448babbf
`category/core/runtime/{uint256.hpp,uint128.hpp,bit.hpp,uint256/intrinsics.hpp,uint256/portable.hpp,uint256/types.hpp}`.
