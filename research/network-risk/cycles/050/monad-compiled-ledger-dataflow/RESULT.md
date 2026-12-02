# Cycle 050, unit monad-compiled-ledger-dataflow

**No invariant breaks in this lens. Monad's x86 compiler (category-labs/monad @ 2690448babbf) was checked at the ledger sites: ADD, SUB, AND, OR, XOR, NOT, SAR/SHL/SHR by a literal, SIGNEXTEND by a literal, the MLOAD/MSTORE value and offset paths, and the runtime-call marshalling of TLOAD, TSTORE, SLOAD, SSTORE, CALL and KECCAK256. Its output equals the EVM value for every operand and every layout modelled. z3 found 0 SAT and 0 unknown, and the transcription check found 0 mismatches. There is no candidate and no lead.**

Nothing was sent to any network. The compiled code cannot be run read-only, so every statement here rests on the emitter and runtime source at commit 2690448babbf and on this checkout's compiled runtime.

## Provenance: what was rebuilt, checked or kept

| Item | Status |
|---|---|
| Work directory `050/monad-compiled-ledger-dataflow` | Did not exist at start. Everything here was written in this run. |
| `049/monad-compiled-ledger-dataflow/*` (untrusted drafts) | Not used. Only its file list and RESULT.md were opened, and nothing was copied. |
| `048/monad-compiled-guards/harness/x86sym.py` | Read as a draft. Its flag semantics were rechecked and rewritten as `harness/x86m.py`, with byte-addressable memory, an AVX2 set, asmjit imm32 sign-extension and sub-registers. The SUB/SBB flag formula was checked against the definition by z3 (UNSAT). |
| `048/.../harness/sites.py` | Reread: block cutting and literal folds. Kept unchanged and extended as `harness/sites_ledger.py`, which records every ledger opcode with its operand shapes. On this checkout's runtime it gives the same block count as 048 (913). It reports the same 28 non-literal shifts as 048 (20 SHR with a dynamic value and 2 SHL; 6 with a literal value). |
| Monad sources | Read from `047/engine-map/src/monad-vm@2690448babba`: emitter.cpp/hpp, call.cpp, storage.hpp/.cpp, keccak.hpp, transmute.hpp, detail.hpp, memory.hpp, types.hpp, virtual_stack.cpp. Read from `047/arith-native/src/monad@2690448babbf`: uint256.hpp. Fetched into `src/monad@2690448babbf` at the same commit: `category/vm/compiler/ir/x86.cpp`, byte-identical (`cmp`) to the 047 copy, plus `x86.hpp` and `category/core/int.hpp` (store_be_as/load_be). |
| PoolManager runtime | Built in the private `tree/` (src without `src/test`, empty `test/`, default profile). `cmp` shows it identical to `047/surface-map/results/ir/PoolManager.deployedBytecode.hex`. |

## 1. Site to emitter map (`harness/sites_ledger.py`, `harness/map_sites.py`)

Across the whole runtime, operand shapes are as the emitter's virtual stack sees them:

