"""Inventory of the x86 instructions the Monad emitter can emit while a deferred comparison's eflags are live
(between Stack::push_deferred_comparison and the jcc / setcc that consumes them), extracted from emitter.cpp.

For every function on that path the script lists each `as_.<mnemonic>(` call in its line range and classifies the
mnemonic: flag-neutral (Intel SDM: no flags affected) or flag-writing.  Lines that sit in the `else` arm of
`if (stack_.has_deferred_comparison())` / `if constexpr (preserve_eflags)` are the arm NOT taken while flags are live;
they are reported separately (they are the negative control: with --negctl they are counted as reachable).

usage: python3 -I flag_inventory.py <emitter.cpp> [--negctl]
"""
import sys, re, json, os

NEUTRAL = {"mov", "movbe", "movzx", "movsxd", "lea", "setb", "setae", "seta", "setbe", "setl", "setge", "setg", "setle", "sete",
           "setne", "jb", "jae", "ja", "jbe", "jl", "jge", "jg", "jle", "je", "jne", "jmp", "push", "pop",
           "vmovaps", "vmovups", "vmovd", "vmovq", "vpinsrq", "vinserti128", "vpxor", "vpcmpeqd", "vpermq", "vpshufb",
           "bind", "align"}
# (function, first line, last line) on the path while flags are live
RANGES = [("discharge_deferred_comparison(elem, comp)", 1728, 1770), ("insert_avx_reg_without_reserv", 1120, 1127),
          ("alloc_avx_reg", 1109, 1117), ("alloc_general_reg", 1139, 1147), ("mov_general_reg_to_mem", 1903, 1911),
          ("read_context_address", 3907, 3926), ("read_evmc_tx_context_address", 3928, 3951),
          ("read_context_word", 3953, 3956), ("read_evmc_tx_context_word", 3958, 3965),
          ("read_context_uint32_to_word", 3967, 3983), ("read_evmc_tx_context_uint64_to_word", 3985, 4005),
          ("read_mem_be", 2346, 2358), ("mov_mem_be_to_general_reg", 2305, 2313), ("bswap_to_ymm", 2315, 2338),
          ("write_to_final_stack_offsets", 1384, 1692), ("mov_words_to_ymm", 2060, 2071), ("mov_literal_to_ymm", 2031, 2058),
          ("adjust_by_stack_delta", 1364, 1381), ("non_literal_jump_dest_operand", 3633, 3667),
          ("revertible_mov_stack_offset_to_general_reg", 2278, 2303), ("mov_mem_to_gpq256", 1970, 1976),
          ("conditional_jmp", 3730, 3765), ("jumpi_comparison (deferred condition: lines before the generic arm)", 3767, 3792)]
NEGCTL = "--negctl" in sys.argv


def main():
    lines = open(sys.argv[1]).read().split("\n")
    report, bad, skipped = [], [], []
    for name, lo, hi in RANGES:
        seg = lines[lo - 1:hi]
        assert any(name.split("(")[0].split(" ")[0] in l for l in seg[:8]), "range of %s does not start at its definition" % name
        in_else = False
        depth_else = None
        guard = None
        for k, l in enumerate(seg):
            ln = lo + k
            if re.search(r"if \(stack_\.has_deferred_comparison\(\)\)|if constexpr \(preserve_eflags\)", l):
                guard = "then"
            elif guard == "then" and re.match(r"\s*else\s*\{", l):
                guard = "else"
                depth_else = len(l) - len(l.lstrip())
            elif guard == "else" and re.match(r"\s*\}", l) and (len(l) - len(l.lstrip())) == depth_else:
                guard = None
            for mn in re.findall(r"as_\.(\w+)\(", l):
                mn = mn.rstrip("_")
                ent = (name, ln, mn)
                if guard == "else" and not NEGCTL:
                    skipped.append(ent)
                    continue
                report.append(ent)
                if mn not in NEUTRAL:
                    bad.append(ent)
    out = {"negctl": NEGCTL, "instructions_on_path": len(report), "mnemonics": sorted({m for _, _, m in report}),
           "flag_writing_on_path": bad, "in_arm_not_taken_while_flags_live": skipped}
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(out, open(os.path.join(here, "..", "results", "flag_inventory%s.json" % ("_negctl" if NEGCTL else "")), "w"), indent=1)
    print(json.dumps(out)[:1500])


main()
