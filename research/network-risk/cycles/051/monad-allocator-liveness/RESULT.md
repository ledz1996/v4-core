# RESULT: cycle 051 monad-allocator-liveness

This file has the same content as RESULT.json, rendered as text.

```json
{
 "unit": "cycle 051 monad-allocator-liveness",
 "verdict": "No break found: on the unmodified src/ PoolManager runtime, the ported Monad allocator (category-labs/monad @2690448babbf) keeps both invariants: every recorded location of each live virtual-stack element holds its value, and no two live elements own one register or stack offset. This holds on every real block and on 37,605 synthetic entry states of the 109 ledger blocks.",
 "provenance": {
  "monad_commit": "2690448babbf (short SHA; full SHA not resolvable: gh api returned 403). Files fetched from raw.githubusercontent.com/category-labs/monad/2690448babbf into src/monad/ and treated as data (read only, never executed or built).",
  "rebuilt_fresh": "Everything in this directory was built in this cycle; nothing pre-existed. That covers the private tree build, the allocator port (harness/alloc.py), the driver (harness/driver.py), the z3 fold proofs (harness/z3_folds.py) and the operand-level extractor and comparator (harness/cppx2.py, harness/transcribe2.py).",
  "reused_and_checked": "Cycle 050 harness files, as named by the brief: sites_ledger.py, port.py, cppx.py and transcribe.py, plus their imports x86m.py, layouts.py and z3_ledger.py. They are copied unchanged into harness/p050 and checked by rerunning them: the mnemonic transcription gives 0 mismatches and 0 uncovered, and the 050 cutter gives 913 blocks.",
  "seed": 51,
  "build": "private tree/ (copy of src, foundry.toml, remappings, snapshots; empty test/), solc 0.8.26, viaIR, 44444444 runs, cancun; forge build --build-info --skip test --skip script"
 },
 "commands": [
  "cd tree && forge build --build-info --skip test --skip script > ../results/forge_build.log",
  "python3 -I harness/p050/sites_ledger.py tree/out/PoolManager.sol/PoolManager.json results/sites_ledger.json",
  "cd harness/p050 && python3 -I transcribe.py $W/src/monad/emitter.cpp --out $W/results/transcribe_mnemonic.json",
  "python3 -I harness/driver.py tree/out/PoolManager.sol/PoolManager.json results/drive_full.json --synthetic 300 --seed 51",
  "python3 -I harness/driver.py tree/out/PoolManager.sol/PoolManager.json results/negctl_lowest-offset-ignores-occupancy.json --fault lowest-offset-ignores-occupancy --synthetic 20 --seed 51",
  "python3 -I harness/driver.py tree/out/PoolManager.sol/PoolManager.json results/negctl_release-keeps-owner.json --fault release-keeps-owner --synthetic 20 --seed 51",
  "python3 -I harness/z3_folds.py results/z3_folds.json results/drive_full.json",
  "python3 -I harness/transcribe2.py src/monad/emitter.cpp --out results/transcribe_operands.json",
  "python3 -I harness/transcribe2.py results/emitter_negctl.cpp --out results/transcribe_operands_negctl.json   (emitter_negctl.cpp = emitter.cpp with line 4981 value_mem.addOffset(24) -> 16)"
 ],
 "results": {
  "allocator_drive": {
   "real_blocks": 913,
   "real_instructions": 9835,
   "ledger_blocks": 109,
   "real_violations": 0,
   "synthetic_configs": 345,
   "synthetic_cases": 37605,
   "synthetic_violations": 0,
   "leaks": 0,
   "entry_states": "Each of the 109 ledger blocks is run from 345 entry configurations. 45 are structured: 9 input-location kinds (literal, gpr, avx, stack offset and mixed) times 5 register-pressure settings (none free up to all avx and gpr full; deep stack of 18 when avx pressure is 13 or more). The other 300 are drawn at random with seed 51. The real chain also runs every block from its own begin_new_block state.",
   "real_coverage": {
    "spill_avx_reg_range(5)": 680,
    "release copy+swap": 256,
    "final dependency": 584,
    "preferred offset": 405,
    "spill_avx_reg_range(0)": 270,
    "lowest-available offset": 184,
    "final cycle": 97,
    "revertible": 53,
    "release spill": 41,
    "spill_general_reg": 28
   },
   "synthetic_coverage": {
    "final spill_elem (no free avx)": 1949,
    "spill_elem new offset": 527,
    "spill_avx_reg": 5061,
    "spill_general_reg": 7883,
    "final cycle": 962,
    "lowest-available offset": 8377,
    "revertible (spill)": 112
   }
  },
  "negative_controls": {
   "lowest_offset_ignores_occupancy": {
    "real_violations": 13745,
    "ledger_block_violations": 1608,
    "synthetic_violations": 335253,
    "first": "block 537 pc 549 KECCAK256: (2) offset -7 owned by E293 and E301; (1) offset -7 holds 301"
   },
   "release_keeps_owner": {
    "real_violations": 1800,
    "ledger_block_violations": 140,
    "synthetic_violations": 24197,
    "leaks": 792
   },
   "operand_displacement": {
    "file": "results/emitter_negctl.cpp",
    "change": "line 4981 addOffset(24)->addOffset(16)",
    "operand_mismatches": 1,
    "mismatch": "shift_general_reg_or_stack_offset_by_literal ordinal 1 line 4982 mov operand 1: C++ displacement {16}, port [rbp+6456] (= 24 mod 32)",
    "mnemonic_only_transcribe_exit": 0
   }
  },
  "fold_census": {
   "literal_literal_folds": 1,
   "fold": "AND(0x0, 2^160-1)=0 at block 13583 pc 13638 (PoolManager.sol:80); C++ model agrees",
   "sar_signextend_shl_shr_folds_in_runtime": 0,
   "z3": {
    "nominal_unsat": [
     "SHL",
     "SHR",
     "SAR",
     "SIGNEXTEND",
     "ADD",
     "SUB",
     "AND",
     "OR",
     "XOR",
     "NOT"
    ],
    "negative_controls_sat": [
     "shl limb",
     "shr tail mask",
     "sar fill limb",
     "signextend int16",
     "add carry drop"
    ],
    "seconds": 15
   }
  },
  "transcription": {
   "mnemonic": {
    "layouts": 7206,
    "instructions": 32015,
    "functions": 29,
    "cpp_calls": 147,
    "covered": 139,
    "mismatches": 0,
    "uncovered": 0
   },
   "operand": {
    "instructions": 32015,
    "operands": 67500,
    "compared": 17749,
    "by_kind": {
     "disp": 13962,
     "width": 3072,
     "imm": 535,
     "reg": 180
    },
    "arity_skipped": 48,
    "mismatches": 0
   }
  }
 },
 "clean": [
  {
   "surface": "Monad allocator at the PoolManager ledger blocks (CurrencyDelta, NonzeroDeltaCount, PoolManager 291-377, ERC6909, Currency, BalanceDelta, Hooks): invariants (1) and (2) plus owner-map, free-queue and available-set consistency",
   "method": "Line-by-line Python port of virtual_stack.cpp and the emitter allocator (find_available/alloc/spill/release/insert_stack_offset, release_general_reg, alloc_or_release, spill_*, revertible mov, write_to_final_stack_offsets). It is driven opcode by opcode over the real runtime blocks cut by sites_ledger.py, and checked after every opcode and at each terminator.",
   "cases": "913 real blocks / 9835 instructions; 109 ledger blocks x 345 entry configs = 37605 synthetic cases; 0 violations, 0 leaks",
   "negative_control": "lowest-offset-ignores-occupancy gives 13745 real and 335253 synthetic violations; release-keeps-owner gives 1800 real and 24197 synthetic violations"
  },
  {
   "surface": "Compile-time literal folds: monad::sar, signextend, shl, shr and the uint256 + - & | ^ ~ operators",
   "method": "Census of literal-literal folds in the runtime (1 fold: AND). z3 proof over all 256-bit inputs of the uint256.hpp transcriptions against EVM semantics.",
   "cases": "10 unsat proofs plus 1 concrete census fold",
   "negative_control": "5 planted transcription faults, each sat"
  },
  {
   "surface": "Operand-level transcription of the 050 port against emitter.cpp (fixed registers and widths, immediates, memory displacements)",
   "method": "harness/cppx2.py extracts per-argument constraints. harness/transcribe2.py records the port's operands over the 7206 050 layouts and compares them.",
   "cases": "32015 instructions, 17749 operands compared, 0 mismatches",
   "negative_control": "one displacement changed (4981: 24->16) gives an operand mismatch; mnemonic-only transcribe.py stays at exit 0 on the same file"
  },
  {
   "surface": "Runtime calls whose result offset aliases a freed argument offset (SLOAD, TLOAD, KECCAK256, CALL, STATICCALL, MUL, DIV, SDIV, MULMOD)",
   "method": "Code reading: storage.cpp, keccak, call.cpp and math.S (monad_vm_runtime_mul) all read every input before the result store. Each occurrence is counted in the drive.",
   "cases": "84 real occurrences, 1388 synthetic",
   "negative_control": "In the allocator model, freeing the argument offset without clearing ownership (release-keeps-owner) is flagged. The value-level ordering of math.S was not emulated."
  }
 ],
 "leads": [],
 "residual": [
  "CALLDATALOAD (44), BYTE (2), non-literal SHL/SHR (28), MUL/DIV/SDIV/SMOD/MULMOD (44) and context reads use a generic allocation-level lowering (inputs consumed, result allocated per the C++ entry path). Their internal temporaries, such as CALLDATALOAD's spill_avx_reg_range(14), are not ported instruction by instruction.",
  "Location tags are tracked at Gpq256-group granularity. Limb permutation inside a group and value semantics per opcode rely on the 050 z3 proofs and are not rechecked here.",
  "Synthetic entry states are sampled (45 structured + 300 random, seed 51), not exhaustive. The block_prologue >1024 stack-height path is not modelled.",
  "The operand comparison checks fixed registers, widths, immediates and displacements. Symbolic register operands (dst_gpq[i]) are not compared, and a displacement indexed by a loop variable is checked only for membership in its domain set. 48 calls with differing arity are skipped.",
  "runtime::mul alias safety rests on reading math.S; no emulation was done.",
  "The full monad commit SHA was not resolved (403); the short SHA 2690448babbf is used."
 ]
}
```