- **ADD:** 519 emitted, through `add#1 -> get_general_dest_and_source -> general_bin_instr`.
- **SUB:** 131 emitted, plus 1 identity.
- **AND:** 357 emitted, plus 1 fold. **OR:** 59. **XOR:** 10. AND, OR and XOR go through `avx_or_general_bin_instr`.
- **NOT:** 1.
- **SAR:** by literal 8, 128 and 255.
- **SHL/SHR:** by 20 distinct literals, plus 28 non-literal (cycle 048's).
- **SIGNEXTEND:** by literal index 1, 2 and 15 (114 sites). None is non-literal.
- **MLOAD:** 252. **MSTORE:** 443.
- **Runtime calls:** KECCAK256 70, TLOAD 20, TSTORE 9, SLOAD 79, SSTORE 40, CALL 4, MCOPY 2.

Literal patterns seen (limb 0 first):
- ADD: PZZZ, NMMM, MMMM, WMMM, WWMM, WWZZ.
- SUB: PZZZ, ZZZZ, MMMM.
- AND: 14 patterns, including the address mask MMUZ (128 sites).

The source map attributes only part of the named ranges; via-IR inlining sends the rest to `PoolManager.sol:80`. Mapped sites (`results/site_map.json`):
- BalanceDelta.sol 45: SAR(128) 8, SIGNEXTEND(15) 7, SHL(128) 9, ADD/SUB/AND/OR.
- Pool.sol 17.
- Hooks.sol 10.
- NonzeroDeltaCount.sol 3: TLOAD, ADD/SUB, TSTORE.
- CurrencyDelta.sol 1.

The proofs cover every layout and every literal class, so they cover the unattributed instances as well.

## 2. Value equality (`harness/z3_ledger.py`, port in `harness/port.py`)

Each layout proof states two things. First, the result in every location it claims (general register, AVX register, stack slot, literal) equals the EVM value. Second, every other element on the virtual stack, register-pressure fillers included, keeps its value in every location.

Layout space:
- **Operand locations:** {G, A, S(moved from gpr), S(moved from avx), G+S, A+S, G+A, G+A+S} and "same element".
- **Liveness:** live or dead.
- **Register pressure:** free or no free general/AVX register.
- **Operand order:** both orders for commutative ops (the `get_stack_elem_general_order_index` swap).
- **Literals:** symbolic within limb classes, with the branch decisions taken on the class (asserted).
  - AND/OR/XOR use Z, P, U, W, N, M, which separate 0, int32 positive, uint32, wide, int32 negative and all-ones: 1,296 patterns.
  - ADD/SUB use Z, P, B (int32 negative, including -1) and X (no int32 encoding): 256 patterns covering all 2^256 values.
  - Immediates are modelled as asmjit encodes them, with `static_cast<int32_t>` and sign-extension.

| Section | Emitter functions | Layouts | UNSAT | SAT/unknown |
|---|---|---|---|---|
| binop_nonlit | add#1, sub#1, and_#1, or_#1, xor_#1, prepare/get_*_arguments, release_general_reg, general_bin_instr (5771), avx_or_general_bin_instr (6111) | 10,368 | 10,368 | 0/0 |
| binop_lit | same, with one literal operand in L / L+A / L+G / L+S across all class patterns | 102,528 | 102,528 | 0/0 |
| not_ | not_ (3065), get_una_arguments (5872) | 64 | 64 | 0/0 |
| shift | shift_by_literal (5169), shift_general_reg_or_stack_offset_by_literal (4944, including the register-table swap), shift_avx_reg_by_literal (5082); SAR/SHL/SHR, every count 0..256, plus 300 and 2^255+7 | 13,986 | 13,986 | 0/0 |
| signext | signextend (2592), signextend_by_literal_ix (4660), signextend_general_reg_or_stack_offset_by_int8 (4555), signextend_avx_reg_by_int8 (4492); index 0..32 and 2^200 | 680 | 680 | 0/0 |
| mload | read_mem_be (2346), mov_mem_be_to_general_reg, bswap_to_ymm (2315) | 2 | 2 | 0/0 |
| mstore | mov_stack_elem_to_mem_be (2360), mov_literal_to_mem, mov_literal_to_ymm (2031); every location, plus a literal value in all 1,296 classes of its bswap | 1,328 | 1,328 | 0/0 |
| membound | is_bounded_by_bits<28> (6197), touch_memory's offset check: jump <=> offset >= 2^28, register = offset, live operand kept | 17 | 17 | 0/0 |
| abi | spill_caller_save_regs (1073, virtual_stack.cpp:654/684), RuntimeImpl::pass (474), call_impl (483), mov_arg/mov_reg_arg/mov_stack_arg; tload, tstore, sload, sstore, call, sha3 signatures; every pointer parameter points at 32 bytes equal to the EVM operand in its own position; ctx = rbx; remaining gas; result pointer = pushed slot | 1,216 | 1,216 | 0/0 |

**Runtime byte marshalling (`harness/rt_bytes.py`, z3 over all x), all 4 UNSAT:**
- `store_be_as<bytes32_t>` equals the EVM big-endian image. This covers TSTORE/TLOAD/SSTORE/SLOAD keys, TSTORE/SSTORE values and the CALL value.
- `load_be<uint256_t>` equals the big-endian integer. This covers the TLOAD, SLOAD and SHA3 results.
- `address_from_uint256` equals the low 160 bits, big-endian. This covers the CALL recipient.
- `*value_ptr != 0` holds exactly when the value is nonzero.

**Aliasing, read from source:** `call_impl` frees the argument slots before it allocates the result slot, so the result pointer can alias an argument. `call` (call.cpp:204-216), `sha3` (keccak.hpp:31-45), `tload` and `sload` (storage.hpp:37-45, storage.cpp) read every argument before they write `*result_ptr`.

**RoData (`harness/rodata_check.py`, seed 50):** this is a port of `add32/add96/add<N>` (emitter.cpp:334-466). Every constant it hands out reads back its bytes, aligned, over 20,000 random programs and 398,081 reads, with 0 bad.

## 3. Transcription check (`harness/cppx.py`, `harness/transcribe.py`)

`cppx.py` blanks comments and strings, then locates each ported function by name and n-th definition. It lists the `as_.<mn>(` / `(as_.*GG[..])` calls in textual order, parses the GENERAL_BIN_INSTR / AVX_OR_GENERAL_BIN_INSTR `#define` tables, and reads the macro call sites (e.g. `GENERAL_BIN_INSTR(add, adc)` at 2527).

The port tags every emitted instruction with (function, definition, ordinal[, table, index]). Over 7,206 concrete layouts (32,015 instructions), at least one layout per branch, every instruction matched the C++ mnemonic at its ordinal: 0 mismatches.

Coverage: 139 of the 147 calls in 29 functions were executed. The other 8 are excluded with reasons in `results/transcribe.json`:
- general_bin_instr memory-destination: 2 calls.
- the deferred-comparison literal move.
- `mov_literal_to_mem<true,true>`.
- the register argument on the native stack.
- is_bounded_by_bits for bits >= 32: 3 calls.

## Negative controls (each the same check, with the fault planted)

| Fault | Check | Result |
|---|---|---|
| adc -> add (carry dropped) | binop_nonlit ADD, quick | 640 SAT of 640 |
| dropped borrow (sbb cin = 0) | binop_nonlit SUB, quick | 256 SAT of 320 (the 64 UNSAT are a-a) |
| zero literal limb skipped mid-chain in general_bin_instr | binop_lit ADD/SUB, quick | 30 SAT of 252 |
| zero literal limb skipped in mov_literal_to_gpq256 | binop_lit ADD/SUB, quick | 50 SAT of 252 |
| AVX NOT without the all-ones mask | not_ | 20 SAT of 64 |
| SAR fill from limb 2 instead of 3 | shift, quick | 88 SAT of 360 |
| SAR fill `sar 62` instead of 63 | shift, quick | 60 SAT of 360 |
| SIGNEXTEND index + 1 | signext, quick | 80 SAT of 100 |
| CALL gas and value swapped | abi, quick | 320 SAT of 680 (every CALL layout) |
| MLOAD limb order reversed | mload | 1 SAT of 2 (general-register path) |
| bswap shuffle table, one byte wrong | mstore, quick | 16 SAT of 44 |
| offset mask off by one bit | membound | 10 SAT of 17 |
| TSTORE key limbs reversed (`byteswap` per limb, limb order kept) | rt_bytes | SAT (store_be_as lemma) |
| address t0/t2 swapped | rt_bytes | SAT |
| load_be without bswap | rt_bytes | SAT |
| RoData first partial chunk starting at sub-index 0 | rodata_check | 6,085 bad reads |
| RoData without alignment | rodata_check | 33,068 bad reads |
| `as_.sar(x86::rax, 63)` deleted from a copy of emitter.cpp (line 4996) | transcribe | exit 1, 426 mismatches |
| `GENERAL_BIN_INSTR(add, adc)` -> `(add, add)` in a copy | transcribe | exit 1, 3,648 mismatches |
| `as_.vpcmpeqd(y_tmp, ...)` deleted from not_ in a copy | transcribe | exit 1, 136 mismatches |

## Not covered (residual)

- The register allocator is modelled, not ported: lowest free register, spill of the first unreserved one, fresh stack offsets. It is not proved that `find_available_stack_offset` never hands out a slot that still holds a live value.
- Compile-time folds of two literals use the `uint256_t` operators. `monad::sar` and `monad::signextend` were not re-proved here.
- touch_memory's address arithmetic (`add rax, [rbx+memory_data]`, the literal-offset form, and the `touched_memory_size` fast path) was read but not ported. Memory expansion (`monad_vm_runtime_increase_memory_raw_*`) was not ported either.
- The rest of the runtime-call bodies was not proved: host calls, gas accounting, `get_memory_offset`, `memmove` in mcopy, and keccak itself.
- Non-literal shifts and comparisons are cycle 048's work and were not redone.
- JUMPI/deferred-comparison interplay, block-boundary stack writes and gas checks are outside this lens (048).
- No differential against a live Monad node: `eth_call` interprets, so it cannot exercise compiled code.

## Commands (no randomness except where a seed is given)

```
W=/home/user/v4-core/research/network-risk/cycles/050/monad-compiled-ledger-dataflow; H=$W/harness
EMIT=/home/user/v4-core/research/network-risk/cycles/047/engine-map/src/monad-vm@2690448babba/category/vm/compiler/ir/x86/emitter.cpp
(cd $W/tree && forge build --build-info --extra-output-files metadata)          # out/ and cache/ deleted afterwards
python3 -I $H/sites_ledger.py $W/tree/out/PoolManager.sol/PoolManager.json $W/results/sites_ledger.json
python3 -I $H/map_sites.py $W/results/sites_ledger.json $W/results/site_map.json
python3 -I $H/z3_ledger.py binop_nonlit --out $W/results/z3_binop_nonlit.json
python3 -I $H/z3_ledger.py binop_lit --out $W/results/z3_binop_lit.json
python3 -I $H/z3_ledger.py not_,shift,signext,mload,mstore,abi --out $W/results/z3_rest.json
python3 -I $H/z3_ledger.py membound --out $W/results/z3_membound.json
python3 -I $H/rt_bytes.py ; python3 -I $H/rt_bytes.py --fault limbs-reversed|address-t0-t2|load-no-bswap
python3 -I $H/rodata_check.py --seed 50 --n 20000 [--fault partial-start-0|no-align]
python3 -I $H/transcribe.py $EMIT --out $W/results/transcribe.json
bash $H/run_transcribe_negctl.sh
# z3 negative controls: z3_ledger.py <section> [--quick] [--ops ...] --fault <adc->add|drop-borrow|skip-zero-literal-limb-mid|
#   skip-zero-literal-limb|avx-not-nomask|sar-fill-wrong-limb|sar-fill-62|signextend-ix-off-by-one|call-gas-value-swap|
#   mload-limb-order|bswap-table|bound-mask-off-by-one>   (results/z3_negctl_*.json)
```
