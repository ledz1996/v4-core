"""Static literal-operand analysis of MULMOD sites (method 1, Python).
For a runtime bytecode, walk every basic block with an abstract stack of (constant value | unknown) and report,
for each MULMOD, which of its three operands (a = top, b = second, N = third) is a compile-time constant produced
inside the block. Two block notions:
  strict   : a block starts at a JUMPDEST, at pc 0 and after JUMP, JUMPI, STOP, RETURN, REVERT, INVALID, SELFDESTRUCT.
  extended : as strict, but the fall-through of JUMPI continues the block (single entry chain).
Constants are folded through DUP, SWAP and pure arithmetic on constants (what a constant-folding compiler pass could know).
An operand whose value comes directly from one PUSH (through DUP and SWAP only) is also tagged 'push@pc'.
Fault switch: FAULT=1 (PUSH13) or FAULT_OP=<hex opcode> makes that PUSH be read as an unknown stack operand (planted fault).
Usage: litsites.py <hexfile|json build> [--json]
"""
import sys, json, os
M = (1 << 256) - 1
FAULT_OP = int(os.environ.get('FAULT_OP', '0'), 16) or (0x6c if os.environ.get('FAULT') == '1' else 0)
TERM = {0x00, 0xf3, 0xfd, 0xfe, 0xff, 0x56}
# pops, pushes for every opcode that is not PUSH/DUP/SWAP
PP = {0x00: (0, 0), 0x01: (2, 1), 0x02: (2, 1), 0x03: (2, 1), 0x04: (2, 1), 0x05: (2, 1), 0x06: (2, 1), 0x07: (2, 1), 0x08: (3, 1), 0x09: (3, 1), 0x0a: (2, 1), 0x0b: (2, 1),
      0x10: (2, 1), 0x11: (2, 1), 0x12: (2, 1), 0x13: (2, 1), 0x14: (2, 1), 0x15: (1, 1), 0x16: (2, 1), 0x17: (2, 1), 0x18: (2, 1), 0x19: (1, 1), 0x1a: (2, 1), 0x1b: (2, 1), 0x1c: (2, 1), 0x1d: (2, 1), 0x1e: (1, 1),
      0x20: (2, 1), 0x30: (0, 1), 0x31: (1, 1), 0x32: (0, 1), 0x33: (0, 1), 0x34: (0, 1), 0x35: (1, 1), 0x36: (0, 1), 0x37: (3, 0), 0x38: (0, 1), 0x39: (3, 0), 0x3a: (0, 1), 0x3b: (1, 1), 0x3c: (4, 0), 0x3d: (0, 1), 0x3e: (3, 0), 0x3f: (1, 1),
      0x40: (1, 1), 0x41: (0, 1), 0x42: (0, 1), 0x43: (0, 1), 0x44: (0, 1), 0x45: (0, 1), 0x46: (0, 1), 0x47: (0, 1), 0x48: (0, 1), 0x49: (1, 1), 0x4a: (0, 1),
      0x50: (1, 0), 0x51: (1, 1), 0x52: (2, 0), 0x53: (2, 0), 0x54: (1, 1), 0x55: (2, 0), 0x56: (1, 0), 0x57: (2, 0), 0x58: (0, 1), 0x59: (0, 1), 0x5a: (0, 1), 0x5b: (0, 0), 0x5c: (1, 1), 0x5d: (2, 0), 0x5e: (3, 0),
      0xa0: (2, 0), 0xa1: (3, 0), 0xa2: (4, 0), 0xa3: (5, 0), 0xa4: (6, 0),
      0xf0: (3, 1), 0xf1: (7, 1), 0xf2: (7, 1), 0xf3: (2, 0), 0xf4: (6, 1), 0xf5: (4, 1), 0xfa: (6, 1), 0xfd: (2, 0), 0xfe: (0, 0), 0xff: (1, 0)}

