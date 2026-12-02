"""Cycle 050 extension of cycle 048's sites.py (block cutting per basic_blocks.hpp:428 and the emitter's literal
folding on the virtual stack, reread and kept unchanged).  Added: every ADD, SUB, AND, OR, XOR, NOT, SAR, SHL,
SHR, SIGNEXTEND, MLOAD, MSTORE, KECCAK256, TLOAD, TSTORE, SLOAD, SSTORE, CALL is recorded with the shape of its
operands as the emitter's virtual stack sees them (literal value / dynamic / same element), the source location,
and the limb-class pattern of a literal operand.

usage: python3 -I sites_ledger.py <artifact PoolManager.json> <out.json>
"""
import sys, json, os

W = (1 << 256) - 1


def s256(x):
    return x - (1 << 256) if x >> 255 else x


class E:
    n = 0

    def __init__(self, lit=None, tag=None):
        E.n += 1
        self.id = E.n
        self.lit = lit
        self.tag = tag          # ('cmp', site_index, negated) for deferred comparison elements


# opcode table: name, pops, pushes, static gas (cancun)
OPS = {
    0x00: ("STOP", 0, 0, 0), 0x01: ("ADD", 2, 1, 3), 0x02: ("MUL", 2, 1, 5), 0x03: ("SUB", 2, 1, 3), 0x04: ("DIV", 2, 1, 5),
    0x05: ("SDIV", 2, 1, 5), 0x06: ("MOD", 2, 1, 5), 0x07: ("SMOD", 2, 1, 5), 0x08: ("ADDMOD", 3, 1, 8),
    0x09: ("MULMOD", 3, 1, 8), 0x0a: ("EXP", 2, 1, 10), 0x0b: ("SIGNEXTEND", 2, 1, 5),
    0x10: ("LT", 2, 1, 3), 0x11: ("GT", 2, 1, 3), 0x12: ("SLT", 2, 1, 3), 0x13: ("SGT", 2, 1, 3), 0x14: ("EQ", 2, 1, 3),
    0x15: ("ISZERO", 1, 1, 3), 0x16: ("AND", 2, 1, 3), 0x17: ("OR", 2, 1, 3), 0x18: ("XOR", 2, 1, 3), 0x19: ("NOT", 1, 1, 3),
    0x1a: ("BYTE", 2, 1, 3), 0x1b: ("SHL", 2, 1, 3), 0x1c: ("SHR", 2, 1, 3), 0x1d: ("SAR", 2, 1, 3),
    0x20: ("KECCAK256", 2, 1, 30),
    0x30: ("ADDRESS", 0, 1, 2), 0x31: ("BALANCE", 1, 1, 100), 0x32: ("ORIGIN", 0, 1, 2), 0x33: ("CALLER", 0, 1, 2),
    0x34: ("CALLVALUE", 0, 1, 2), 0x35: ("CALLDATALOAD", 1, 1, 3), 0x36: ("CALLDATASIZE", 0, 1, 2),
    0x37: ("CALLDATACOPY", 3, 0, 3), 0x38: ("CODESIZE", 0, 1, 2), 0x39: ("CODECOPY", 3, 0, 3), 0x3a: ("GASPRICE", 0, 1, 2),
    0x3b: ("EXTCODESIZE", 1, 1, 100), 0x3c: ("EXTCODECOPY", 4, 0, 100), 0x3d: ("RETURNDATASIZE", 0, 1, 2),
    0x3e: ("RETURNDATACOPY", 3, 0, 3), 0x3f: ("EXTCODEHASH", 1, 1, 100), 0x40: ("BLOCKHASH", 1, 1, 20),
    0x41: ("COINBASE", 0, 1, 2), 0x42: ("TIMESTAMP", 0, 1, 2), 0x43: ("NUMBER", 0, 1, 2), 0x44: ("PREVRANDAO", 0, 1, 2),
    0x45: ("GASLIMIT", 0, 1, 2), 0x46: ("CHAINID", 0, 1, 2), 0x47: ("SELFBALANCE", 0, 1, 5), 0x48: ("BASEFEE", 0, 1, 2),
    0x49: ("BLOBHASH", 1, 1, 3), 0x4a: ("BLOBBASEFEE", 0, 1, 2),
    0x50: ("POP", 1, 0, 2), 0x51: ("MLOAD", 1, 1, 3), 0x52: ("MSTORE", 2, 0, 3), 0x53: ("MSTORE8", 2, 0, 3),
    0x54: ("SLOAD", 1, 1, 100), 0x55: ("SSTORE", 2, 0, 100), 0x56: ("JUMP", 1, 0, 8), 0x57: ("JUMPI", 2, 0, 10),
    0x58: ("PC", 0, 1, 2), 0x59: ("MSIZE", 0, 1, 2), 0x5a: ("GAS", 0, 1, 2), 0x5b: ("JUMPDEST", 0, 0, 1),
    0x5c: ("TLOAD", 1, 1, 100), 0x5d: ("TSTORE", 2, 0, 100), 0x5e: ("MCOPY", 3, 0, 3), 0x5f: ("PUSH0", 0, 1, 2),
    0xa0: ("LOG0", 2, 0, 375), 0xa1: ("LOG1", 3, 0, 750), 0xa2: ("LOG2", 4, 0, 1125), 0xa3: ("LOG3", 5, 0, 1500),
    0xa4: ("LOG4", 6, 0, 1875),
    0xf0: ("CREATE", 3, 1, 32000), 0xf1: ("CALL", 7, 1, 100), 0xf2: ("CALLCODE", 7, 1, 100), 0xf3: ("RETURN", 2, 0, 0),
    0xf4: ("DELEGATECALL", 6, 1, 100), 0xf5: ("CREATE2", 4, 1, 32000), 0xfa: ("STATICCALL", 6, 1, 100),
    0xfd: ("REVERT", 2, 0, 0), 0xfe: ("INVALID", 0, 0, 0), 0xff: ("SELFDESTRUCT", 1, 0, 5000),
}
for i in range(1, 33):
    OPS[0x5f + i] = ("PUSH%d" % i, 0, 1, 3)
