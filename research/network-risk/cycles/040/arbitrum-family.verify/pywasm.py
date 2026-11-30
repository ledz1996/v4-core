"""A second engine for R1: a small WebAssembly interpreter written from the core specification,
sharing no code with V8. It runs the shipped function bodies of replay.wasm in place (integer
opcodes, control flow, memory; no floats, no imports, no indirect calls) and is used to repeat a
sample of the vectors that r1_run.js ran under V8.
usage: pywasm.py <replay.wasm> <map.json> <vectors> <expected> <every Nth line> <offset> <out.json>"""
import sys, json, struct
from wasmp import Mod, uleb

M32 = 0xffffffff; M64 = 0xffffffffffffffff


def sleb(b, i):
    r = 0; s = 0
    while True:
        x = b[i]; i += 1
        r |= (x & 0x7f) << s; s += 7
        if x < 0x80: break
    if x & 0x40: r -= 1 << s
    return r, i


class Trap(Exception):
    pass


class Engine:
    def __init__(self, path, extra_pages=48):
        self.m = m = Mod(open(path, "rb").read())
        self.nimp = m.nimpf
        self.mem = bytearray((m.mem[1] + extra_pages) * 65536)
        self.base = m.mem[1] * 65536
        for off, s, e in m.data:
            self.mem[off:off + (e - s)] = m.raw[s:e]
        self.globals = [0] * m.globals_n
        self.code = {}
        self.steps = 0

    def decode(self, fidx):
        """Pre-decode a body into (op, a, b) triples with block ends resolved."""
        if fidx in self.code: return self.code[fidx]
        m = self.m; s, e = m.code[fidx - self.nimp]; b = m.raw
        n, i = uleb(b, s); nloc = 0
        for _ in range(n):
            c, i = uleb(b, i); i += 1; nloc += c
        ins = []; stack = []
        while i < e:
            o = b[i]; i += 1; a = bb = None
            if o in (0x02, 0x03, 0x04):
                bt = b[i]
                if bt == 0x40: a = 0; i += 1
                elif bt in (0x7f, 0x7e): a = 1; i += 1
                else: raise Trap("block type")
                stack.append(len(ins))
            elif o == 0x05:
                ins[stack[-1]][2] = len(ins)          # if -> else position
            elif o == 0x0b:
                if stack:
                    st = stack.pop()
                    if ins[st][0] == 0x04 and ins[st][2] is None: ins[st][2] = len(ins)
                    ins[st].append(len(ins))            # index of matching end
            elif o in (0x0c, 0x0d, 0x10, 0x20, 0x21, 0x22, 0x23, 0x24): a, i = uleb(b, i)
            elif o == 0x0e:
                c, i = uleb(b, i); L = []
                for _ in range(c + 1):
                    v, i = uleb(b, i); L.append(v)
                a = L
            elif o == 0x11: raise Trap("call_indirect in body")
            elif 0x28 <= o <= 0x3e: _, i = uleb(b, i); a, i = uleb(b, i)
            elif o in (0x3f, 0x40): i += 1
            elif o == 0x41: a, i = sleb(b, i); a &= M32
            elif o == 0x42: a, i = sleb(b, i); a &= M64
            elif o in (0x43, 0x44): raise Trap("float const")
            elif o == 0xfc:
                a, i = uleb(b, i)
                if a == 10: i += 2
                elif a == 11: i += 1
                else: raise Trap("0xfc %d" % a)
            ins.append([o, a, bb])
        ins = [tuple(x) if len(x) == 4 else (x[0], x[1], x[2], None) for x in ins]
        t = m.types[m.funcs[fidx - self.nimp]]
        self.code[fidx] = (ins, nloc, len(t[0]), len(t[1]))
        return self.code[fidx]

    def call(self, fidx, args):
        if fidx < self.nimp: raise Trap("import called")
        ins, nloc, npar, nres = self.decode(fidx)
        loc = list(args) + [0] * nloc
        st = []; labels = []          # labels: (is_loop, continuation pc, stack height, arity)
        mem = self.mem; G = self.globals
        pc = 0; n = len(ins)
        push = st.append; pop = st.pop
        while pc < n:
            o, a, b, c3 = ins[pc]; pc += 1
            self.steps += 1
            if o == 0x20: push(loc[a])
            elif o == 0x42 or o == 0x41: push(a)
            elif o == 0x29: x = pop() + a; push(int.from_bytes(mem[x:x + 8], "little"))
            elif o == 0x37: v = pop(); x = pop() + a; mem[x:x + 8] = v.to_bytes(8, "little")
            elif o == 0x21: loc[a] = pop()
            elif o == 0x22: loc[a] = st[-1]
            elif o == 0x7c: y = pop(); st[-1] = (st[-1] + y) & M64
            elif o == 0x7d: y = pop(); st[-1] = (st[-1] - y) & M64
            elif o == 0x7e: y = pop(); st[-1] = (st[-1] * y) & M64
            elif o == 0x83: y = pop(); st[-1] &= y
            elif o == 0x84: y = pop(); st[-1] |= y
            elif o == 0x85: y = pop(); st[-1] ^= y
            elif o == 0x86: y = pop() & 63; st[-1] = (st[-1] << y) & M64
            elif o == 0x88: y = pop() & 63; st[-1] >>= y
            elif o == 0x87:
                y = pop() & 63; x = st[-1]
                st[-1] = ((x - (1 << 64) if x >> 63 else x) >> y) & M64
            elif o == 0x23: push(G[a])
            elif o == 0x24: G[a] = pop()
            elif o == 0x02: labels.append((False, c3 + 1, len(st), a))
            elif o == 0x03: labels.append((True, pc, len(st), 0))
            elif o == 0x04:
                c = pop(); labels.append((False, c3 + 1, len(st), a))
                if not c:
                    e = b
                    pc = e + 1 if ins[e][0] == 0x05 else e   # to the else body, or to the end instruction
            elif o == 0x05:                                   # reached the end of the then-branch
                pc = labels[-1][1] - 1
            elif o == 0x0b:
                if labels: labels.pop()
            elif o == 0x0c or o == 0x0d or o == 0x0e:
                if o == 0x0d:
                    if not pop(): continue
                elif o == 0x0e:
                    k = pop(); a = a[k] if k < len(a) - 1 else a[-1]
                if a >= len(labels):                          # branch to the function label: return
                    break
                lab = labels[-1 - a]
                if lab[3]: vals = st[-lab[3]:]
                else: vals = []
                del st[lab[2]:]; st.extend(vals)
                if lab[0]: del labels[len(labels) - a:]
                else: del labels[len(labels) - a - 1:]
                pc = lab[1]
            elif o == 0x0f: break
            elif o == 0x10:
                cins = self.decode(a) if a >= self.nimp else None
                if cins is None: raise Trap("import called: %d" % a)
                npr = cins[2]
                cargs = st[len(st) - npr:] if npr else []
                if npr: del st[len(st) - npr:]
                st.extend(self.call(a, cargs))
            elif o == 0x1a: pop()
            elif o == 0x1b: c = pop(); y = pop(); st[-1] = st[-1] if c else y
            elif o == 0x28: x = pop() + a; push(int.from_bytes(mem[x:x + 4], "little"))
            elif o == 0x2d or o == 0x31: push(mem[pop() + a])
            elif o == 0x2c or o == 0x30: v = mem[pop() + a]; push((v | (M64 if o == 0x30 else M32) ^ 0xff) if v & 0x80 else v)
            elif o == 0x2f or o == 0x33: x = pop() + a; push(int.from_bytes(mem[x:x + 2], "little"))
            elif o == 0x35: x = pop() + a; push(int.from_bytes(mem[x:x + 4], "little"))
            elif o == 0x34: x = pop() + a; v = int.from_bytes(mem[x:x + 4], "little"); push(v | 0xffffffff00000000 if v >> 31 else v)
            elif o == 0x32: x = pop() + a; v = int.from_bytes(mem[x:x + 2], "little"); push(v | 0xffffffffffff0000 if v >> 15 else v)
            elif o == 0x36: v = pop(); x = pop() + a; mem[x:x + 4] = (v & M32).to_bytes(4, "little")
            elif o == 0x3a or o == 0x3c: v = pop(); mem[pop() + a] = v & 0xff
            elif o == 0x3b or o == 0x3d: v = pop(); x = pop() + a; mem[x:x + 2] = (v & 0xffff).to_bytes(2, "little")
            elif o == 0x3e: v = pop(); x = pop() + a; mem[x:x + 4] = (v & M32).to_bytes(4, "little")
            elif o == 0x45 or o == 0x50: st[-1] = 0 if st[-1] else 1
            elif o == 0x46 or o == 0x51: y = pop(); st[-1] = int(st[-1] == y)
            elif o == 0x47 or o == 0x52: y = pop(); st[-1] = int(st[-1] != y)
            elif o == 0x49 or o == 0x54: y = pop(); st[-1] = int(st[-1] < y)
            elif o == 0x4b or o == 0x56: y = pop(); st[-1] = int(st[-1] > y)
            elif o == 0x4d or o == 0x58: y = pop(); st[-1] = int(st[-1] <= y)
            elif o == 0x4f or o == 0x5a: y = pop(); st[-1] = int(st[-1] >= y)
            elif o in (0x48, 0x4a, 0x4c, 0x4e):
                y = pop(); x = st[-1]; x = x - (1 << 32) if x >> 31 else x; y = y - (1 << 32) if y >> 31 else y
                st[-1] = int(x < y if o == 0x48 else x > y if o == 0x4a else x <= y if o == 0x4c else x >= y)
            elif o in (0x53, 0x55, 0x57, 0x59):
                y = pop(); x = st[-1]; x = x - (1 << 64) if x >> 63 else x; y = y - (1 << 64) if y >> 63 else y
                st[-1] = int(x < y if o == 0x53 else x > y if o == 0x55 else x <= y if o == 0x57 else x >= y)
            elif o == 0x6a: y = pop(); st[-1] = (st[-1] + y) & M32
            elif o == 0x6b: y = pop(); st[-1] = (st[-1] - y) & M32
            elif o == 0x6c: y = pop(); st[-1] = (st[-1] * y) & M32
            elif o == 0x71: y = pop(); st[-1] &= y
            elif o == 0x72: y = pop(); st[-1] |= y
            elif o == 0x73: y = pop(); st[-1] ^= y
            elif o == 0x74: y = pop() & 31; st[-1] = (st[-1] << y) & M32
            elif o == 0x76: y = pop() & 31; st[-1] >>= y
            elif o == 0x75:
                y = pop() & 31; x = st[-1]; st[-1] = ((x - (1 << 32) if x >> 31 else x) >> y) & M32
            elif o == 0x6e or o == 0x80:
                y = pop()
                if y == 0: raise Trap("divide by zero")
                st[-1] //= y
            elif o == 0x70 or o == 0x82:
                y = pop()
                if y == 0: raise Trap("remainder by zero")
                st[-1] %= y
            elif o == 0x7f or o == 0x81:
                y = pop(); x = st[-1]; x = x - (1 << 64) if x >> 63 else x; y = y - (1 << 64) if y >> 63 else y
                if y == 0: raise Trap("divide by zero")
                if o == 0x7f:
                    q = abs(x) // abs(y); q = -q if (x < 0) != (y < 0) else q
                    if q == 1 << 63: raise Trap("overflow")
                    st[-1] = q & M64
                else:
                    r = abs(x) % abs(y); st[-1] = (-r if x < 0 else r) & M64
            elif o == 0x79: x = st[-1]; st[-1] = 64 - x.bit_length()
            elif o == 0x7a: x = st[-1]; st[-1] = 64 if x == 0 else (x & -x).bit_length() - 1
            elif o == 0x7b: st[-1] = bin(st[-1]).count("1")
            elif o == 0x67: x = st[-1]; st[-1] = 32 - x.bit_length()
            elif o == 0x68: x = st[-1]; st[-1] = 32 if x == 0 else (x & -x).bit_length() - 1
            elif o == 0x69: st[-1] = bin(st[-1]).count("1")
            elif o == 0x89: y = pop() & 63; x = st[-1]; st[-1] = ((x << y) | (x >> (64 - y))) & M64 if y else x
            elif o == 0x8a: y = pop() & 63; x = st[-1]; st[-1] = ((x >> y) | (x << (64 - y))) & M64 if y else x
            elif o == 0x77: y = pop() & 31; x = st[-1]; st[-1] = ((x << y) | (x >> (32 - y))) & M32 if y else x
            elif o == 0x78: y = pop() & 31; x = st[-1]; st[-1] = ((x >> y) | (x << (32 - y))) & M32 if y else x
            elif o == 0xa7: st[-1] &= M32
            elif o == 0xad: pass
            elif o == 0xac: x = st[-1]; st[-1] = x | 0xffffffff00000000 if x >> 31 else x
            elif o == 0xc2: x = st[-1] & 0xff; st[-1] = x | 0xffffffffffffff00 if x >> 7 else x
            elif o == 0xc3: x = st[-1] & 0xffff; st[-1] = x | 0xffffffffffff0000 if x >> 15 else x
            elif o == 0xc4: x = st[-1] & M32; st[-1] = x | 0xffffffff00000000 if x >> 31 else x
            elif o == 0xc0: x = st[-1] & 0xff; st[-1] = x | 0xffffff00 if x >> 7 else x
            elif o == 0xc1: x = st[-1] & 0xffff; st[-1] = x | 0xffff0000 if x >> 15 else x
            elif o == 0x01: pass
            elif o == 0x00: raise Trap("unreachable")
            elif o == 0x3f: push(len(mem) // 65536)
            elif o == 0xfc:
                if a == 10: cnt = pop(); src = pop(); dst = pop(); mem[dst:dst + cnt] = mem[src:src + cnt]
                else: cnt = pop(); val = pop(); dst = pop(); mem[dst:dst + cnt] = bytes([val & 0xff]) * cnt
            else: raise Trap("opcode %#x" % o)
        return st[len(st) - nres:] if nres else []


def main():
    path, mapf, vecf, expf, every, offset, outf = sys.argv[1:8]
    every = int(every); offset = int(offset)
    E = Engine(path); names = json.load(open(mapf))["names"]
    mem = E.mem; B = E.base; SP0 = B + 0x200000; O = B + 0x280000
    ST, SC, PC, DATA = O + 256, O + 384, O + 448, O + 512
    V = "github.com/ethereum/go-ethereum/core/vm."
    opn = {"ADD": "opAdd", "SUB": "opSub", "MUL": "opMul", "DIV": "opDiv", "SDIV": "opSdiv", "MOD": "opMod", "SMOD": "opSmod", "EXP": "opExp",
           "SIGNEXTEND": "opSignExtend", "BYTE": "opByte", "ADDMOD": "opAddmod", "MULMOD": "opMulmod", "LT": "opLt", "GT": "opGt", "SLT": "opSlt",
           "SGT": "opSgt", "EQ": "opEq", "ISZERO": "opIszero", "NOT": "opNot", "SHL": "opSHL", "SHR": "opSHR", "SAR": "opSAR", "AND": "opAnd", "OR": "opOr", "XOR": "opXor"}
    fidx = {k: int(names[V + v][1:]) + E.nimp for k, v in opn.items()}
    def w64(p, v): mem[p:p + 8] = v.to_bytes(8, "little")
    res = {"run": 0, "equal": 0, "different": [], "traps": [], "byOp": {}}
    with open(vecf) as fv, open(expf) as fe:
        for ln, (line, exp) in enumerate(zip(fv, fe)):
            if ln % every != offset: continue
            p = line.split()
            if p[0] != "O": continue
            ops = [int(x, 16) for x in p[2:]]; n = len(ops)
            for i, v in enumerate(ops): mem[DATA + 32 * (n - 1 - i):DATA + 32 * (n - i)] = v.to_bytes(32, "little")
            w64(ST, DATA); w64(ST + 8, n); w64(ST + 16, 1024); w64(SC, 0); w64(SC + 8, ST); w64(SC + 16, 0); w64(PC, 0)
            w64(SP0, 0); w64(SP0 + 8, PC); w64(SP0 + 16, 0); w64(SP0 + 24, SC)
            mem[SP0 + 32:SP0 + 72] = b"\xee" * 40
            E.globals[0] = SP0
            try:
                r = E.call(fidx[p[1]], [0])
                assert r == [0] and E.globals[0] == SP0 + 8 and int.from_bytes(mem[ST + 8:ST + 16], "little") == 1
                assert mem[SP0 + 32:SP0 + 72] == bytes(40), "handler returned data or an error"
                got = "%x" % int.from_bytes(mem[DATA:DATA + 32], "little")
            except Trap as t:
                res["traps"].append((ln, str(t))); got = "TRAP"
            res["run"] += 1; res["byOp"][p[1]] = res["byOp"].get(p[1], 0) + 1
            if got == exp.strip(): res["equal"] += 1
            else: res["different"].append((ln, line.strip(), exp.strip(), got))
    res["wasmInstructionsInterpreted"] = E.steps; res["functionsDecoded"] = len(E.code)
    res["every"] = every; res["offset"] = offset
    json.dump(res, open(outf, "w"), indent=1)
    print(json.dumps({k: (v if not isinstance(v, list) else v[:3]) for k, v in res.items()}))


if __name__ == "__main__":
    main()
