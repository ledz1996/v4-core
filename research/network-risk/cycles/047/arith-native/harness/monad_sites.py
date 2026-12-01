"""Which bytes of this checkout's compiled PoolManager take which emitter path of the Monad x86 compiler.

Monad compiles a whole contract (category/vm/vm.cpp:186: once the gas interpreted on that code hash reaches
max_code_size(offset 10 KiB, code size); compiler.cpp cached_compile) block by block; inside a basic block the
emitter's virtual stack knows which operands are literals (PUSH, folded results) and picks a fast path from that
(emitter.cpp mul_optimized:7163, div_optimized:7373, mod_optimized:7511, modop_optimized:7774, shift_by_stack_elem:4929,
signextend:2592, byte:2536).  This script replays that literal tracking over the runtime bytecode and classifies
every sensitive opcode site.

usage: python3 -I monad_sites.py <runtime.hex> <out.json>
"""
import sys, json

W = (1 << 256) - 1


def s256(x):
    return x - (1 << 256) if x >> 255 else x


def popcount(x):
    return bin(x).count("1")


def qwords(x):
    return [(x >> (64 * i)) & ((1 << 64) - 1) for i in range(4)]


FOLD2 = {
    0x01: lambda a, b: (a + b) & W, 0x02: lambda a, b: (a * b) & W, 0x03: lambda a, b: (a - b) & W,
    0x04: lambda a, b: 0 if b == 0 else a // b,
    0x06: lambda a, b: 0 if b == 0 else a % b,
    0x10: lambda a, b: int(a < b), 0x11: lambda a, b: int(a > b),
    0x12: lambda a, b: int(s256(a) < s256(b)), 0x13: lambda a, b: int(s256(a) > s256(b)),
    0x14: lambda a, b: int(a == b), 0x16: lambda a, b: a & b, 0x17: lambda a, b: a | b, 0x18: lambda a, b: a ^ b,
    0x1b: lambda a, b: (b << a) & W if a < 256 else 0, 0x1c: lambda a, b: b >> a if a < 256 else 0,
    0x1d: lambda a, b: (s256(b) >> a) & W if a < 256 else (W if b >> 255 else 0),
}
# stack effect (pops, pushes) for everything else
STACK = {0x00: (0, 0), 0x05: (2, 1), 0x07: (2, 1), 0x08: (3, 1), 0x09: (3, 1), 0x0a: (2, 1), 0x0b: (2, 1),
         0x15: (1, 1), 0x19: (1, 1), 0x1a: (2, 1), 0x20: (2, 1),
         0x30: (0, 1), 0x31: (1, 1), 0x32: (0, 1), 0x33: (0, 1), 0x34: (0, 1), 0x35: (1, 1), 0x36: (0, 1), 0x37: (3, 0),
         0x38: (0, 1), 0x39: (3, 0), 0x3a: (0, 1), 0x3b: (1, 1), 0x3c: (4, 0), 0x3d: (0, 1), 0x3e: (3, 0), 0x3f: (1, 1),
         0x40: (1, 1), 0x41: (0, 1), 0x42: (0, 1), 0x43: (0, 1), 0x44: (0, 1), 0x45: (0, 1), 0x46: (0, 1), 0x47: (0, 1),
         0x48: (0, 1), 0x49: (1, 1), 0x4a: (0, 1), 0x50: (1, 0), 0x51: (1, 1), 0x52: (2, 0), 0x53: (2, 0), 0x54: (1, 1),
         0x55: (2, 0), 0x56: (1, 0), 0x57: (2, 0), 0x58: (0, 1), 0x59: (0, 1), 0x5a: (0, 1), 0x5b: (0, 0), 0x5c: (1, 1),
         0x5d: (2, 0), 0x5e: (3, 0), 0xa0: (2, 0), 0xa1: (3, 0), 0xa2: (4, 0), 0xa3: (5, 0), 0xa4: (6, 0),
         0xf0: (3, 1), 0xf1: (7, 1), 0xf2: (7, 1), 0xf3: (2, 0), 0xf4: (6, 1), 0xf5: (4, 1), 0xfa: (6, 1), 0xfd: (2, 0),
         0xfe: (0, 0), 0xff: (1, 0)}