for i in range(1, 17):
    OPS[0x7f + i] = ("DUP%d" % i, i, i + 1, 3)
    OPS[0x8f + i] = ("SWAP%d" % i, i + 1, i + 1, 3)
NO_DISCHARGE = {"ADDRESS", "CALLER", "CALLVALUE", "CALLDATASIZE", "RETURNDATASIZE", "MSIZE", "CODESIZE", "ORIGIN", "GASPRICE",
                "GASLIMIT", "COINBASE", "TIMESTAMP", "NUMBER", "PREVRANDAO", "CHAINID", "BASEFEE", "BLOBBASEFEE", "PC", "POP"}
TERM = {0x57: "JumpI", 0x56: "Jump", 0xf3: "Return", 0x00: "Stop", 0xfd: "Revert", 0xff: "SelfDestruct"}


def blocks_of(code):
    """basic_blocks.hpp:428.  returns list of dict(offset, instrs[(pc, op, imm)], term, jumpdest)"""
    blocks = [dict(offset=0, instrs=[], term=None, jumpdest=False)]
    inside = True
    pc = 0
    first = True
    n = len(code)

    def scan(pc):
        op = code[pc]
        if op not in OPS:
            return ("term", "InvalidInstruction", pc + 1)
        if op in TERM:
            return ("term", TERM[op], pc + 1)
        if op == 0xfe:
            return ("term", "InvalidInstruction", pc + 1)
        if op == 0x5b:
            return ("jd", pc, pc + 1)
        k = op - 0x5f if 0x60 <= op <= 0x7f else 0
        raw = code[pc + 1:pc + 1 + k]
        imm = int.from_bytes(raw + b"\0" * (k - len(raw)), "big") if k else 0
        return ("ins", (pc, op, imm), pc + 1 + k)

    while pc < n:
        kind, val, nxt = scan(pc)
        pc = nxt
        if first and kind == "jd":
            blocks[-1]["jumpdest"] = True
            first = False
            continue
        if not inside:
            if kind == "jd":
                blocks.append(dict(offset=val, instrs=[], term=None, jumpdest=True))
                inside = True
        else:
            if kind == "term":
                if val == "JumpI":
                    blocks[-1]["term"] = "JumpI"
                    blocks[-1]["term_pc"] = pc - 1
                    blocks.append(dict(offset=pc, instrs=[], term=None, jumpdest=False))
                    if pc < n and code[pc] == 0x5b:
                        pc += 1
                        blocks[-1]["jumpdest"] = True
                else:
                    blocks[-1]["term"] = val
                    blocks[-1]["term_pc"] = pc - 1
                    inside = False
            elif kind == "ins":
                blocks[-1]["instrs"].append(val)
            else:
                blocks[-1]["term"] = "FallThrough"
                blocks[-1]["term_pc"] = val
                blocks.append(dict(offset=val, instrs=[], term=None, jumpdest=True))
        first = False
    if blocks[-1]["term"] is None:
        blocks[-1]["term"] = "Stop(implicit end)"
        blocks[-1]["term_pc"] = n
    return blocks


