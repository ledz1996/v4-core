"""Site list for cycle 049 / monad-compiled-ledger-dataflow: every ADD, SUB, AND, OR, XOR, NOT, MLOAD, MSTORE,
MSTORE8, MCOPY, KECCAK256, CALL, STATICCALL, DELEGATECALL, TLOAD, TSTORE, SLOAD, SSTORE, CALLVALUE, CALLER, ADDRESS,
RETURNDATASIZE, RETURNDATACOPY, GAS, LOGn, CALLDATACOPY, CODECOPY, SELFBALANCE of this checkout's PoolManager runtime,
with the Monad emitter function it takes (category/vm/compiler/ir/x86/emitter.cpp @ 2690448babbf) and its source line.

Basic blocks are cut as BasicBlocksIR (basic_blocks.hpp:428, reread in this cycle) cuts them; blocks_of() and the
opcode table are taken from research/network-risk/cycles/048/monad-compiled-guards/harness/sites.py (reread, kept).
The virtual stack replays the emitter's literal folding so that an operand is classified as the emitter sees it:
literal (with its value), the same element as the other operand, or dynamic.  Register allocation is not replayed
(the proofs cover every location kind).  Whether the virtual stack survives a JUMPI fall-through depends on the
allocator (emitter.cpp:3499 `missing_spill_count`); the list is produced for both extremes:
   keep    the stack survives whenever the fall-through block is not a jump destination (most literals known)
   reset   it never survives (fewest literals known)
A site whose path differs between the two is marked.

usage: python3 -I ledger_sites.py <artifact PoolManager.json> <out.json>
"""
import sys, json, os, re
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sites48 import OPS, blocks_of, s256, W
from emport import Lit

M64 = (1 << 64) - 1
RUNTIME = {"KECCAK256": "sha3", "CALL": "call", "STATICCALL": "staticcall", "DELEGATECALL": "delegatecall", "TLOAD": "tload",
           "TSTORE": "tstore", "SLOAD": "sload", "SSTORE": "sstore", "RETURNDATACOPY": "returndatacopy", "MCOPY": "mcopy",
           "CALLDATACOPY": "calldatacopy", "CODECOPY": "codecopy", "LOG0": "log0", "LOG1": "log1", "LOG2": "log2", "LOG3": "log3",
           "LOG4": "log4", "SELFBALANCE": "selfbalance", "BALANCE": "balance", "EXTCODESIZE": "extcodesize",
           "EXTCODEHASH": "extcodehash", "EXTCODECOPY": "extcodecopy", "CREATE": "create", "CREATE2": "create2", "BLOCKHASH": "blockhash",
           "CALLCODE": "callcode", "BLOBHASH": "blobhash"}
CTX = {"CALLER": "caller :3131 -> read_context_address :3907", "ADDRESS": "address :3125 -> read_context_address :3907",
       "CALLVALUE": "callvalue :3137 -> read_context_word :3953 -> read_mem_be :2346",
       "RETURNDATASIZE": "returndatasize :3152 -> read_context_uint32_to_word :3967", "GAS": "gas :3106"}


class E:
    n = 0

    def __init__(self, lit=None):
        E.n += 1
        self.id = E.n
        self.lit = lit
        self.tms = 0


def cls(v):
    return "".join(Lit.classify((v >> (64 * i)) & M64) for i in range(4))


def shape(e, other=None):
    if other is not None and e is other:
        return "same"
    return ("lit:" + hex(e.lit)) if e.lit is not None else "dyn"


