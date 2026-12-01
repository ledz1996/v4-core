"""Cycle 41. Translator from an emitted instruction stream (the text lines of streams-chains.json / dump41.py) to z3 bit
vector terms. 64 bit registers, the four arithmetic flags, 256 bit ymm registers, and memory as named 64 bit cells:
EVM stack cells addressed by their offset from the rbp of the stream's entry, the stack size counter at [rsp+0x30], and
the read-only constants of the block. Written from the Intel SDM instruction descriptions; shares no code with the
cycle 27 x86 model (x86emu.py) or with pyevm.py.

Semantics that are undefined in the SDM (OF after a shift by more than one, ZF and SF after imul, AF and PF always)
are fresh unconstrained variables, so no proof can lean on them.
A call through a read-only pointer is a runtime helper: its result word is written through the pointer in rdi (or rsi
for SLOAD), every caller-saved register, every ymm register and the flags become fresh variables (System V ABI), and
rbx, rbp, rsp, r12 to r15 and all memory other than the result word are kept."""
import re, z3

BV = z3.BitVecVal
GP = ['rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi', 'rbp', 'rsp'] + ['r%d' % i for i in range(8, 16)]
SUBREG = {r: (r, 64) for r in GP}
for r in ('ax', 'bx', 'cx', 'dx', 'si', 'di', 'bp', 'sp'):
    SUBREG['e' + r] = ('r' + r, 32); SUBREG[r] = ('r' + r, 16)
for r in ('a', 'b', 'c', 'd'): SUBREG[r + 'l'] = ('r' + r + 'x', 8)
SUBREG['sil'] = ('rsi', 8); SUBREG['dil'] = ('rdi', 8)
for i in range(8, 16):
    SUBREG['r%dd' % i] = ('r%d' % i, 32); SUBREG['r%dw' % i] = ('r%d' % i, 16); SUBREG['r%db' % i] = ('r%d' % i, 8)
CALLER_SAVED = ['rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9', 'r10', 'r11']
PTRBITS = {'BYTE': 8, 'WORD': 16, 'DWORD': 32, 'QWORD': 64, 'XMMWORD': 128, 'YMMWORD': 256}
ROD_BASE = 0x700000000


class Unsupported(Exception):
    pass


def parse_operand(s):
    s = s.strip()
    m = re.match(r'^(?:(BYTE|WORD|DWORD|QWORD|XMMWORD|YMMWORD) PTR )?\[(.*)\]$', s)
    if m:
        inner = m.group(2).replace(' ', '')
        a = {'base': None, 'index': None, 'scale': 1, 'disp': 0, 'label': None, 'size': m.group(1)}
        for part in re.findall(r'[+-]?[^+-]+', inner):
            sign = -1 if part.startswith('-') else 1
            q = part.lstrip('+-')
            if re.match(r'^(0x[0-9a-fA-F]+|\d+)$', q): a['disp'] += sign * int(q, 0); continue
            mm = re.match(r'^(\w+)\*(\d+)$', q)
            if mm:
                assert sign == 1 and mm.group(1) in SUBREG; a['index'] = mm.group(1); a['scale'] = int(mm.group(2)); continue
            if q in SUBREG:
                assert sign == 1
                if a['base'] is None: a['base'] = q
                else: a['index'] = q
                continue
            a['label'] = q
        return ('mem', a)
    if s in SUBREG: return ('reg',) + SUBREG[s]
    m = re.match(r'^([xy])mm(\d+)$', s)
    if m: return ('vec', m.group(1), int(m.group(2)))
    if re.match(r'^-?(0x[0-9a-fA-F]+|\d+)$', s): return ('imm', int(s, 0))
    return ('label', s)


def parse_line(l):
    l = l.strip()
    if l.endswith(':'): return ('label', l[:-1], [])
    mn, _, rest = l.partition(' ')
    ops = [parse_operand(o) for o in rest.split(',')] if rest.strip() else []
    return ('ins', mn, ops)


class Fresh:
    """Names for variables that stand for values the stream does not define."""
    def __init__(self, tag): self.tag = tag; self.n = 0
    def bv(self, what, bits):
        self.n += 1; return z3.BitVec('%s_%s_%d' % (self.tag, what, self.n), bits)
    def bool(self, what):
        self.n += 1; return z3.Bool('%s_%s_%d' % (self.tag, what, self.n))