LEDGER_OPS = {"ADD", "SUB", "AND", "OR", "XOR", "NOT", "SAR", "SHL", "SHR", "SIGNEXTEND", "MLOAD", "MSTORE",
              "KECCAK256", "TLOAD", "TSTORE", "SLOAD", "SSTORE", "CALL", "MCOPY"}


def shape(e, other=None):
    if e is other and other is not None:
        return "same"
    if e.lit is not None:
        return "lit:" + hex(e.lit)
    if e.tag:
        return "deferred-cmp"
    return "dyn"


def main():
    art = json.load(open(sys.argv[1]))
    code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
    blocks = blocks_of(code)
    cmp_sites = []          # index -> record
    shift_sites, byte_sites, pending_ops = [], [], {}
    ledger_sites = []
    block_info = []
    stack = []
    dc = dict(e=None, ne=None, site=None)          # DeferredComparison: stack_elem, negated_stack_elem
    keep = False
    acc_static = 0
    for bi, b in enumerate(blocks):
        if not keep:
            stack = []
            dc = dict(e=None, ne=None, site=None)
        keep = False
        base_gas = sum(OPS[op][3] for _, op, _ in b["instrs"]) + {"JumpI": 10, "Jump": 8, "SelfDestruct": 5000}.get(b["term"], 0)
        # emit_gas_decrement (x86.cpp:409) + accumulate_static_work (emitter.cpp:1307)
        if b["jumpdest"]:
            checked = True
            acc_static = 0
            charge = base_gas + 1
        else:
            charge = base_gas
            if base_gas:
                acc_static += base_gas
                if acc_static >= 1000:
                    acc_static = 0
                    checked = True
                else:
                    checked = False
            else:
                checked = None      # nothing charged
        side = [(pc, OPS[op][0]) for pc, op, _ in b["instrs"] if OPS[op][0] in
                ("TSTORE", "SSTORE", "CALL", "STATICCALL", "DELEGATECALL", "CREATE", "CREATE2", "LOG0", "LOG1", "LOG2", "LOG3", "LOG4", "MSTORE", "TLOAD", "SLOAD")]
        block_info.append(dict(offset=b["offset"], jumpdest=b["jumpdest"], term=b["term"], n_instrs=len(b["instrs"]),
                               base_gas=base_gas, charged=charge, gas_checked=checked,
                               writes=[(pc, nm) for pc, nm in side if nm in ("TSTORE", "SSTORE", "CALL", "DELEGATECALL", "CREATE", "CREATE2") or nm.startswith("LOG")]))

        def pop():
            if stack:
                return stack.pop()
            return E()          # block input: unknown location (stack offset), not a literal

        def live(e):
            return any(x is e for x in stack)

        def gc():
            # ~StackElem: a deferred comparison element nobody references is dropped
            if dc["e"] is not None and not live(dc["e"]):
                dc["e"] = None
            if dc["ne"] is not None and not live(dc["ne"]):
                dc["ne"] = None

        def has_dc():
            return dc["e"] is not None or dc["ne"] is not None

        def discharge(by_pc, by_name):
            # emitter.cpp:1694: setcc into an AVX register for each still-referenced deferred element
            if has_dc():
                rec = cmp_sites[dc["site"]]
                rec["materialised_by"].append({"pc": by_pc, "op": by_name,
                                               "polarity": [p for p, k in (("plain", "e"), ("negated", "ne")) if dc[k] is not None]})
                for k in ("e", "ne"):
                    if dc[k] is not None:
                        dc[k].tag = None
                dc["e"] = dc["ne"] = None

        def push_deferred(site_idx):
            e = E(tag=("cmp", site_idx))
            dc["e"], dc["ne"], dc["site"] = e, None, site_idx
            stack.append(e)

        def new_site(pc, name, a, b_, path, deferred):
            rec = dict(pc=pc, op=name, block=b["offset"], a=shape(a), b=(shape(b_, a) if b_ is not None else None),
                       path=path, deferred=deferred, fused_jumpi=[], materialised_by=[], negations=[], pending_through=[])
            cmp_sites.append(rec)
            return len(cmp_sites) - 1

        def iszero_elem(pc, e, origin):
            """emitter.cpp:2974.  returns pushed element"""
            if e.lit is not None:
                new_site(pc, origin, e, None, "fold literal", False)
                return E(lit=int(e.lit == 0))
            if dc["e"] is e or dc["ne"] is e:
                # Stack::negate_if_deferred_comparison (virtual_stack.cpp:420): no instruction, flags reused
                cmp_sites[dc["site"]]["negations"].append({"pc": pc, "op": origin})
                if dc["e"] is e:
                    if dc["ne"] is not None:
                        return dc["ne"]
                    d = E(tag=("cmp", dc["site"]))
                    dc["ne"] = d
                    return d
                else:
                    if dc["e"] is not None:
                        return dc["e"]
                    d = E(tag=("cmp", dc["site"]))
                    dc["e"] = d
                    return d
            stack.append(e)          # RegReserv keeps the operand alive across the discharge
            discharge(pc, origin)
            stack.pop()
            idx = new_site(pc, origin, e, None, "iszero: or-reduce / vptest -> Equal", True)
            d = E(tag=("cmp", idx))
            dc["e"], dc["ne"], dc["site"] = d, None, idx
            return d

        for pc, op, imm in b["instrs"]:
            name = OPS[op][0]
            if name in LEDGER_OPS:
                npop = OPS[op][1]
                ops_ = [stack[-1 - i] if i < len(stack) else None for i in range(npop)]
                ledger_sites.append(dict(pc=pc, op=name, block=b["offset"],
                                         operands=[("dyn(block input)" if e is None else shape(e, ops_[0] if j else None)) for j, e in enumerate(ops_)]))
            if has_dc():
                cmp_sites[dc["site"]]["pending_through"].append({"pc": pc, "op": name})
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
            elif name in NO_DISCHARGE:
                stack.append(E())
            elif name in ("LT", "GT", "SLT", "SGT"):
                a, c = pop(), pop()
                signed = name[0] == "S"
                x, y = (a, c) if name in ("LT", "SLT") else (c, a)          # emitter lt(pre_dst=x, pre_src=y): x < y
                if x is y:
                    new_site(pc, name, a, c, "same element -> literal 0", False)
                    stack.append(E(lit=0))
                elif x.lit is not None and y.lit is not None:
                    v = int(s256(x.lit) < s256(y.lit)) if signed else int(x.lit < y.lit)
                    new_site(pc, name, a, c, "fold literal", False)
                    stack.append(E(lit=v))
                elif not signed:
                    stack.extend([c, a])
                    discharge(pc, name)
                    stack.pop(); stack.pop()
                    negate = False
                    if x.lit is not None:
                        x, y = y, E(lit=(x.lit + 1) & W)
                        negate = True
                    if y.lit is not None and y.lit == 0:
                        new_site(pc, name, a, c, "literal bound 0 after rewrite -> literal 0", False)
                        stack.append(E(lit=0))
                    else:
                        path = "cmp/sbb chain -> %s%s" % ("AboveEqual (literal on the left, +1)" if negate else "Below",
                                                          " src=lit:" + hex(y.lit) if y.lit is not None else "")
                        idx = new_site(pc, name, a, c, path, True)
                        cmp_sites[idx]["src_literal"] = hex(y.lit) if y.lit is not None else None
                        push_deferred(idx)
                else:
                    negate = False
                    if x.lit is not None:
                        x, y = y, E(lit=(x.lit + 1) & W)
                        negate = True
                    if y.lit is not None and y.lit == 1 << 255:
                        new_site(pc, name, a, c, "literal bound INT_MIN after rewrite -> literal 0", False)
                        stack.append(E(lit=0))
                    elif y.lit is not None and y.lit == 0:
                        if dc["e"] is x or dc["ne"] is x:
                            new_site(pc, name, a, c, "issigned(deferred comparison) -> literal %d" % int(negate), False)
                            stack.append(E(lit=int(negate)))
                        else:
                            stack.append(x)
                            discharge(pc, name)
                            stack.pop()
                            idx = new_site(pc, name, a, c, "issigned: test top limb -> %s" % ("GreaterEqual/Equal" if negate else "Less/NotEqual"), True)
                            push_deferred(idx)
                    else:
                        stack.extend([c, a])
                        discharge(pc, name)
                        stack.pop(); stack.pop()
                        path = "cmp/sbb chain -> %s%s" % ("GreaterEqual (literal on the left, +1)" if negate else "Less",
                                                          " src=lit:" + hex(y.lit) if y.lit is not None else "")
                        idx = new_site(pc, name, a, c, path, True)
                        cmp_sites[idx]["src_literal"] = hex(y.lit) if y.lit is not None else None
                        push_deferred(idx)
            elif name == "EQ":
                a, c = pop(), pop()
                if a is c:
                    new_site(pc, name, a, c, "same element -> literal 1", False)
                    stack.append(E(lit=1))
                elif a.lit is not None and c.lit is not None:
                    new_site(pc, name, a, c, "fold literal", False)
                    stack.append(E(lit=int(a.lit == c.lit)))
                elif a.lit == 0:
                    stack.append(iszero_elem(pc, c, "EQ(0,x)"))
                elif c.lit == 0:
                    stack.append(iszero_elem(pc, a, "EQ(x,0)"))
                else:
                    stack.extend([c, a])
                    discharge(pc, name)
                    stack.pop(); stack.pop()
                    lit = a.lit if a.lit is not None else c.lit
                    idx = new_site(pc, name, a, c, "xor + or-reduce / vpxor + vptest -> Equal" + (" lit:" + hex(lit) if lit is not None else ""), True)
                    cmp_sites[idx]["src_literal"] = hex(lit) if lit is not None else None
                    push_deferred(idx)
            elif name == "ISZERO":
                a = pop()
                stack.append(iszero_elem(pc, a, "ISZERO"))
            elif name in ("SHL", "SHR", "SAR"):
                sh, v = pop(), pop()
                if sh.lit is not None and v.lit is not None:
                    if name == "SHL":
                        r = (v.lit << sh.lit) & W if sh.lit < 256 else 0
                    elif name == "SHR":
                        r = v.lit >> sh.lit if sh.lit < 256 else 0
                    else:
                        r = (s256(v.lit) >> min(sh.lit, 255)) & W
                    stack.append(E(lit=r))
                elif sh.lit is not None:
                    if sh.lit >= 256 and name != "SAR":
                        stack.append(E(lit=0))
                    elif sh.lit == 0:
                        stack.append(v)
                    else:
                        stack.extend([v]); discharge(pc, name); stack.pop()
                        stack.append(E())
                else:
                    if v.lit is not None and (v.lit == 0 or (name == "SAR" and v.lit == W)):
                        shift_sites.append(dict(pc=pc, op=name, block=b["offset"], count=shape(sh), value=shape(v), path="identity (literal 0 / -1)"))
                        stack.append(v)
                    else:
                        stack.extend([v, sh]); discharge(pc, name); stack.pop(); stack.pop()
                        path = ("shift_literal_by_non_literal (rodata window)" if v.lit is not None
                                else "shift_general_reg_by_non_literal | shift_avx_reg_by_non_literal")
                        shift_sites.append(dict(pc=pc, op=name, block=b["offset"], count=shape(sh), value=shape(v), path=path))
                        stack.append(E())
            elif name == "BYTE":
                ix, v = pop(), pop()
                if ix.lit is not None and ix.lit >= 32:
                    stack.append(E(lit=0))
                elif ix.lit is not None and v.lit is not None:
                    stack.append(E(lit=(v.lit >> (8 * (31 - ix.lit))) & 0xff))
                else:
                    stack.extend([v, ix]); discharge(pc, name); stack.pop(); stack.pop()
                    if ix.lit is None:
                        byte_sites.append(dict(pc=pc, block=b["offset"], index=shape(ix), value=shape(v),
                                               path=("byte_non_literal_ix_literal_or_stack_offset_src (literal in rodata)" if v.lit is not None
                                                     else "byte_non_literal_ix_{general_reg,avx_reg,stack_offset}_src")))
                    stack.append(E())
            elif name in ("ADD", "SUB", "AND", "OR", "XOR"):
                a, c = pop(), pop()
                r = None
                if a.lit is not None and c.lit is not None:
                    r = E(lit={"ADD": (a.lit + c.lit) & W, "SUB": (a.lit - c.lit) & W, "AND": a.lit & c.lit,
                               "OR": a.lit | c.lit, "XOR": a.lit ^ c.lit}[name])
                elif name == "ADD" and a.lit == 0:
                    r = c
                elif name == "ADD" and c.lit == 0:
                    r = a
                elif name == "SUB" and c.lit == 0:
                    r = a
                elif name == "AND" and (a.lit == W or c.lit == W):
                    r = c if a.lit == W else a
                elif name == "AND" and (a.lit == 0 or c.lit == 0):
                    r = E(lit=0)
                elif name == "OR" and (a.lit == 0 or c.lit == 0):
                    r = c if a.lit == 0 else a
                elif name == "OR" and (a.lit == W or c.lit == W):
                    r = E(lit=W)
                elif name == "XOR" and a is c:
                    r = E(lit=0)
                elif name == "XOR" and (a.lit == 0 or c.lit == 0):
                    r = c if a.lit == 0 else a
                if r is None:
                    stack.extend([c, a]); discharge(pc, name); stack.pop(); stack.pop()
                    r = E()
                stack.append(r)
            elif name == "NOT":
                a = pop()
                if a.lit is not None:
                    stack.append(E(lit=a.lit ^ W))
                else:
                    stack.append(a); discharge(pc, name); stack.pop()
                    stack.append(E())
            elif name == "MUL":
                a, c = pop(), pop()
                if a.lit is not None and c.lit is not None:
                    stack.append(E(lit=(a.lit * c.lit) & W))
                elif a.lit == 0 or c.lit == 0:
                    stack.append(E(lit=0))
                elif a.lit == 1 or c.lit == 1:
                    stack.append(c if a.lit == 1 else a)       # shift_by_literal(0) returns the value
                else:
                    stack.extend([c, a]); discharge(pc, name); stack.pop(); stack.pop()
                    stack.append(E())
            elif name in ("DIV", "SDIV", "MOD", "SMOD"):
                a, c = pop(), pop()
                if a.lit is not None and c.lit is not None:
                    if name == "DIV":
                        r = 0 if c.lit == 0 else a.lit // c.lit
                    elif name == "MOD":
                        r = 0 if c.lit == 0 else a.lit % c.lit
                    else:
                        x_, y_ = s256(a.lit), s256(c.lit)
                        if y_ == 0:
                            r = 0
                        else:
                            q = abs(x_) // abs(y_)
                            q = -q if (x_ < 0) != (y_ < 0) else q
                            r = (q if name == "SDIV" else x_ - q * y_) & W
                    stack.append(E(lit=r))
                elif a.lit == 0 or c.lit == 0:
                    stack.append(E(lit=0))
                elif name == "DIV" and c.lit == 1:
                    stack.append(a)
                else:
                    stack.extend([c, a]); discharge(pc, name); stack.pop(); stack.pop()
                    stack.append(E())
            else:
                _, pops, pushes, _ = OPS[op]
                args = [pop() for _ in range(pops)]
                if name in ("ADDMOD", "MULMOD") and args[2].lit is not None and args[2].lit in (0, 1):
                    stack.append(E(lit=0))
                elif name == "SIGNEXTEND" and args[0].lit is not None and args[1].lit is not None:
                    i, x = args[0].lit, args[1].lit
                    if i < 31:
                        bit = 8 * i + 7
                        x = (x & ((1 << (bit + 1)) - 1))
                        x = x | (W ^ ((1 << (bit + 1)) - 1)) if x >> bit else x
                    stack.append(E(lit=x))
                else:
                    stack.extend(reversed(args)); discharge(pc, name)
                    for _ in args:
                        stack.pop()
                    for _ in range(pushes):
                        stack.append(E())
            gc()
        # terminator
        t = b["term"]
        tpc = b["term_pc"]
        if t == "JumpI":
            if has_dc():
                cmp_sites[dc["site"]]["pending_through"].append({"pc": tpc, "op": "JUMPI"})
            dest, cond = pop(), pop()
            nxt = blocks[bi + 1]
            # emitter.cpp:3499: spill when the fall-through block is a jump destination (the other disjunct needs the
            # allocator state; both variants are covered by the proofs)
            spill = nxt["jumpdest"]
            if cond.lit is not None:
                stack.append(dest); discharge(tpc, "JUMPI(literal cond)"); stack.pop()
            else:
                site = dc["site"] if has_dc() else None
                e, ne = dc["e"], dc["ne"]
                dc["e"] = dc["ne"] = None
                if site is not None:
                    rec = cmp_sites[site]
                    for k, el in (("plain", e), ("negated", ne)):
                        if el is not None and (el is dest or live(el)):
                            rec["materialised_by"].append({"pc": tpc, "op": "JUMPI(setcc: still on stack)", "polarity": [k]})
                    if cond is e or cond is ne:
                        rec["fused_jumpi"].append({"pc": tpc, "polarity": "plain" if cond is e else "negated",
                                                   "dest": shape(dest), "spill_fallthrough": spill})
                for el in (e, ne):
                    if el is not None:
                        el.tag = None
            keep = not spill
        else:
            if t == "Stop":
                pass
            else:
                discharge(tpc, t)
            keep = False
        gc()

    # source map
    srcmap = art["deployedBytecode"]["sourceMap"].split(";")
    ids = {}
    md = json.loads(art["rawMetadata"]) if "rawMetadata" in art else art["metadata"]
    build_dir = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1])))
    bi_dir = os.path.join(build_dir, "build-info")
    id2path = {}
    for f in os.listdir(bi_dir):
        j = json.load(open(os.path.join(bi_dir, f)))
        src = j.get("source_id_to_path") or {}
        for k, v in src.items():
            id2path[int(k)] = v
        if "output" in j and "sources" in j["output"]:
            for p, d in j["output"]["sources"].items():
                id2path[d["id"]] = p
    pc2idx = {}
    pc = i = 0
    while pc < len(code):
        pc2idx[pc] = i
        op = code[pc]
        pc += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)
        i += 1
    cur = [0, 0, -1, "-", 0]
    entries = []
    for ent in srcmap:
        parts = ent.split(":")
        for k, p in enumerate(parts):
            if p != "":
                cur[k] = p if k == 3 else int(p)
        entries.append(tuple(cur))
    root = os.path.dirname(build_dir)
    texts = {}

    def loc(pc):
        idx = pc2idx.get(pc)
        if idx is None or idx >= len(entries):
            return None
        s, l, f, _, _ = entries[idx]
        p = id2path.get(f)
        if p is None:
            return None
        if p not in texts:
            try:
                texts[p] = open(os.path.join(root, p), "rb").read()
            except OSError:
                texts[p] = b""
        t = texts[p]
        line = t.count(b"\n", 0, s) + 1
        snippet = t[s:s + min(l, 70)].decode("utf8", "replace").replace("\n", " ")
        return "%s:%d  %s" % (p, line, snippet)

    for rec in cmp_sites + shift_sites + byte_sites + ledger_sites:
        rec["src"] = loc(rec["pc"])
    for rec in cmp_sites:
        for f in rec["fused_jumpi"]:
            f["src"] = loc(f["pc"])
    out = dict(ledger_sites=ledger_sites, code_len=len(code), n_blocks=len(blocks), comparisons=cmp_sites, nonliteral_shifts=shift_sites,
               nonliteral_bytes=byte_sites, blocks=block_info)
    json.dump(out, open(sys.argv[2], "w"), indent=1)

    # summary
    from collections import Counter
    c = Counter()
    for r in cmp_sites:
        if not r["deferred"]:
            cons = "no flags (folded)"
        else:
            f, m = bool(r["fused_jumpi"]), bool(r["materialised_by"])
            cons = "fused+materialised" if f and m else "fused jcc" if f else "materialised setcc" if m else "dead"
        c[(r["op"], cons)] += 1
    print("blocks:", len(blocks), " jumpdest blocks:", sum(1 for x in blocks if x["jumpdest"]))
    for k in sorted(c):
        print("%-10s %-22s %d" % (k[0], k[1], c[k]))
    pt = Counter(p["op"] for r in cmp_sites for p in r["pending_through"])
    print("instructions executed while a comparison is deferred:", dict(pt))
    paths = Counter((r["op"], r["path"].split(" src=")[0].split(" lit:")[0]) for r in cmp_sites)
    for k in sorted(paths):
        print("  %-8s %-70s %d" % (k[0], k[1], paths[k]))
    print("non-literal shifts:", Counter((r["op"], r["path"], r["value"] if r["value"].startswith("lit") else "dyn") for r in shift_sites))
    print("non-literal BYTE:", [(r["pc"], r["path"], r["value"][:24]) for r in byte_sites])
    unchecked = [x for x in block_info if x["gas_checked"] is False]
    print("blocks whose gas decrement is not followed by a check:", len(unchecked),
          " of which contain TSTORE/SSTORE/CALL/LOG/CREATE:", sum(1 for x in unchecked if x["writes"]))


if __name__ == "__main__":
    main()