def interpret(code, blocks, keep_mode):
    sites = []
    stack = []
    keep = False
    for bi, b in enumerate(blocks):
        if not keep:
            stack = []
        keep = False
        gas_after = sum(OPS[op][3] for _, op, _ in b["instrs"]) + {"JumpI": 10, "Jump": 8, "SelfDestruct": 5000}.get(b["term"], 0)

        def pop():
            return stack.pop() if stack else E()

        def rec(pc, name, path, **kw):
            sites.append(dict(pc=pc, op=name, block=b["offset"], path=path, **kw))

        for pc, op, imm in b["instrs"]:
            name = OPS[op][0]
            gas_after -= OPS[op][3]
            if name.startswith("PUSH"):
                stack.append(E(lit=imm))
            elif name.startswith("DUP"):
                i = op - 0x7f
                while len(stack) < i:
                    stack.insert(0, E())
                stack.append(stack[-i])
            elif name.startswith("SWAP"):
                i = op - 0x8f
                while len(stack) < i + 1:
                    stack.insert(0, E())
                stack[-1], stack[-1 - i] = stack[-1 - i], stack[-1]
            elif name == "POP":
                pop()
            elif name in ("CODESIZE", "PC"):
                stack.append(E(lit=len(code) if name == "CODESIZE" else pc))
            elif name in CTX:
                rec(pc, name, CTX[name], remaining_base_gas=gas_after if name == "GAS" else None, emits=True)
                stack.append(E())
            elif name in ("ADD", "SUB", "AND", "OR", "XOR"):
                a, c = pop(), pop()
                r = None
                path = None
                if a.lit is not None and c.lit is not None:
                    r = E(lit={"ADD": (a.lit + c.lit) & W, "SUB": (a.lit - c.lit) & W, "AND": a.lit & c.lit,
                               "OR": a.lit | c.lit, "XOR": a.lit ^ c.lit}[name])
                    path = "folded at compile time (alloc_literal)"
                elif name == "XOR" and a is c:
                    r, path = E(lit=0), "same element -> literal 0"
                elif name == "ADD" and (a.lit == 0 or c.lit == 0):
                    r, path = (c if a.lit == 0 else a), "identity: returns the other operand, no code"
                elif name == "SUB" and c.lit == 0:
                    r, path = a, "identity: returns the minuend, no code"
                elif name == "AND" and (a.lit == W or c.lit == W):
                    r, path = (c if a.lit == W else a), "identity: returns the other operand, no code"
                elif name == "AND" and (a.lit == 0 or c.lit == 0):
                    r, path = E(lit=0), "literal 0, no code"
                elif name in ("OR", "XOR") and (a.lit == 0 or c.lit == 0):
                    r, path = (c if a.lit == 0 else a), "identity: returns the other operand, no code"
                elif name == "OR" and (a.lit == W or c.lit == W):
                    r, path = E(lit=W), "literal 2^256-1, no code"
                lit = a.lit if a.lit is not None else c.lit
                if r is None:
                    r = E()
                    if name in ("ADD", "SUB"):
                        fn = {"ADD": "add :2499 -> get_general_dest_and_source(commutative) :5723 -> general_bin_instr<add,adc> :5771",
                              "SUB": "sub :2456 -> get_general_dest_and_source(non-commutative) :5723 -> general_bin_instr<sub,sbb> :5771"}[name]
                        if lit is None:
                            path = fn + "; source register or stack slot"
                        elif name == "SUB" and a.lit is not None:
                            path = fn + "; literal minuend loaded by mov_literal_to_general_reg :2262, source register or stack slot"
                        else:
                            k = cls(lit)
                            bounded = all(ch in "ZFPN" for ch in k)
                            first = next(i for i, ch in enumerate(k) if ch != "Z")
                            path = fn + "; literal source %s, limbs %d..3 emitted (%s)" % (
                                "imm32 x4" if bounded else "rodata, imm32 for the bounded limbs", first,
                                "limb classes " + k)
                    else:
                        v = {"AND": "vpand", "OR": "vpor", "XOR": "vpxor"}[name]
                        g = {"AND": "and", "OR": "or", "XOR": "xor"}[name]
                        fn = "%s -> get_avx_or_general_arguments_commutative :6061 -> avx_or_general_bin_instr :6111" % (
                            {"AND": "and_ :2747", "OR": "or_ :2808", "XOR": "xor_ :2871"}[name])
                        if lit is None:
                            path = fn + "; %s ymm (either operand in AVX or both in slots) or general_bin_instr<%s> :5771" % (v, g)
                        else:
                            k = cls(lit)
                            skip = "F" if name == "AND" else "Z"
                            path = fn + "; literal limb classes %s: %s ymm, [rodata] when the other operand is in AVX or a slot, else %s imm/mem on limbs %s" % (
                                k, v, g, [i for i, ch in enumerate(k) if ch != skip])
                    rec(pc, name, path, a=shape(a), b=shape(c, a), literal=hex(lit) if lit is not None else None, emits=True)
                else:
                    rec(pc, name, path, a=shape(a), b=shape(c, a), literal=None, emits=False)
                stack.append(r)
            elif name == "NOT":
                a = pop()
                if a.lit is not None:
                    rec(pc, name, "folded at compile time", a=shape(a), emits=False)
                    stack.append(E(lit=a.lit ^ W))
                else:
                    rec(pc, name, "not_ :3065 -> get_una_arguments :5872 -> vpxor with all-ones (AVX) or not x4 (general register)", a=shape(a), emits=True)
                    stack.append(E())
            elif name in ("MLOAD", "MSTORE", "MSTORE8"):
                size = 1 if name == "MSTORE8" else 32
                off = pop()
                val = pop() if name != "MLOAD" else None
                if off.lit is not None:
                    if off.lit >= 1 << 28:
                        tm = "touch_memory :6277: literal offset >= 2^28 -> jmp Error"
                    else:
                        tm = "touch_memory :6277 literal offset %#x: cmp memory.size, %#x; call increase_memory_raw if below" % (off.lit, off.lit + size)
                elif off.tms >= size:
                    tm = "touch_memory :6277 cached (same offset element already checked in this block): rax = low64(offset) + memory.data"
                else:
                    off.tms = size
                    tm = "touch_memory :6277 -> is_bounded_by_bits<28> :6197, size compare, call increase_memory_raw if below"
                if name == "MLOAD":
                    rec(pc, name, tm + "; read_mem_be :2346 (movbe x4 or vpermq+vpshufb)", offset=shape(off), emits=True)
                    stack.append(E())
                elif name == "MSTORE":
                    if val.lit is not None:
                        w = "mov_stack_elem_to_mem_be :2360: literal byte-swapped at compile time, mov_literal_to_ymm :2031 + vmovups"
                    else:
                        w = "mov_stack_elem_to_mem_be :2360: movbe x4 (general register) or bswap_to_ymm :2315 + vmovups"
                    rec(pc, name, tm + "; " + w, offset=shape(off), value=shape(val, off), emits=True)
                else:
                    rec(pc, name, tm + "; mstore8 :3377 (not ported in this unit)", offset=shape(off), value=shape(val), emits=True)
            elif name in RUNTIME:
                _, pops, pushes, _ = OPS[op]
                args = [pop() for _ in range(pops)]
                rec(pc, name, "call_runtime :583 -> call_runtime_impl :3476 -> RuntimeImpl::pass :474 / call_impl :483 -> runtime::%s" % RUNTIME[name],
                    args=[shape(x) for x in args], remaining_base_gas=gas_after, emits=True)
                for _ in range(pushes):
                    stack.append(E())
            else:
                # every other opcode: replay folding so literals stay known
                _, pops, pushes, _ = OPS[op]
                args = [pop() for _ in range(pops)]
                lits = [x.lit for x in args]
                r = None
                if name in ("LT", "GT", "SLT", "SGT", "EQ") and len(args) == 2:
                    a, c = args
                    if a is c:
                        r = E(lit=1 if name == "EQ" else 0)
                    elif a.lit is not None and c.lit is not None:
                        x, y = (a.lit, c.lit) if name in ("LT", "SLT", "EQ") else (c.lit, a.lit)
                        r = E(lit=int(x == y) if name == "EQ" else int(s256(x) < s256(y)) if name[0] == "S" else int(x < y))
                elif name == "ISZERO" and lits[0] is not None:
                    r = E(lit=int(lits[0] == 0))
                elif name in ("SHL", "SHR", "SAR"):
                    sh, v = args
                    if sh.lit is not None and v.lit is not None:
                        if name == "SHL":
                            r = E(lit=(v.lit << sh.lit) & W if sh.lit < 256 else 0)
                        elif name == "SHR":
                            r = E(lit=v.lit >> sh.lit if sh.lit < 256 else 0)
                        else:
                            r = E(lit=(s256(v.lit) >> min(sh.lit, 255)) & W)
                    elif sh.lit is not None and sh.lit >= 256 and name != "SAR":
                        r = E(lit=0)
                    elif sh.lit == 0:
                        r = v
                    elif v.lit is not None and (v.lit == 0 or (name == "SAR" and v.lit == W)):
                        r = v
                elif name == "BYTE":
                    ix, v = args
                    if ix.lit is not None and ix.lit >= 32:
                        r = E(lit=0)
                    elif ix.lit is not None and v.lit is not None:
                        r = E(lit=(v.lit >> (8 * (31 - ix.lit))) & 0xff)
                elif name == "MUL":
                    a, c = args
                    if a.lit is not None and c.lit is not None:
                        r = E(lit=(a.lit * c.lit) & W)
                    elif a.lit == 0 or c.lit == 0:
                        r = E(lit=0)
                    elif a.lit == 1 or c.lit == 1:
                        r = c if a.lit == 1 else a
                elif name in ("DIV", "SDIV", "MOD", "SMOD"):
                    a, c = args
                    if a.lit is not None and c.lit is not None:
                        if name == "DIV":
                            v = 0 if c.lit == 0 else a.lit // c.lit
                        elif name == "MOD":
                            v = 0 if c.lit == 0 else a.lit % c.lit
                        else:
                            x_, y_ = s256(a.lit), s256(c.lit)
                            if y_ == 0:
                                v = 0
                            else:
                                q = abs(x_) // abs(y_)
                                q = -q if (x_ < 0) != (y_ < 0) else q
                                v = (q if name == "SDIV" else x_ - q * y_) & W
                        r = E(lit=v)
                    elif a.lit == 0 or c.lit == 0:
                        r = E(lit=0)
                    elif name == "DIV" and c.lit == 1:
                        r = a
                elif name in ("ADDMOD", "MULMOD") and lits[2] is not None and lits[2] in (0, 1):
                    r = E(lit=0)
                elif name == "SIGNEXTEND" and lits[0] is not None and lits[1] is not None:
                    i, x = lits
                    if i < 31:
                        bit = 8 * i + 7
                        x = x & ((1 << (bit + 1)) - 1)
                        x = x | (W ^ ((1 << (bit + 1)) - 1)) if x >> bit else x
                    r = E(lit=x)
                if r is not None:
                    stack.append(r)
                else:
                    for _ in range(pushes):
                        stack.append(E())
        if b["term"] == "JumpI":
            pop(); pop()
            nxt = blocks[bi + 1]
            keep = (not nxt["jumpdest"]) if keep_mode == "keep" else False
    return sites


