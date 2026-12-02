# Cycle 051 / monad-memory-keccak-slot: RESULT

**No invariant break found.** On Monad's compiled memory path (monad @2690448babbf), the bytes that KECCAK256 hashes at the delta-slot site, the ERC-20 payout calldata, its return copy and `mload(0)`, and the hook-return copy and parse reads all match a byte-array EVM memory model. This holds for every expansion and reallocation path. z3 gives UNSAT on every reachable path. Every planted fault returns SAT or a transcription mismatch.

## Earlier material in the work directory
The directory did not exist when this run started, so there was no earlier draft to check. Everything here was built in this run. Nothing was kept from earlier cycles. Cycle 050's directory was used only to find the monad commit id.

## Source fetched (untrusted data, never executed)
- `git clone --filter=blob:none --no-checkout https://github.com/category-labs/monad.git`, then sparse checkout of `2690448babbf78f664611aa7c4382446ad1a174e` (commit message "snapshot: halve the load flush threshold, add --load-buffer-size").
- Files kept in `src/monad@2690448babbf/category/`:
  - `vm/compiler/ir/x86/emitter.{cpp,hpp}`
  - `vm/runtime/*` (memory.hpp, keccak.hpp, types.hpp, context.S, context.cpp, call.cpp, data.cpp, …)
  - `core/runtime/non_temporal_memory.hpp`
  - `vm/vm.cpp`
- The `.git` directory was deleted afterwards.

## src/ sites, from the compiler output of this checkout
`harness/sol/Sites.sol` wraps the library code at these sites. It was compiled with solc 0.8.26 using via-ir, 44444444 optimizer runs and cancun; the assembly is in `results/sites.asm`.

| Site | Opcode sequence |
|---|---|
| `CurrencyDelta._computeSlot` (CurrencyDelta.sol:10-15) | `MSTORE(0x00, and(t,mask))`, `MSTORE(0x20, and(c,mask))`, `KECCAK256(0x00, 0x40)` |
| `Currency.transfer` ERC-20 branch (Currency.sol:60-73) | `MSTORE(fmp, sel)`, `MSTORE(fmp+4, to)`, `MSTORE(fmp+0x24, amt)`, `CALL(gas, cur, 0, fmp, 0x44, 0, 0x20)`, `MLOAD(0)`, then 3 cleanup `MSTORE`s at fmp, fmp+0x20, fmp+0x40 |
| `Hooks.callHook` (Hooks.sol:140-149) | `RETURNDATACOPY(result+0x20, 0, rds)` |

No MCOPY appears at these sites.

## Monad mechanism: what was read, ported and checked
- **Ops through `call_runtime`.** KECCAK256, MCOPY, RETURNDATACOPY and CALL all go through `call_runtime` (emitter.hpp:409, 504, 449, 546):
  - `runtime::sha3` (keccak.hpp:28-46)
  - `mcopy` (memory.hpp:55-70), which calls `std::memmove`
  - `returndatacopy` (data.cpp:164-191)
  - `call_impl` (call.cpp:57-193)
- **Ops compiled inline.** MLOAD and MSTORE go through `Emitter::touch_memory` (emitter.cpp:6277-6383), which has three forms:
  - a literal form (`cmp dword [rbx+size], read_end; jae; mov rdi, read_end`)
  - a register form (`lea rdi,[rax+read_size]; cmp; jae`, then `add rax,[rbx+memory_data]`)
  - a fast path keyed on `touched_memory_size`
- **Expansion** is `monad_vm_runtime_increase_memory_raw_{v1,mip3}` (context.S:36-200) plus `monad_vm_runtime_increase_capacity` (context.cpp:47-76):
  - copies `old_total` bytes into a new buffer
  - zeroes the new buffer up to `2*new_total`
  - repoints `memory.data`
- **Sub-call memory.**
  - The child starts at `data+size` (call.cpp:171-173).
  - `return_to` zeroes the child's region and repoints the parent after a reallocation (types.hpp:357-378).
  - `return_to` runs on every exit path (vm.cpp:91, 129).
  - The output buffer is a `malloc` copy (context.cpp:190-243).
- **Bound check.** `is_bounded_by_bits<28>` (emitter.cpp:6197-6275) and the big-endian word store/load (emitter.cpp:2305-2385).