def sgn(x): return x - (1 << 256) if x >> 255 else x
def fold(op, a):
    """a: list of constant ints, top first. Returns the folded constant or None when this op is not folded."""
    if op == 0x01: return (a[0] + a[1]) & M
    if op == 0x02: return (a[0] * a[1]) & M
    if op == 0x03: return (a[0] - a[1]) & M
    if op == 0x04: return a[0] // a[1] if a[1] else 0
    if op == 0x06: return a[0] % a[1] if a[1] else 0
    if op == 0x0a: return pow(a[0], a[1], 1 << 256)
    if op == 0x10: return int(a[0] < a[1])
    if op == 0x11: return int(a[0] > a[1])
    if op == 0x14: return int(a[0] == a[1])
    if op == 0x15: return int(a[0] == 0)
    if op == 0x16: return a[0] & a[1]
    if op == 0x17: return a[0] | a[1]
    if op == 0x18: return a[0] ^ a[1]
    if op == 0x19: return M ^ a[0]
    if op == 0x1b: return (a[1] << a[0]) & M if a[0] < 256 else 0
    if op == 0x1c: return a[1] >> a[0] if a[0] < 256 else 0
    return None

def disasm(code):
    out = []; pc = 0; n = len(code)
    while pc < n:
        op = code[pc]
        if 0x60 <= op <= 0x7f:
            k = op - 0x5f
            arg = code[pc + 1:pc + 1 + k]
            out.append((pc, op, int.from_bytes(arg + b'\x00' * (k - len(arg)), 'big')))
            pc += 1 + k
        else:
            out.append((pc, op, None)); pc += 1
    return out

def analyse(code, extended):
    """Returns {pc: {'a':..,'b':..,'N':..}} for every MULMOD reachable by linear sweep. Each entry is None (not a block constant)
    or {'v': value, 'push': pc or None}."""
    ins = disasm(code)
    res = {}
    st = []   # abstract stack, top at end; items: None or (value, pushpc or None)
    def pop():
        return st.pop() if st else None
    for pc, op, arg in ins:
        if op == 0x5b: st = []
        if op == 0x5f: st.append((0, pc))
        elif 0x60 <= op <= 0x7f:
            if FAULT_OP and op == FAULT_OP: st.append(None)
            else: st.append((arg, pc))
        elif 0x80 <= op <= 0x8f:
            k = op - 0x7f
            st.append(st[-k] if len(st) >= k else None)
        elif 0x90 <= op <= 0x9f:
            k = op - 0x8f
            while len(st) < k + 1: st.insert(0, None)
            st[-1], st[-1 - k] = st[-1 - k], st[-1]
        else:
            if op not in PP:
                st = []   # undefined opcode: treat as terminator
                continue
            p, q = PP[op]
            args = [pop() for _ in range(p)]
            if op == 0x09:
                res[pc] = {'a': args[0] and {'v': args[0][0], 'push': args[0][1]}, 'b': args[1] and {'v': args[1][0], 'push': args[1][1]}, 'N': args[2] and {'v': args[2][0], 'push': args[2][1]}}
            if q:
                v = None
                if p and all(x is not None for x in args):
                    f = fold(op, [x[0] for x in args])
                    if f is not None: v = (f, None)
                st.append(v)
            if op in TERM or (op == 0x57 and not extended):
                st = []
    return res

def load(path):
    t = open(path).read().strip()
    if t.startswith('{'):
        t = json.loads(t)['runtime']
    if t.startswith('0x'): t = t[2:]
    return bytes.fromhex(t)

if __name__ == '__main__':
    code = load(sys.argv[1])
    out = {}
    for name, ext in (('strict', False), ('extended', True)):
        r = analyse(code, ext)
        out[name] = {str(pc): v for pc, v in sorted(r.items())}
    if '--json' in sys.argv:
        print(json.dumps(out, sort_keys=True))
    else:
        for name in out:
            lit = {pc: v for pc, v in out[name].items() if any(v.values())}
            print(name, 'MULMOD sites', len(out[name]), 'with a block constant operand', len(lit))
            for pc, v in lit.items():
                print(' ', pc, {k: (hex(x['v']), x['push']) if x else None for k, x in v.items()})