class State:
    def __init__(self, tag, ufs, rod, entry_cell, storage=None):
        self.fr = Fresh(tag); self.ufs = ufs; self.rod = rod; self.entry_cell = entry_cell
        self.r = {g: z3.BitVec('%s_%s0' % (tag, g), 64) for g in GP}
        self.ptr = {'rbx': ('ctx', 0)}
        self.y = {i: z3.BitVec('%s_ymm%d_0' % (tag, i), 256) for i in range(16)}
        self.f = {k: z3.Bool('%s_%s0' % (tag, k)) for k in ('cf', 'zf', 'sf', 'of')}
        self.mem = {}                       # ('S', off) -> 64 bit term; off relative to the rbp at chain entry
        self.rbp_off = 0
        self.ssize = z3.BitVec('%s_ssize0' % tag, 64); self.ssize0 = self.ssize
        self.path = []
        self.storage = storage if storage is not None else z3.Array('%s_storage0' % tag, z3.BitVecSort(256), z3.BitVecSort(256))
        self.events = []                    # ('sload', key, value) / ('sstore', key, value, gas) in order
        self.written = set()
        self.ctxbyte = None                 # callable: byte offset in runtime::Context -> 8 bit term (prove41 supplies the fields)
        self.tstorage = z3.Array('%s_tstorage0' % tag, z3.BitVecSort(256), z3.BitVecSort(256))

    def copy(self):
        s = State.__new__(State)
        s.fr = self.fr; s.ufs = self.ufs; s.rod = self.rod; s.entry_cell = self.entry_cell
        s.r = dict(self.r); s.ptr = dict(self.ptr); s.y = dict(self.y); s.f = dict(self.f); s.mem = dict(self.mem)
        s.rbp_off = self.rbp_off; s.ssize = self.ssize; s.ssize0 = self.ssize0; s.path = list(self.path)
        s.storage = self.storage; s.events = list(self.events); s.written = set(self.written)
        s.ctxbyte = self.ctxbyte; s.tstorage = self.tstorage
        return s

    # ---- memory -------------------------------------------------------------------------------------------------
    def addr(self, a):
        """-> ('S', off) | ('SP', off) | ('rod', off) | ('ptr', kind, off) for a pointer held in a register"""
        if a['label'] is not None: raise Unsupported('label memory operand %r' % a['label'])
        if a['index'] is not None: raise Unsupported('indexed memory operand')
        if a['base'] is None:
            if not ROD_BASE <= a['disp'] < ROD_BASE + 0x100000: raise Unsupported('absolute address %x' % a['disp'])
            return ('rod', a['disp'] - ROD_BASE)
        b = SUBREG[a['base']]
        if b[1] != 64: raise Unsupported('32 bit base register')
        if b[0] == 'rbp': return ('S', self.rbp_off + a['disp'])
        if b[0] == 'rsp': return ('SP', a['disp'])
        if b[0] in self.ptr:
            k, off = self.ptr[b[0]]; return (k, off + a['disp'])
        raise Unsupported('memory operand through %s, which holds no known pointer' % b[0])

    def rod_bits(self, off, bits):
        v = 0
        for k in range(bits // 8):
            if (off + k) not in self.rod: raise Unsupported('read-only byte %x not defined' % (off + k))
            v |= self.rod[off + k] << (8 * k)
        return BV(v, bits)

    def cell(self, off):
        if off % 8: raise Unsupported('unaligned stack cell %d' % off)
        k = ('S', off)
        if k not in self.mem: self.mem[k] = self.entry_cell(off)
        return self.mem[k]

    def load(self, a, bits):
        loc = self.addr(a)
        if loc[0] == 'rod': return self.rod_bits(loc[1], bits)
        if loc[0] == 'SP':
            if loc[1] != 0x30 or bits != 64: raise Unsupported('rsp slot %x' % loc[1])
            return self.ssize
        if loc[0] == 'S':
            if bits == 32: return z3.Extract(31, 0, self.cell(loc[1]))
            if bits % 64: raise Unsupported('load of %d bits' % bits)
            cs = [self.cell(loc[1] + 8 * k) for k in range(bits // 64)]
            return cs[0] if len(cs) == 1 else z3.Concat(*cs[::-1])
        if loc[0] == 'ctx':
            if self.ctxbyte is None or bits % 8: raise Unsupported('context read at %#x' % loc[1])
            bs = [self.ctxbyte(loc[1] + k) for k in range(bits // 8)]
            return bs[0] if len(bs) == 1 else z3.Concat(*bs[::-1])
        raise Unsupported('load through %r' % (loc,))

    def store(self, a, bits, v):
        loc = self.addr(a)
        if loc[0] == 'SP':
            if loc[1] != 0x30 or bits != 64: raise Unsupported('rsp slot %x' % loc[1])
            self.ssize = v; return
        if loc[0] != 'S' or bits % 64 or loc[1] % 8: raise Unsupported('store through %r of %d bits' % (loc, bits))
        for k in range(bits // 64):
            self.mem[('S', loc[1] + 8 * k)] = z3.Extract(64 * k + 63, 64 * k, v) if bits > 64 else v
            self.written.add(loc[1] + 8 * k)

    def word_at(self, off):
        return z3.Concat(*[self.cell(off + 8 * k) for k in (3, 2, 1, 0)])

    def read_ptr(self, reg):
        if reg not in self.ptr: raise Unsupported('call argument %s is no known pointer' % reg)
        k, off = self.ptr[reg]
        if k == 'S': return self.word_at(off)
        if k == 'rod': return self.rod_bits(off, 256)
        raise Unsupported('pointer kind %s' % k)

    def write_ptr(self, reg, v):
        if reg not in self.ptr or self.ptr[reg][0] != 'S': raise Unsupported('result pointer %s' % reg)
        off = self.ptr[reg][1]
        for k in range(4):
            self.mem[('S', off + 8 * k)] = z3.Extract(64 * k + 63, 64 * k, v); self.written.add(off + 8 * k)

    # ---- registers ----------------------------------------------------------------------------------------------
    def getreg(self, base, bits):
        v = self.r[base]
        return v if bits == 64 else z3.Extract(bits - 1, 0, v)

    def setreg(self, base, bits, v):
        if base in ('rsp', 'rbx'): raise Unsupported('write to %s' % base)
        if base == 'rbp': raise Unsupported('untracked write to rbp')
        self.ptr.pop(base, None)
        if bits == 64: self.r[base] = v
        elif bits == 32: self.r[base] = z3.ZeroExt(32, v)
        else: self.r[base] = z3.Concat(z3.Extract(63, bits, self.r[base]), v)

    def get(self, op, bits):
        if op[0] == 'reg':
            if op[1] == 'rbp': return z3.BitVec('RBP0', 64) + BV(self.rbp_off % (1 << 64), 64)
            return self.getreg(op[1], bits)
        if op[0] == 'imm': return BV(op[1] % (1 << bits), bits)
        if op[0] == 'mem': return self.load(op[1], bits)
        raise Unsupported('operand %r' % (op,))

    def put(self, op, bits, v):
        if op[0] == 'reg': self.setreg(op[1], bits, v)
        elif op[0] == 'mem': self.store(op[1], bits, v)
        else: raise Unsupported('destination %r' % (op,))

    def setflags(self, cf=None, zf=None, sf=None, of=None):
        for k, v in (('cf', cf), ('zf', zf), ('sf', sf), ('of', of)):
            self.f[k] = self.fr.bool('undef_' + k) if v is None else v

    def vec(self, op, bits=256):
        if op[0] == 'vec': return self.y[op[2]] if bits == 256 else z3.Extract(bits - 1, 0, self.y[op[2]])
        if op[0] == 'mem': return self.load(op[1], bits)
        raise Unsupported('vector operand %r' % (op,))

    def setvec(self, n, v):
        self.y[n] = v if v.size() == 256 else z3.ZeroExt(256 - v.size(), v)


def opbits(ops):
    """Operand size of a general instruction: that of its register operand; with none, that of the PTR keyword."""
    for o in ops:
        if o[0] == 'reg': return o[2]
    for o in ops:
        if o[0] == 'mem' and o[1]['size']: return PTRBITS[o[1]['size']]
    raise Unsupported('no operand size')


def b1(c): return z3.If(c, BV(1, 1), BV(0, 1))
def msb(v): return z3.Extract(v.size() - 1, v.size() - 1, v) == 1


def addsub(st, mn, a, b):
    n = a.size()
    cin = z3.ZeroExt(n, b1(st.f['cf'])) if mn in ('adc', 'sbb') else BV(0, n + 1)
    if mn in ('add', 'adc'):
        t = z3.ZeroExt(1, a) + z3.ZeroExt(1, b) + cin; r = z3.Extract(n - 1, 0, t)
        of = z3.And(msb(a) == msb(b), msb(r) != msb(a))
    else:
        t = z3.ZeroExt(1, a) - z3.ZeroExt(1, b) - cin; r = z3.Extract(n - 1, 0, t)
        of = z3.And(msb(a) != msb(b), msb(r) != msb(a))
    st.setflags(cf=z3.Extract(n, n, t) == 1, zf=r == 0, sf=msb(r), of=of)
    return r


COND = {
    'jne': lambda f: z3.Not(f['zf']), 'jnz': lambda f: z3.Not(f['zf']), 'je': lambda f: f['zf'], 'jz': lambda f: f['zf'],
    'jae': lambda f: z3.Not(f['cf']), 'jnb': lambda f: z3.Not(f['cf']), 'jnc': lambda f: z3.Not(f['cf']),
    'jb': lambda f: f['cf'], 'jc': lambda f: f['cf'], 'jnae': lambda f: f['cf'],
    'ja': lambda f: z3.And(z3.Not(f['cf']), z3.Not(f['zf'])), 'jbe': lambda f: z3.Or(f['cf'], f['zf']),
    'jl': lambda f: f['sf'] != f['of'], 'jge': lambda f: f['sf'] == f['of'], 'jnl': lambda f: f['sf'] == f['of'],
    'jle': lambda f: z3.Or(f['zf'], f['sf'] != f['of']), 'jg': lambda f: z3.And(z3.Not(f['zf']), f['sf'] == f['of']),
    'js': lambda f: f['sf'], 'jns': lambda f: z3.Not(f['sf']),
}
SETCC = {'set' + k[1:]: v for k, v in COND.items()}
HELPERS = {0x44e160: 'MUL', 0x397250: 'DIV', 0x397710: 'MOD', 0x398a70: 'MULMOD', 0x450670: 'SLOAD', 0x451fd0: 'SSTORE', 0x340570: 'TLOAD'}


def step(st, mn, ops):
    """One instruction without control flow. Returns None."""
    if mn == 'nop': return
    if mn == 'mov':
        n = opbits(ops)
        if ops[0][0] == 'reg' and ops[0][1] == 'rbp': raise Unsupported('mov to rbp')
        v = st.get(ops[1], n)
        srcptr = st.ptr.get(ops[1][1]) if ops[1][0] == 'reg' and n == 64 else None
        st.put(ops[0], n, v)
        if srcptr is not None and ops[0][0] == 'reg': st.ptr[ops[0][1]] = srcptr
        return
    if mn == 'movbe':
        n = opbits(ops)
        if ops[0][0] != 'reg': raise Unsupported('movbe to memory')
        v = st.get(ops[1], n)
        st.put(ops[0], n, z3.Concat(*[z3.Extract(8 * k + 7, 8 * k, v) for k in range(n // 8)])); return
    if mn == 'lea':
        d = ops[0]; a = ops[1][1]
        assert d[0] == 'reg' and d[2] == 64 and ops[1][0] == 'mem'
        if a['label'] is not None: raise Unsupported('lea of label')
        if d[1] == 'rbp':
            if a['base'] != 'rbp' or a['index'] is not None: raise Unsupported('lea rbp from another base')
            st.rbp_off += a['disp']; return
        if a['base'] is None:
            st.setreg(d[1], 64, BV(a['disp'], 64)); st.ptr[d[1]] = ('rod', a['disp'] - ROD_BASE); return
        if a['index'] is not None: raise Unsupported('lea with index')
        base = SUBREG[a['base']][0]
        if base == 'rbp':
            st.setreg(d[1], 64, z3.BitVec('RBP0', 64) + BV((st.rbp_off + a['disp']) % (1 << 64), 64)); st.ptr[d[1]] = ('S', st.rbp_off + a['disp']); return
        p = st.ptr.get(base)
        st.setreg(d[1], 64, st.r[base] + BV(a['disp'] % (1 << 64), 64))
        if p is not None: st.ptr[d[1]] = (p[0], p[1] + a['disp'])
        return
    if mn in ('add', 'adc', 'sub', 'sbb', 'cmp'):
        n = opbits(ops)
        if ops[0][0] == 'reg' and ops[0][1] == 'rbp':
            if mn != 'add' or ops[1][0] != 'imm': raise Unsupported('rbp arithmetic')
            a = st.get(ops[0], 64); b = BV(ops[1][1] % (1 << 64), 64); addsub(st, 'add', a, b)
            d = ops[1][1] % (1 << 64); st.rbp_off += d - (1 << 64) if d >> 63 else d; return
        a = st.get(ops[0], n); b = st.get(ops[1], n)
        r = addsub(st, 'sub' if mn == 'cmp' else mn, a, b)
        if mn != 'cmp': st.put(ops[0], n, r)
        return
    if mn in ('and', 'or', 'xor', 'test'):
        n = opbits(ops); a = st.get(ops[0], n); b = st.get(ops[1], n)
        r = {'and': a & b, 'test': a & b, 'or': a | b, 'xor': a ^ b}[mn]
        st.setflags(cf=z3.BoolVal(False), zf=r == 0, sf=msb(r), of=z3.BoolVal(False))
        if mn != 'test': st.put(ops[0], n, r)
        return
    if mn in ('shl', 'shr', 'sar'):
        n = opbits(ops[:1]); a = st.get(ops[0], n)
        if ops[1][0] != 'imm': raise Unsupported('shift by register')
        c = ops[1][1] & (63 if n == 64 else 31)
        if c == 0: return
        if mn == 'shl':
            r = a << c; cf = z3.Extract(n - c, n - c, a) == 1; of = (msb(r) != cf) if c == 1 else None
        elif mn == 'shr':
            r = z3.LShR(a, c); cf = z3.Extract(c - 1, c - 1, a) == 1; of = msb(a) if c == 1 else None
        else:
            r = a >> c; cf = z3.Extract(c - 1, c - 1, a) == 1; of = z3.BoolVal(False) if c == 1 else None
        st.setflags(cf=cf, zf=r == 0, sf=msb(r), of=of); st.put(ops[0], n, r); return
    if mn in ('shld', 'shrd'):
        n = opbits(ops[:1]); a = st.get(ops[0], n); b = st.get(ops[1], n)
        if ops[2][0] != 'imm': raise Unsupported('double shift by register')
        c = ops[2][1] & (63 if n == 64 else 31)
        if c == 0: return
        if mn == 'shld':
            r = (a << c) | z3.LShR(b, n - c); cf = z3.Extract(n - c, n - c, a) == 1
        else:
            r = z3.LShR(a, c) | (b << (n - c)); cf = z3.Extract(c - 1, c - 1, a) == 1
        st.setflags(cf=cf, zf=r == 0, sf=msb(r), of=(msb(r) != msb(a)) if c == 1 else None); st.put(ops[0], n, r); return
    if mn == 'imul':
        if len(ops) != 2: raise Unsupported('imul form')
        n = opbits(ops); a = st.get(ops[0], n); b = st.get(ops[1], n)
        full = z3.SignExt(n, a) * z3.SignExt(n, b)
        r = st.ufs.mul32(a, b) if n == 32 else z3.Extract(n - 1, 0, full)
        ov = z3.SignExt(n, z3.Extract(n - 1, 0, full)) != full
        st.setflags(cf=ov, zf=None, sf=None, of=ov); st.put(ops[0], n, r); return
    if mn == 'mulx':
        n = opbits(ops); assert n == 64
        full = st.ufs.mul64(st.r['rdx'], st.get(ops[2], 64))
        lo = z3.Extract(63, 0, full); hi = z3.Extract(127, 64, full)
        st.put(ops[1], 64, lo); st.put(ops[0], 64, hi); return
    if mn in SETCC:
        assert ops[0][0] == 'reg' and ops[0][2] == 8
        st.setreg(ops[0][1], 8, z3.ZeroExt(7, b1(SETCC[mn](st.f)))); return
    if mn == 'movzx':
        d, s = ops; assert d[0] == 'reg' and s[0] == 'reg'
        v = z3.ZeroExt(d[2] - s[2], st.getreg(s[1], s[2])); st.setreg(d[1], d[2], v); return
    # ---- AVX ----------------------------------------------------------------------------------------------------
    if mn in ('vmovaps', 'vmovups', 'vmovdqa', 'vmovdqu'):
        d, s = ops
        if d[0] == 'vec':
            bits = 256 if d[1] == 'y' else 128
            st.setvec(d[2], st.vec(s, bits)); return
        bits = 256 if s[1] == 'y' else 128
        st.store(d[1], bits, st.vec(s, bits)); return
    if mn in ('vmovd', 'vmovq'):
        d, s = ops; n = 32 if mn == 'vmovd' else 64
        if d[0] != 'vec': raise Unsupported('%s to a general register' % mn)
        v = st.getreg(s[1], n) if s[0] == 'reg' else st.load(s[1], n)
        st.setvec(d[2], v); return
    if mn == 'vpinsrq':
        d, s1, s2, im = ops; a = st.vec(s1, 128); q = st.get(s2, 64)
        r = z3.Concat(q, z3.Extract(63, 0, a)) if im[1] & 1 else z3.Concat(z3.Extract(127, 64, a), q)
        st.setvec(d[2], r); return
    if mn == 'vinserti128':
        d, s1, s2, im = ops; a = st.vec(s1, 256); x = st.vec(s2, 128)
        r = z3.Concat(x, z3.Extract(127, 0, a)) if im[1] & 1 else z3.Concat(z3.Extract(255, 128, a), x)
        st.setvec(d[2], r); return
    if mn in ('vpand', 'vpor', 'vpxor'):
        d, s1, s2 = ops; bits = 256 if d[1] == 'y' else 128
        a = st.vec(s1, bits); b = st.vec(s2, bits)
        st.setvec(d[2], {'vpand': a & b, 'vpor': a | b, 'vpxor': a ^ b}[mn]); return
    if mn == 'vpcmpeqd':
        d, s1, s2 = ops; bits = 256 if d[1] == 'y' else 128
        a = st.vec(s1, bits); b = st.vec(s2, bits)
        parts = [z3.If(z3.Extract(32 * k + 31, 32 * k, a) == z3.Extract(32 * k + 31, 32 * k, b), BV(0xffffffff, 32), BV(0, 32)) for k in range(bits // 32)]
        st.setvec(d[2], z3.simplify(z3.Concat(*parts[::-1]))); return
    if mn == 'vptest':
        a = st.vec(ops[0], 256 if ops[0][1] == 'y' else 128); b = st.vec(ops[1], a.size())
        st.setflags(cf=(~a & b) == 0, zf=(a & b) == 0, sf=z3.BoolVal(False), of=z3.BoolVal(False)); return
    if mn == 'vzeroupper':
        for i in range(16): st.y[i] = z3.ZeroExt(128, z3.Extract(127, 0, st.y[i]))
        return
    raise Unsupported('instruction %s' % mn)


def call(st, target):
    name = HELPERS.get(target)
    u = st.ufs
    if name == 'MUL': st.write_ptr('rdi', u.mul(st.read_ptr('rsi'), st.read_ptr('rdx')))
    elif name == 'MULMOD':
        a = st.read_ptr('rsi'); b = st.read_ptr('rdx'); n = st.read_ptr('rcx'); st.write_ptr('rdi', u.mulmod(a, b, n))
    elif name == 'DIV': st.write_ptr('rdi', u.div(st.read_ptr('rsi'), st.read_ptr('rdx')))
    elif name == 'SLOAD':
        if st.ptr.get('rdi') != ('ctx', 0): raise Unsupported('SLOAD without the context in rdi')
        key = st.read_ptr('rdx'); v = z3.Select(st.storage, key); st.events.append(('sload', key, v)); st.write_ptr('rsi', v)
    elif name == 'TLOAD':
        if st.ptr.get('rdi') != ('ctx', 0): raise Unsupported('TLOAD without the context in rdi')
        key = st.read_ptr('rdx'); v = z3.Select(st.tstorage, key); st.events.append(('tload', key, v)); st.write_ptr('rsi', v)
    elif name == 'SSTORE':
        if st.ptr.get('rdi') != ('ctx', 0): raise Unsupported('SSTORE without the context in rdi')
        key = st.read_ptr('rsi'); v = st.read_ptr('rdx'); gas = st.r['rcx']
        st.storage = z3.Store(st.storage, key, v); st.events.append(('sstore', key, v, gas))
    else: raise Unsupported('call to %x' % target)
    for g in CALLER_SAVED:
        st.r[g] = st.fr.bv('clob_' + g, 64); st.ptr.pop(g, None)
    for i in range(16): st.y[i] = st.fr.bv('clob_ymm%d' % i, 256)
    for k in ('cf', 'zf', 'sf', 'of'): st.f[k] = st.fr.bool('clobf_' + k)


def run(lines, st, maxpaths=64):
    """Execute a stream from state st. Returns a list of (state, exit) with exit one of ('block', pc), ('error',),
    ('table', 64 bit index term), ('fall',). Every conditional jump forks unless its condition simplifies to a constant."""
    prog = [parse_line(l) for l in lines]
    labels = {p[1]: i for i, p in enumerate(prog) if p[0] == 'label'}
    out = []; work = [(0, st)]
    while work:
        i, s = work.pop()
        while True:
            if i >= len(prog): out.append((s, ('fall',))); break
            kind, mn, ops = prog[i]
            if kind == 'label': i += 1; continue
            if mn == 'call':
                a = ops[0][1]; loc = s.addr(a)
                if loc[0] != 'rod': raise Unsupported('call through %r' % (loc,))
                call(s, s.rod_bits(loc[1], 64).as_long()); i += 1; continue
            if mn == 'jmp' or mn in COND:
                tgt = ops[0]
                if mn == 'jmp' and tgt[0] == 'reg': raise Unsupported('indirect jump outside the table pattern')
                name = tgt[1]
                if re.match(r'^B[0-9a-f]+$', name): ex = ('block', int(name[1:], 16))
                elif name == 'Error': ex = ('error',)
                elif name in labels: ex = None
                else: raise Unsupported('jump target %s' % name)
                if mn == 'jmp':
                    if ex is None: i = labels[name]; continue
                    out.append((s, ex)); break
                c = z3.simplify(COND[mn](s.f))
                if z3.is_true(c):
                    if ex is None: i = labels[name]; continue
                    out.append((s, ex)); break
                if z3.is_false(c): i += 1; continue
                t = s.copy(); t.path.append(c); s.path.append(z3.Not(c))
                if ex is None: work.append((labels[name], t))
                else: out.append((t, ex))
                if len(out) + len(work) > maxpaths: raise Unsupported('too many paths')
                i += 1; continue
            if mn == 'lea' and ops[1][0] == 'mem' and ops[1][1]['label'] == 'JumpTable':
                # lea rax,[JumpTable]; movsxd rcx,DWORD PTR [rax+IDX*4+0x0]; add rax,rcx; jmp rax
                k2, m2, o2 = prog[i + 1]; k3, m3, o3 = prog[i + 2]; k4, m4, o4 = prog[i + 3]
                ok = (m2 == 'movsxd' and o2[1][0] == 'mem' and o2[1][1]['base'] == ops[0][1] and o2[1][1]['scale'] == 4 and o2[1][1]['disp'] == 0
                      and m3 == 'add' and o3[0] == ops[0] and o3[1] == o2[0] and m4 == 'jmp' and o4[0] == ops[0] and i + 4 == len(prog))
                if not ok: raise Unsupported('jump table tail has another form')
                out.append((s, ('table', s.r[SUBREG[o2[1][1]['index']][0]]))); break
            step(s, mn, ops); i += 1
    return out