## Method
- **`harness/port.py`.** Each ported asm instruction is an operand tuple with its file and line.
  - `context.S` raw_v1 and raw_mip3 are fully ported, together with the `#define` displacements and the `static_assert` offsets in types.hpp.
  - `touch_memory` is ported in all its emitted forms.
  - The `is_bounded` branches, the bswap/movbe code and the C++ runtime lines are cited.
- **`harness/transcription.py`.** An operand-level transcription check: it renders every tuple, compares it with the cited source lines (ignoring whitespace) and verifies the operand tokens. Result: 142 checks, 0 mismatches.
- **`harness/model.py`.** A z3 model (z3 4.12.6) with:
  - a mini x86 interpreter (32-bit writes zero-extend; CF/ZF/SF flags) that runs the ported raw_v1 and raw_mip3 code
  - C++ ports of `expand_memory`, `get_memory_offset`, `increase_capacity`, sha3, mcopy, returndatacopy, `call_impl`'s memory steps, and the child-frame effect (with and without child reallocation)
- **Reference and invariant.** The reference is a byte-array EVM memory model: bytes beyond the size are zero, and the size grows to `ceil32(end)`. The invariant compared is:
  - frame size equals EVM msize
  - parent offset unchanged
  - for every j < capacity, `buf[P+j] == evm[j]` (so bytes in `[size, capacity)` stay zero)
  - capacity ≥ size
- **Initial state.** Fully symbolic:
  - memory bytes and size Se (word-aligned, ≤ 2^28)
  - capacity ≥ Se
  - parent total P ≤ 2^26
  - an arbitrary junk buffer beyond capacity
- **Memory-size states.** Each op forks into three paths:
  - size ≥ off+size (no expansion)
  - expansion within capacity
  - expansion with reallocation
- **Gas.** By default `GAS_FREE` drops the nonlinear gas conditions on continuing paths. This only enlarges the set of states checked, so it cannot hide a counterexample (UNSAT stays valid).

## Results (UNSAT = no counterexample)
| Surface | Domain | Result |
|---|---|---|
| Delta-slot sequence `mstore(0,t); mstore(0x20,c); keccak(0,0x40)` | All feasible touch paths (infeasible ones pruned) × keccak expansion paths × {V1, MIP3}. Checks: hashed bytes == `be(t)‖be(c)`, == EVM bytes, invariant holds | 36 queries, all UNSAT: 12 on reachable paths. The other 24 are keccak expansion branches that cannot be reached once two MSTOREs have made size ≥ 0x40. |
| KECCAK256 generic | off ∈ {0, 0x20, 0x40, symbolic fmp ∈ [0x80, 2^28)} × size ∈ {32, 64, 68} × 3 paths × {V1, MIP3} | 72 UNSAT |
| MSTORE/MLOAD literal form | off ∈ {0, 0x20, 0x40} × 3 paths × {V1, MIP3} | all UNSAT |
| MSTORE/MLOAD register form | symbolic off ∈ [0x80, 2^28), which covers fmp, fmp+4, fmp+36, fmp+0x20, fmp+0x40 and result+0x20/0x40/0x60. Checks address == data+off, bytes, invariant | all UNSAT. V1 MSTORE path2 hit the 600 s timeout as one query but is UNSAT when split into 3 byte regions (`run_mem_split.log`). V1 path0 is UNSAT as one query (545 s). |
| `touched_memory_size` fast path | (rs0, rs) ∈ {(32,32), (32,1), (1,1), (1,32)}, arbitrary growth between touches. Checks [off, off+rs) ≤ size and size == msize | 34 UNSAT (`run_fastpath_bounded.log`) |
| CALL payout `call(...,fmp,68,0,32)` | calldata bytes == EVM [fmp, fmp+68); after the child (scribble + return_to, with/without child reallocation) and the copy of min(32, L ≤ 64) bytes to 0: invariant holds | 24 UNSAT |
| RETURNDATACOPY(result+0x20, 0, rds) | rds ∈ (0, 0x80], symbolic result | 6 UNSAT |
| MCOPY / memmove | size {32, 64, 68} × overlap/non-overlap × 3 paths × {V1, MIP3}, dst and src < 2^16 | 36 UNSAT |
| `is_bounded_by_bits<28>` | Live-reg, non-live-reg and stack branches; imm32 mask sign extension | 3 UNSAT |
| Big-endian word store | movbe loop and `bswap_to_ymm` (vpermq 27 + vpshufb table) == EVM byte order | UNSAT ×2 |