TERMINATORS = {0x00, 0x56, 0x57, 0xf3, 0xfd, 0xfe, 0xff}
NAMES = {0x02: "MUL", 0x04: "DIV", 0x05: "SDIV", 0x06: "MOD", 0x07: "SMOD", 0x08: "ADDMOD", 0x09: "MULMOD", 0x0b: "SIGNEXTEND",
         0x1a: "BYTE", 0x1b: "SHL", 0x1c: "SHR", 0x1d: "SAR"}
DYN = None


def classify(op, st):
    """st: operands top-first; returns (path, detail)"""
    lit = lambda e: e is not DYN
    if op == 0x02:
        a, b = st
        if lit(a) and lit(b):
            return "fold", None
        if not lit(a) and not lit(b):
            return "runtime::mul (math.S)", None
        c = a if lit(a) else b
        if c == 0:
            return "literal 0", None
        cs = (-c) & W if c >> 255 else c
        if popcount(cs) == 1:
            return "shift_by_literal<SHL>%s" % ("+negate" if cs != c else ""), {"shift": cs.bit_length() - 1}
        if 0 in qwords(c):
            return "mul_with_bit_size(256, literal with zero qword)", {"literal": hex(c)}
        return "runtime::mul (math.S)", {"literal": hex(c)}
    if op in (0x04, 0x05):
        a, b = st
        sd = op == 0x05
        if lit(a):
            if a == 0:
                return "literal 0", None
            return ("fold", None) if lit(b) else ("runtime::%s (uint256.hpp udivrem)" % ("sdiv" if sd else "udiv"), {"numerator": hex(a)})
        if not lit(b):
            return "runtime::%s (uint256.hpp udivrem)" % ("sdiv" if sd else "udiv"), None
        if b == 0:
            return "literal 0", None
        bb = (-b) & W if sd and b >> 255 else b
        if popcount(bb) == 1:
            return ("sdiv_by_sar" if sd else "shift_by_literal<SHR>"), {"shift": bb.bit_length() - 1}
        return "runtime::%s (uint256.hpp udivrem)" % ("sdiv" if sd else "udiv"), {"divisor": hex(b)}
    if op in (0x06, 0x07):
        a, b = st
        sm = op == 0x07
        if lit(a):
            if a == 0:
                return "literal 0", None
            return ("fold", None) if lit(b) else ("runtime::%s" % ("smod" if sm else "umod"), {"numerator": hex(a)})
        if not lit(b):
            return "runtime::%s" % ("smod" if sm else "umod"), None
        bb = (-b) & W if sm and b >> 255 else b
        if bb <= 1:
            return "literal 0", None
        if popcount(bb) == 1:
            return ("smod_by_mask" if sm else "and mask"), {"mask_bits": bb.bit_length() - 1}
        return "runtime::%s" % ("smod" if sm else "umod"), {"divisor": hex(b)}
    if op in (0x08, 0x09):
        a, b, m = st
        nm = "mulmod" if op == 0x09 else "addmod"
        if not lit(m):
            return "runtime::%s (uint256.hpp)" % nm, None
        if m in (0, 1):
            return "literal 0", None
        if op == 0x09 and ((lit(a) and a == 0) or (lit(b) and b == 0)):
            return "literal 0", None
        if lit(a) and lit(b):
            return "fold", None
        if popcount(m) != 1:
            return "runtime::%s (uint256.hpp)" % nm, {"modulus": hex(m)}
        exp = m.bit_length() - 1
        unit = 1 if op == 0x09 else 0
        if (lit(a) and a == unit) or (lit(b) and b == unit):
            return "and mask", {"exp": exp}
        if op == 0x09:
            last_ix = (exp - 1) >> 6
            other = a if lit(a) else (b if lit(b) else DYN)
            if other is not DYN:
                bq = qwords(other & (m - 1))
                if last_ix <= 1 or 0 in bq[:last_ix + 1]:
                    return "mul_mod2 -> mul_with_bit_size(%d, literal)" % exp, {"exp": exp, "literal": hex(other)}
            elif last_ix <= 1:
                return "mul_mod2 -> mul_with_bit_size(%d, reg/mem)" % exp, {"exp": exp}
            return "mul_mod2 -> runtime mul%s + mask" % ("_192" if exp <= 192 else ""), {"exp": exp}
        return "add_mod2", {"exp": exp}
    if op in (0x1b, 0x1c, 0x1d):
        sh, v = st
        nm = NAMES[op]
        if lit(sh) and lit(v):
            return "fold", None
        if lit(sh):
            if sh >= 256:
                return ("literal 0" if op != 0x1d else "shift_by_literal<SAR>(256)"), None
            if sh == 0:
                return "identity", None
            return "shift_by_literal<%s>" % nm, {"shift": sh}
        if lit(v):
            if v == 0 or (op == 0x1d and v == W):
                return "identity", None
            return "shift_literal_by_non_literal<%s>" % nm, {"value": hex(v)}
        return "shift_by_non_literal<%s>" % nm, None
    if op == 0x0b:
        ix, v = st
        if lit(ix) and lit(v):
            return "fold", None
        if lit(ix):
            return "signextend_by_literal_ix", {"ix": ix}
        return "signextend_by_non_literal", None
    if op == 0x1a:
        ix, v = st
        if lit(ix):
            if ix >= 32:
                return "literal 0", None
            return ("fold", None) if lit(v) else ("byte_literal_ix", {"ix": ix})
        return ("byte_non_literal_ix_literal_src", {"src": hex(v)}) if lit(v) else ("byte_non_literal_ix", None)