WATCH = [("src/libraries/CurrencyDelta.sol", 12, 14), ("src/libraries/CurrencyDelta.sol", 35, 39),
         ("src/libraries/NonzeroDeltaCount.sol", 20, 32), ("src/PoolManager.sol", 354, 364), ("src/ERC6909.sol", 26, 28),
         ("src/ERC6909.sol", 41, 43), ("src/ERC6909.sol", 80, 80), ("src/ERC6909.sol", 86, 86), ("src/ProtocolFees.sol", 55, 55),
         ("src/types/Currency.sol", 48, 48), ("src/types/Currency.sol", 60, 73), ("src/libraries/Pool.sol", 373, 405),
         ("src/libraries/Pool.sol", 499, 508), ("src/libraries/Position.sol", 55, 60), ("src/libraries/Position.sol", 94, 94)]


def main():
    art = json.load(open(sys.argv[1]))
    code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
    blocks = blocks_of(code)
    keep = interpret(code, blocks, "keep")
    E.n = 0
    reset = interpret(code, blocks, "reset")
    assert [(s["pc"], s["op"]) for s in keep] == [(s["pc"], s["op"]) for s in reset]
    # source map
    build_dir = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1])))
    root = os.path.dirname(build_dir)
    id2path = {}
    bi_dir = os.path.join(build_dir, "build-info")
    for f in os.listdir(bi_dir):
        j = json.load(open(os.path.join(bi_dir, f)))
        for k, v in (j.get("source_id_to_path") or {}).items():
            id2path[int(k)] = v
        if "output" in j and "sources" in j["output"]:
            for p, d in j["output"]["sources"].items():
                id2path[d["id"]] = p
    pc2idx, pc, i = {}, 0, 0
    while pc < len(code):
        pc2idx[pc] = i
        op = code[pc]
        pc += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)
        i += 1
    cur = [0, 0, -1, "-", 0]
    entries = []
    for ent in art["deployedBytecode"]["sourceMap"].split(";"):
        for k, p in enumerate(ent.split(":")):
            if p != "":
                cur[k] = p if k == 3 else int(p)
        entries.append(tuple(cur))
    texts = {}

    def loc(pc):
        idx = pc2idx.get(pc)
        if idx is None or idx >= len(entries):
            return None, None, None
        s, l, f, _, _ = entries[idx]
        p = id2path.get(f)
        if p is None:
            return None, None, None
        if p not in texts:
            try:
                texts[p] = open(os.path.join(root, p), "rb").read()
            except OSError:
                texts[p] = b""
        t = texts[p]
        return p, t.count(b"\n", 0, s) + 1, t[s:s + min(l, 60)].decode("utf8", "replace").replace("\n", " ")

    out_sites = []
    for a, b in zip(keep, reset):
        p, line, snip = loc(a["pc"])
        r = dict(a)
        r["src"] = "%s:%s" % (p, line) if p else None
        r["snippet"] = snip
        if a["path"] != b["path"]:
            r["path_if_stack_reset_at_jumpi"] = b["path"]
        r["watch"] = None
        if p:
            for wp, lo, hi in WATCH:
                if p.endswith(wp) and lo <= line <= hi:
                    r["watch"] = "%s:%d-%d" % (wp, lo, hi)
        out_sites.append(r)
    counts = Counter()
    for r in out_sites:
        kind = "emits code" if r["emits"] else "no code (folded / identity)"
        counts[(r["op"], kind)] += 1
    lits = {}
    for r in out_sites:
        if r["op"] in ("ADD", "SUB", "AND", "OR", "XOR") and r.get("literal") and r["emits"]:
            lits.setdefault(r["op"], Counter())[r["literal"]] += 1
    lit_classes = sorted({cls(int(v, 16)) for c in lits.values() for v in c})
    mstore_vals = sorted({r["value"][4:] for r in out_sites if r["op"] == "MSTORE" and r["value"].startswith("lit:")}, key=lambda x: int(x, 16))
    mem_offs = sorted({r["offset"][4:] for r in out_sites if r["op"] in ("MSTORE", "MLOAD", "MSTORE8") and r["offset"].startswith("lit:")},
                      key=lambda x: int(x, 16))
    summary = {"%s | %s" % k: v for k, v in sorted(counts.items())}
    watch = {}
    for r in out_sites:
        if r["watch"]:
            watch.setdefault(r["watch"], []).append("pc %d %s: %s" % (r["pc"], r["op"], r["path"]))
    out = dict(n_blocks=len(blocks), summary=summary, differs_between_keep_and_reset=sum(1 for r in out_sites if "path_if_stack_reset_at_jumpi" in r),
               literal_operands={op: dict(c) for op, c in lits.items()}, literal_limb_classes=lit_classes,
               mstore_literal_values=mstore_vals, memory_literal_offsets=mem_offs, watched_source_ranges=watch, sites=out_sites)
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    for k, v in summary.items():
        print("%-48s %d" % (k, v))
    print("sites whose path depends on the JUMPI fall-through spill rule:", out["differs_between_keep_and_reset"])
    print("literal limb classes at emitting ADD/SUB/AND/OR/XOR sites:", lit_classes)
    print("literal MSTORE values:", len(mstore_vals), " literal memory offsets:", mem_offs)
    for k, v in watch.items():
        print(k, len(v))


if __name__ == "__main__":
    main()
