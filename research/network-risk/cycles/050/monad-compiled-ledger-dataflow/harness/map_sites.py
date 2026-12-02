"""Map the brief's source sites to the PoolManager runtime instructions and to the emitter function that lowers
each one, from results/sites_ledger.json (sites_ledger.py output).

usage: python3 -I map_sites.py <sites_ledger.json> <out.json>
"""
import sys, json, re
from collections import Counter, defaultdict

RANGES = {
    "src/libraries/CurrencyDelta.sol": [(12, 14), (35, 39)],
    "src/libraries/NonzeroDeltaCount.sol": [(20, 32)],
    "src/PoolManager.sol": [(354, 364), (368, 377)],
    "src/ERC6909.sol": [(26, 28), (41, 43), (80, 80), (86, 86)],
    "src/types/Currency.sol": [(48, 48), (60, 73)],
    "src/types/BalanceDelta.sol": [(14, 46), (61, 70)],
    "src/libraries/Hooks.sol": [(248, 315)],
    "src/libraries/Pool.sol": [(373, 405), (499, 508)],
}
W = (1 << 256) - 1
M64 = (1 << 64) - 1


def limb_class(x, fine=True):
    if x == 0:
        return "Z"
    if x < 1 << 31:
        return "P"
    if x < 1 << 32:
        return "U"
    if x <= M64 - (1 << 31):
        return "W"
    if x < M64:
        return "N"
    return "M"


def pattern(v):
    return "".join(limb_class((v >> (64 * i)) & M64) for i in range(4))


def lit(s):
    return int(s[4:], 16) if s and s.startswith("lit:") else None


def lowering(r):
    op, o = r["op"], r["operands"]
    a, b = (o + [None, None])[:2]
    la, lb = lit(a), lit(b)
    same = b == "same"
    if op in ("ADD", "SUB", "AND", "OR", "XOR"):
        fn = {"ADD": "add", "SUB": "sub", "AND": "and_", "OR": "or_", "XOR": "xor_"}[op]
        if la is not None and lb is not None:
            return "fold (compile-time)", None
        if op == "XOR" and same:
            return "fold to 0 (same element)", None
        for v, other in ((la, "a"), (lb, "b")):
            if v is None:
                continue
            if op == "ADD" and v == 0:
                return "identity", None
            if op == "SUB" and other == "b" and v == 0:
                return "identity", None
            if op == "AND" and v in (0, W):
                return "fold/identity", None
            if op in ("OR",) and v in (0, W):
                return "fold/identity", None
            if op == "XOR" and v == 0:
                return "identity", None
        lp = pattern(la if la is not None else lb) if (la is not None or lb is not None) else None
        if op in ("ADD", "SUB"):
            return "%s#1 -> get_general_dest_and_source -> general_bin_instr" % fn, lp
        return "%s#1 -> get_avx_or_general_arguments_commutative -> avx_or_general_bin_instr" % fn, lp
    if op == "NOT":
        return ("fold" if la is not None else "not_ (general: 4x not | avx: vpcmpeqd+vpxor | rodata vpxor)"), None
    if op in ("SAR", "SHL", "SHR"):
        if la is not None and lb is not None:
            return "fold", None
        if la is not None:
            if la == 0:
                return "identity", None
            if la >= 256 and op != "SAR":
                return "fold 0", None
            return "shift_by_literal(%d) -> shift_general_reg_or_stack_offset_by_literal | shift_avx_reg_by_literal" % min(la, 256), None
        return "shift_by_non_literal (cycle 048 z3_shift_byte.py)", None
    if op == "SIGNEXTEND":
        if la is not None and lb is not None:
            return "fold", None
        if la is not None:
            return ("identity (ix>=31)" if la >= 31 else "signextend_by_literal_ix(%d)" % la), None
        return "signextend_by_non_literal (NOT ported here)", None
    if op == "MLOAD":
        return "touch_memory + read_mem_be (movbe x4 | vpermq+vpshufb)", None
    if op == "MSTORE":
        return "touch_memory + mov_stack_elem_to_mem_be" + (" (literal value %s)" % pattern(int.from_bytes(lb.to_bytes(32, 'big'), 'little')) if lb is not None else ""), None
    return "call_runtime(%s): RuntimeImpl::pass/call_impl, literals via rodata add32" % op.lower(), None


def main():
    d = json.load(open(sys.argv[1]))
    out = []
    for r in d["ledger_sites"]:
        src = r.get("src") or ""
        m = re.match(r"(\S+):(\d+)", src)
        if not m:
            continue
        p, line = m.group(1), int(m.group(2))
        if p not in RANGES or not any(lo <= line <= hi for lo, hi in RANGES[p]):
            continue
        low, lp = lowering(r)
        out.append(dict(pc=r["pc"], op=r["op"], src=src, operands=r["operands"], lowering=low, literal_pattern=lp))
    c = Counter((x["op"], x["lowering"].split(" (")[0] if not x["lowering"].startswith("shift_by_literal") else x["lowering"].split(" ->")[0]) for x in out)
    by_file = defaultdict(int)
    for x in out:
        by_file[x["src"].split(":")[0]] += 1
    json.dump(dict(sites=out, summary={"%s | %s" % k: v for k, v in sorted(c.items())}, by_file=by_file), open(sys.argv[2], "w"), indent=1)
    for k, v in sorted(c.items()):
        print("%-11s %-95s %d" % (k[0], k[1][:95], v))
    print(dict(by_file))
    pats = Counter((x["op"], x["literal_pattern"]) for x in out if x["literal_pattern"])
    print("literal patterns:", dict(pats))


if __name__ == "__main__":
    main()