def main():
    code = bytes.fromhex(open(sys.argv[1]).read().strip().replace("0x", ""))
    sites = []
    stack = []
    pc = 0
    # the last two bytes give the length of the CBOR metadata trailer, which is data, not instructions
    n = len(code) - (int.from_bytes(code[-2:], "big") + 2)

    def pop():
        return stack.pop() if stack else DYN

    while pc < n:
        op = code[pc]
        if op == 0x5b:          # JUMPDEST starts a new block: nothing is known about the incoming stack
            stack = []
            pc += 1
            continue
        if 0x5f <= op <= 0x7f:
            k = op - 0x5f
            stack.append(int.from_bytes(code[pc + 1:pc + 1 + k], "big") if k else 0)
            pc += 1 + k
            continue
        if 0x80 <= op <= 0x8f:
            i = op - 0x7f
            stack.append(stack[-i] if len(stack) >= i else DYN)
            pc += 1
            continue
        if 0x90 <= op <= 0x9f:
            i = op - 0x8f
            while len(stack) < i + 1:
                stack.insert(0, DYN)
            stack[-1], stack[-1 - i] = stack[-1 - i], stack[-1]
            pc += 1
            continue
        if op in NAMES:
            ar = 3 if op in (0x08, 0x09) else 2
            ops = [pop() for _ in range(ar)]
            path, detail = classify(op, ops)
            sites.append({"pc": pc, "op": NAMES[op], "operands": ["dyn" if o is DYN else hex(o) for o in ops],
                          "emitter_path": path, "detail": detail})
            if all(o is not DYN for o in ops) and op in FOLD2:
                stack.append(FOLD2[op](*ops))
            elif path in ("literal 0",):
                stack.append(0)
            else:
                stack.append(DYN)
            pc += 1
            continue
        if op in FOLD2:
            a, b = pop(), pop()
            stack.append(FOLD2[op](a, b) if a is not DYN and b is not DYN else DYN)
            pc += 1
            continue
        if op == 0x19:
            a = pop()
            stack.append((~a) & W if a is not DYN else DYN)
            pc += 1
            continue
        if op == 0x15:
            a = pop()
            stack.append(int(a == 0) if a is not DYN else DYN)
            pc += 1
            continue
        pops, pushes = STACK.get(op, (0, 0))
        for _ in range(pops):
            pop()
        for _ in range(pushes):
            stack.append(DYN)
        if op in TERMINATORS or op not in STACK:
            stack = []
        pc += 1
    summary = {}
    for s in sites:
        key = "%s | %s" % (s["op"], s["emitter_path"])
        summary.setdefault(key, []).append(s)
    out = {"code_len": n, "sites": sites,
           "summary": {k: {"count": len(v), "pcs": [x["pc"] for x in v][:40],
                           "details": sorted({json.dumps(x["detail"], sort_keys=True) for x in v})[:40]}
                       for k, v in sorted(summary.items())}}
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    for k, v in sorted(summary.items()):
        det = sorted({json.dumps(x["detail"], sort_keys=True) for x in v})
        print("%4d  %s   %s" % (len(v), k, " ".join(det)[:230]))


main()