Totals:
- `run_main.log`: 259 queries, 258 UNSAT, 1 timeout (covered by the split run).
- `run_mem_split.log`: 96 queries, 95 UNSAT, 1 timeout (covered by the main run's UNSAT for the same path).
- `run_fastpath_bounded.log`: 37 UNSAT.

## Negative controls (each one fires)
| Planted fault | Same check returns |
|---|---|
| Fast-path bound off by 32 (`touched+32 >= read_size`) | SAT ×6 (`nc_fastpath32.log`). Seen with rs0=1, rs=32: monad size < EVM msize. |
| Expansion that does not zero new bytes (`increase_capacity` without bzero) | SAT ×6 on the delta slot (`nc_nozero_delta.log`) and SAT ×16 on mstore/mload (`nc_nozero_mem.log`) |
| memmove copying forward on overlap | SAT 18/18 (`nc_memmove_fwd.log`). The same domain with correct memmove: 0/18 (`ctl_memmove_same_domain.log`). |
| One displacement changed in a copy of emitter.cpp | Transcription mismatch in each case (`nc_transcription.log`): line 6372 `lit` → `lit + 8`; line 6346 `read_size` → `read_size - 32`; line 2323 vpermq 27 → 30. Same for context.S line 82 `memory_size_offset` → `memory_capacity_offset`. |
| Literal-form displacement +8 in the semantic port | SAT ×12 on the delta slot (`nc_litdisp.log`) |
| Child `return_to` without bzero | `call return` SAT 12/12; calldata stays UNSAT (`nc_nochildzero.log`) |
| `is_bounded` mask zero-extended instead of sign-extended | SAT ×3 (`nc_maskzx.log`) |
| vpermq immediate 30 instead of 27 | `bswap_to_ymm` SAT (`bswap.log`) |

## Not covered (read-only limits)
- **libc.** `std::memmove`, `std::copy_n`, `memcpy` and `aligned_alloc` are taken to follow the C standard. The keccak256 primitive itself was not checked; only its input bytes were.
- **Hand review only.** The is_bounded AVX branch (`vptest` + `vmovd eax`) was not modelled by z3.
- **Register allocation.** The fast path relies on the stack element's register state; register allocation and spilling around `touch_memory` were reviewed by reading, not modelled:
  - `release_volatile_general_reg`
  - `spill_avx_reg_range(5)`
  - the non-live `is_bounded` branch, which clobbers the element's registers but returns `rax`
- **Child frame.** The child's own execution was modelled as arbitrary bytes inside its region. Grandchild chains and multiple reallocations were not unrolled.
- **Not this lens.** The MIP-3 8 MB transaction memory cap and liveness were not examined; that belongs to another unit.
- **Observation that is not a lead.** keccak.hpp:32 leaves `Memory::Offset offset;` uninitialized when size == 0, and line 44 still forms `data + *offset`. With length 0 no byte is read. The src/ sites use size 0x40, so this is not on a reachable path that matters.

## Commands
Run these from the work directory:
```
python3 -I harness/transcription.py src/monad@2690448babbf                       # 142 checks, 0 mismatches
python3 -I harness/transcription.py src/monad@2690448babbf category/vm/compiler/ir/x86/emitter.cpp=results/nc/emitter_disp.cpp   # 1 mismatch (NC)
python3 -I harness/model.py                       # all checks (~76 min, 1 core) -> results/run_main.log
python3 -I harness/model.py mem --split           # region-split MSTORE queries
python3 -I harness/model.py fastpath bounded
python3 -I harness/model.py fastpath --nc fastpath32
python3 -I harness/model.py delta --nc nozero ; python3 -I harness/model.py mem --nc nozero
python3 -I harness/model.py mcopy --nc memmove_fwd ; python3 -I harness/model.py mcopy --nc memmove_ctl
python3 -I harness/model.py delta --nc litdisp ; python3 -I harness/model.py call --nc nochildzero
python3 -I harness/model.py bounded --nc maskzx ; python3 -I harness/bswap.py ; python3 -I harness/bswap.py --nc perm
/root/.local/share/svm/0.8.26/solc-0.8.26 --via-ir --optimize --optimize-runs 44444444 --evm-version cancun --base-path /home/user/v4-core harness/sol/Sites.sol --asm   # run with cwd = harness/sol
```
- **Seeds.** None; z3 results are deterministic.
- **Monad commit.** `2690448babbf78f664611aa7c4382446ad1a174e`
- **Housekeeping.** No forge tree was created, so there is no `tree*/out` or `tree*/cache` to delete.
