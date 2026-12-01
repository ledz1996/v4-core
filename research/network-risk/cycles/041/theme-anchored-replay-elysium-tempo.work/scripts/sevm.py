"""A second gasless Cancun interpreter, written for cycle 040 from the execution specification. It shares no code with
tools/opdiff/pyevm.py or evm.py: its own arithmetic helpers, keccak from safe-pysha3. It runs one contract (the
PoolManager). Storage reads go through a callback so a missing witness is an error and never a silent zero, every
outgoing call goes through a callback (the replay driver answers from the mined call tree), and logs are kept.
"""
import sha3

M = 1 << 256
MASK = M - 1
SIGN = 1 << 255
A160 = (1 << 160) - 1

def keccak(b): return sha3.keccak_256(bytes(b)).digest()
def sgn(x): return x - M if x & SIGN else x

class Halt(Exception): pass
class Unsupported(Exception): pass

def jumpdests(code):
    out = bytearray(len(code)); i = 0; n = len(code)
    while i < n:
        op = code[i]
        if op == 0x5b: out[i] = 1
        if 0x60 <= op <= 0x7f: i += op - 0x5f
        i += 1
    return out

class Machine:
    def __init__(self, address, code, sload, extcall, balance):
        self.addr = address; self.code = bytes(code); self.jd = jumpdests(self.code)
        self.sload_cb = sload          # slot -> value (pre-state), raises when no witness
        self.norm = lambda k: k        # slot index normalisation (the C-Chain clears bit 248)
        self.fault = None              # optional planted fault: (opcode, function(result, operands) -> result)
        self.max_steps = None
        self.last = None               # operands of the last instrumented opcode, for planted faults
        self.flags = set()             # planted control-flow or memory faults: "jumpi_low64", "mcopy_forward"
        self.codes = {}                # other contracts' code, used only by DELEGATECALL in the reference test harness
        self.extcall = extcall         # (kind, to, value, data, static) -> (ok, returndata)
        self.balance = balance         # own native balance
        self.written = {}              # slot -> value, persistent writes that survive
        self.read = set()              # slots read from the pre-state
        self.transient = {}
        self.logs = []
        self.steps = 0
        self.opcount = {}
        self.wide_mulmod = 0           # MULMOD whose product needs more than 256 bits
        self.wide_sites = {}           # cycle 41: pc -> count of MULMOD with a wide product
        self.cls = {}                  # operand class -> count, for the opcodes whose edges matter to the pool math
        self.sites = {}                # pc -> count for MULMOD, SDIV, SMOD, SIGNEXTEND, SAR, BYTE, DIV, MOD, ADDMOD, EXP

    # state with rollback
    def snap(self): return (dict(self.written), dict(self.transient), len(self.logs), self.balance)
    def restore(self, s): self.written, self.transient, self.balance = s[0], s[1], s[3]; del self.logs[s[2]:]

    def sload(self, k):
        k = self.norm(k)
        if k in self.written: return self.written[k]
        self.read.add(k); return self.sload_cb(k)

    def enter(self, caller, value, data, static):
        """A call into the contract. Returns (ok, returndata); state is rolled back when not ok."""
        s = self.snap()
        self.balance += value
        try: ok, ret = self._run(caller, value, bytes(data), static)
        except Halt: ok, ret = False, b""
        if not ok: self.restore(s)
        return ok, ret

    def _run(self, caller, value, data, static, code=None):
        if code is None: code = self.code; jd = self.jd
        else: jd = jumpdests(code)
        n = len(code); me = self.addr
        st = []; mem = bytearray(); pc = 0; rd = b""; oc = self.opcount; sites = self.sites; cls = self.cls
        def C(k): cls[k] = cls.get(k, 0) + 1
        push = st.append; pop = st.pop

        def grow(off, size):
            if size == 0: return
            end = off + size
            if end > 1 << 25: raise Halt("memory")
            if end > len(mem): mem.extend(bytes(((end + 31) // 32) * 32 - len(mem)))

        while pc < n:
            op = code[pc]; self.steps += 1; oc[op] = oc.get(op, 0) + 1
            if self.max_steps is not None and self.steps > self.max_steps: raise TimeoutError("step limit")
            if 0x5f <= op <= 0x7f:
                k = op - 0x5f
                push(int.from_bytes(code[pc + 1:pc + 1 + k] + bytes(max(0, pc + 1 + k - n)), "big") if k else 0)
                pc += k + 1
            elif 0x80 <= op <= 0x8f:
                k = op - 0x7f
                if len(st) < k: raise Halt("underflow")
                push(st[-k]); pc += 1
            elif 0x90 <= op <= 0x9f:
                k = op - 0x8e
                if len(st) < k: raise Halt("underflow")
                st[-1], st[-k] = st[-k], st[-1]; pc += 1
            else:
                try:
                    if op == 0x5b: pass
                    elif op == 0x50: pop()
                    elif op == 0x01: a = pop(); b = pop(); push((a + b) % M)
                    elif op == 0x02: a = pop(); b = pop(); push((a * b) % M)
                    elif op == 0x03: a = pop(); b = pop(); push((a - b) % M)
                    elif op == 0x04:
                        a = pop(); b = pop(); push(0 if b == 0 else a // b); sites[pc] = sites.get(pc, 0) + 1; self.last = (a, b)
                        C("DIV by zero" if b == 0 else "DIV full width divisor" if b >> 192 else "DIV dividend above 2^255" if a >> 255 else "DIV other")
                    elif op == 0x05:
                        a = sgn(pop()); b = sgn(pop()); sites[pc] = sites.get(pc, 0) + 1; self.last = (a, b)
                        C("SDIV by zero" if b == 0 else "SDIV min by -1" if (a == -(1 << 255) and b == -1) else "SDIV %s/%s%s" % ("neg" if a < 0 else "pos", "neg" if b < 0 else "pos", " inexact" if a % b else " exact"))
                        if b == 0: push(0)
                        else:
                            q = abs(a) // abs(b)
                            push((q if (a < 0) == (b < 0) else -q) % M)
                    elif op == 0x06:
                        a = pop(); b = pop(); push(0 if b == 0 else a % b); sites[pc] = sites.get(pc, 0) + 1
                        C("MOD by zero" if b == 0 else "MOD other")
                    elif op == 0x07:
                        a = sgn(pop()); b = sgn(pop()); sites[pc] = sites.get(pc, 0) + 1; self.last = (a, b)
                        C("SMOD by zero" if b == 0 else "SMOD %s%%%s%s" % ("neg" if a < 0 else "pos", "neg" if b < 0 else "pos", " nonzero" if abs(a) % abs(b) else " zero"))
                        if b == 0: push(0)
                        else:
                            r = abs(a) % abs(b); push((-r if a < 0 else r) % M)
                    elif op == 0x08:
                        a = pop(); b = pop(); c = pop(); push(0 if c == 0 else (a + b) % c); sites[pc] = sites.get(pc, 0) + 1; C("ADDMOD")
                    elif op == 0x09:
                        a = pop(); b = pop(); c = pop(); push(0 if c == 0 else (a * b) % c); sites[pc] = sites.get(pc, 0) + 1
                        self.last = (a, b, c)
                        if a * b >= M: self.wide_mulmod += 1; self.wide_sites[pc] = self.wide_sites.get(pc, 0) + 1
                        C("MULMOD modulus zero" if c == 0 else "MULMOD %s product, modulus %s" % ("wide" if a * b >= M else "narrow", "2^256-1" if c == MASK else "four limbs" if c >> 192 else "three limbs" if c >> 128 else "two limbs or fewer"))
                        if c and a * b >= M and c != MASK and (a * b // c) >> 192: C("MULMOD wide product, quotient above 2^192")
                    elif op == 0x0a: a = pop(); b = pop(); push(pow(a, b, M)); sites[pc] = sites.get(pc, 0) + 1; C("EXP")
                    elif op == 0x0b:
                        k = pop(); x = pop(); sites[pc] = sites.get(pc, 0) + 1; self.last = (k, x)
                        C("SIGNEXTEND index %s, sign bit %d" % (k if k < 31 else "31 or more", (x >> (8 * k + 7)) & 1 if k < 31 else x >> 255))
                        if k < 31:
                            bit = 8 * k + 7; low = x & ((1 << (bit + 1)) - 1)
                            push(low | (MASK ^ ((1 << (bit + 1)) - 1)) if (x >> bit) & 1 else low)
                        else: push(x)
                    elif op == 0x10: a = pop(); b = pop(); push(1 if a < b else 0)
                    elif op == 0x11: a = pop(); b = pop(); push(1 if a > b else 0)
                    elif op == 0x12: a = sgn(pop()); b = sgn(pop()); push(1 if a < b else 0); self.last = (a, b)
                    elif op == 0x13: a = sgn(pop()); b = sgn(pop()); push(1 if a > b else 0); self.last = (a, b)
                    elif op == 0x14: a = pop(); b = pop(); push(1 if a == b else 0)
                    elif op == 0x15: push(1 if pop() == 0 else 0)
                    elif op == 0x16: a = pop(); b = pop(); push(a & b)
                    elif op == 0x17: a = pop(); b = pop(); push(a | b)
                    elif op == 0x18: a = pop(); b = pop(); push(a ^ b)
                    elif op == 0x19: push(MASK - pop())
                    elif op == 0x1a:
                        i = pop(); x = pop(); push((x >> (8 * (31 - i))) & 0xff if i < 32 else 0); sites[pc] = sites.get(pc, 0) + 1
                        C("BYTE index above 31" if i > 31 else "BYTE index 0 to 31"); self.last = (i, x)
                    elif op == 0x1b:
                        s = pop(); x = pop(); push((x << s) % M if s < 256 else 0)
                        if s > 255: C("SHL by 256 or more")
                    elif op == 0x1c:
                        s = pop(); x = pop(); push(x >> s if s < 256 else 0)
                        if s > 255: C("SHR by 256 or more")
                    elif op == 0x1d:
                        s = pop(); x = sgn(pop()); sites[pc] = sites.get(pc, 0) + 1; self.last = (s, x)
                        C("SAR shift %s, %s value" % ("255" if s == 255 else "256 or more" if s > 255 else "under 255", "negative" if x < 0 else "non-negative"))
                        push((x >> s) % M if s < 256 else (MASK if x < 0 else 0))
                    elif op == 0x20:
                        off = pop(); size = pop(); grow(off, size); push(int.from_bytes(keccak(mem[off:off + size]), "big"))
                    elif op == 0x30: push(me)
                    elif op == 0x33: push(caller)
                    elif op == 0x34: push(value)
                    elif op == 0x35:
                        off = pop(); push(int.from_bytes(data[off:off + 32].ljust(32, b"\0"), "big") if off < len(data) else 0)
                    elif op == 0x36: push(len(data))
                    elif op == 0x37:
                        d = pop(); off = pop(); size = pop(); grow(d, size)
                        if size: mem[d:d + size] = (data[off:off + size] if off < len(data) else b"").ljust(size, b"\0")
                    elif op == 0x38: push(n)
                    elif op == 0x39:
                        d = pop(); off = pop(); size = pop(); grow(d, size)
                        if size: mem[d:d + size] = (code[off:off + size] if off < n else b"").ljust(size, b"\0")
                    elif op == 0x3d: push(len(rd))
                    elif op == 0x3e:
                        d = pop(); off = pop(); size = pop()
                        if off + size > len(rd): raise Halt("returndata bounds")
                        grow(d, size)
                        if size: mem[d:d + size] = rd[off:off + size]
                    elif op == 0x47: push(self.balance)
                    elif op == 0x51: off = pop(); grow(off, 32); push(int.from_bytes(mem[off:off + 32], "big"))
                    elif op == 0x52: off = pop(); v = pop(); grow(off, 32); mem[off:off + 32] = v.to_bytes(32, "big")
                    elif op == 0x53: off = pop(); v = pop(); grow(off, 1); mem[off] = v & 0xff
                    elif op == 0x54: push(self.sload(pop()))
                    elif op == 0x55:
                        if static: raise Halt("sstore in static")
                        k = self.norm(pop()); v = pop(); self.sload(k)
                        self.nsstore = getattr(self, "nsstore", 0) + 1   # cycle 41: planted fault "storage write dropped"
                        self.sstore_seq = getattr(self, "sstore_seq", []); self.sstore_seq.append((k, v))
                        if (self.nsstore - 1) not in getattr(self, "drop_sstore", ()): self.written[k] = v
                    elif op == 0x56:
                        d = pop()
                        if d >= n or not jd[d]: raise Halt("jump")
                        pc = d; continue
                    elif op == 0x57:
                        d = pop(); c = pop()
                        if "jumpi_low64" in self.flags: c &= (1 << 64) - 1
                        if c != 0:
                            if d >= n or not jd[d]: raise Halt("jump")
                            pc = d; continue
                    elif op == 0x58: push(pc)
                    elif op == 0x59: push(len(mem))
                    elif op == 0x5a: push(1 << 40)
                    elif op == 0x5c: push(self.transient.get(pop(), 0))
                    elif op == 0x5d:
                        if static: raise Halt("tstore in static")
                        k = pop(); self.transient[k] = pop()
                    elif op == 0x5e:
                        d = pop(); s = pop(); size = pop(); grow(max(d, s), size)
                        if size and "mcopy_forward" in self.flags:
                            for j in range(size): mem[d + j] = mem[s + j]
                        elif size: mem[d:d + size] = bytes(mem[s:s + size])
                    elif 0xa0 <= op <= 0xa4:
                        if static: raise Halt("log in static")
                        off = pop(); size = pop(); grow(off, size)
                        topics = [pop() for _ in range(op - 0xa0)]
                        self.logs.append((topics, bytes(mem[off:off + size])))
                    elif op in (0xf1, 0xfa):
                        pop(); to = pop() & A160
                        val = pop() if op == 0xf1 else 0
                        io = pop(); isz = pop(); oo = pop(); osz = pop()
                        grow(io, isz); grow(oo, osz)
                        if val and static: raise Halt("value in static")
                        if to == me: raise Unsupported("self call")
                        if val > self.balance: ok, rd = False, b""
                        else:
                            ok, rd = self.extcall("CALL" if op == 0xf1 else "STATICCALL", to, val, bytes(mem[io:io + isz]), static or op == 0xfa)
                        k = min(osz, len(rd))
                        if k: mem[oo:oo + k] = rd[:k]
                        push(1 if ok else 0)
                    elif op == 0xf4:
                        pop(); to = pop() & A160; io = pop(); isz = pop(); oo = pop(); osz = pop()
                        grow(io, isz); grow(oo, osz)
                        if to not in self.codes: raise Unsupported("delegatecall to unknown code")
                        s = self.snap()
                        try: ok, rd = self._run(caller, value, bytes(mem[io:io + isz]), static, self.codes[to])
                        except Halt: ok, rd = False, b""
                        if not ok: self.restore(s)
                        k = min(osz, len(rd))
                        if k: mem[oo:oo + k] = rd[:k]
                        push(1 if ok else 0)
                    elif op == 0xf3: off = pop(); size = pop(); grow(off, size); return True, bytes(mem[off:off + size])
                    elif op == 0xfd: off = pop(); size = pop(); grow(off, size); return False, bytes(mem[off:off + size])
                    elif op == 0x00: return True, b""
                    elif op == 0xfe: raise Halt("invalid")
                    else: raise Unsupported("opcode %#x at pc %d" % (op, pc))
                except IndexError:
                    raise Halt("underflow")
                if self.fault is not None and op == self.fault[0]: st[-1] = self.fault[1](st[-1], self) % M
                pc += 1
            if len(st) > 1024: raise Halt("overflow")
        return True, b""
