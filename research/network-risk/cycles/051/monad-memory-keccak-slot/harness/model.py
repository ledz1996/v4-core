# z3 model of monad @2690448babbf compiled memory addressing at the v4-core
# delta-slot, ERC-20 payout and hook-return sites, checked against a byte-array
# EVM memory model.  Usage: python3 -I model.py [--nc NAME]
#   NC names: fastpath32, nozero, memmove_fwd, litdisp, none (default)
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z3 import *
import port

NC = 'none'
# Gas is irrelevant to memory contents.  GAS_FREE drops the (nonlinear) gas
# conditions from continuing paths: a sound over-approximation for UNSAT
# results (more states are explored, none removed).  --gas restores them.
GAS_FREE = '--gas' not in sys.argv
if '--nc' in sys.argv:
    NC = sys.argv[sys.argv.index('--nc') + 1]

B64 = lambda n: BitVecVal(n, 64)
B32 = lambda n: BitVecVal(n, 32)
ctr = [0]
def fresh(name, bits=64):
    ctr[0] += 1
    return BitVec('%s_%d' % (name, ctr[0]), bits)
def fresh_arr(name):
    ctr[0] += 1
    return Array('%s_%d' % (name, ctr[0]), BitVecSort(64), BitVecSort(8))
ZX = lambda v: ZeroExt(32, v) if v.size() == 32 else v

class Monad:
    """Frame state: ctx fields + current buffer indexed by (addr - handle)."""
    def __init__(s, **kw):
        s.__dict__.update(kw)
    def copy(s):
        return Monad(**dict(s.__dict__))

# ------------------------------------------------------------------ x86 port
REG64 = {'rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi'}
R32 = {'eax': 'rax', 'ecx': 'rcx', 'edx': 'rdx', 'esi': 'rsi', 'edi': 'rdi'}

def ctx_read(st, disp, w):
    name, fw = port.FIELDS[disp]
    assert fw == w, ('width', disp, w)
    return getattr(st, name)
def ctx_write(st, disp, w, v):
    name, fw = port.FIELDS[disp]
    assert fw == w, ('width', disp, w)
    setattr(st, name, v)

def opnd_get(st, regs, o):
    if isinstance(o, str):
        if o in REG64: return regs[o]
        return Extract(31, 0, regs[R32[o]])
    if o[0] == 'imm': return o[1]
    if o[0] == 'mem':
        return ctx_read(st, port.OFF[o[2]], o[3])
def opnd_set(st, regs, o, v):
    if isinstance(o, str):
        if o in REG64: regs[o] = v
        else: regs[R32[o]] = ZeroExt(32, v)  # 32-bit writes zero-extend
    else:
        ctx_write(st, port.OFF[o[2]], o[3], v)

def run_asm(prog, st, regs, cond, label_handlers):
    """Executes a straight-line asm list; conditional jumps fork.  Returns a
    list of (cond, st, regs) for paths reaching 'ret'.  Exit labels are
    handled by label_handlers[label](cond, st, regs) -> list or []."""
    out = []
    work = [(0, cond, st, dict(regs), {})]
    while work:
        pc, c, st, regs, fl = work.pop()
        while pc < len(prog):
            ins = prog[pc][2]; op = ins[0]
            if op in ('add', 'sub', 'shr', 'shl', 'imul', 'mov', 'cmp'):
                a = opnd_get(st, regs, ins[1]); b = opnd_get(st, regs, ins[2])
                w = a.size()
                if isinstance(b, int): b = BitVecVal(b, w)
                if op == 'add': r = a + b
                elif op == 'sub': r = a - b
                elif op == 'shr': r = LShR(a, b)
                elif op == 'shl': r = a << b
                elif op == 'imul': r = a * b
                elif op == 'mov': r = b
                elif op == 'cmp': r = a - b
                if op in ('sub', 'cmp', 'add'):
                    fl = {'SF': Extract(w - 1, w - 1, r) == 1, 'ZF': r == 0,
                          'CF': ULT(a, b) if op != 'add' else ULT(r, a)}
                if op != 'cmp':
                    opnd_set(st, regs, ins[1], r)
            elif op == 'lea':
                l = ins[2]
                regs[ins[1]] = regs[l[1]] + regs[l[2]] * l[3] + l[4]
            elif op in ('js', 'jb', 'ja', 'jae'):
                if op == 'js' and GAS_FREE:
                    pc += 1; continue
                t = {'js': fl['SF'], 'jb': fl['CF'], 'jae': Not(fl['CF']),
                     'ja': And(Not(fl['CF']), Not(fl['ZF']))}[op]
                for res in label_handlers[ins[1]](And(c, t), st.copy(), dict(regs)):
                    out.append(res)
                c = And(c, Not(t))
            elif op == 'ret':
                out.append((c, st, regs)); break
            else:
                raise Exception(op)
            pc += 1
    return out

# ------------------------------------------------- C++ ports (runtime side)
def increase_capacity(st, old_size, new_size, nozero=False):
    """context.cpp:47-76 monad_vm_runtime_increase_capacity"""
    parent_total = st.data - st.handle                       # parent_total_size()
    old_total = parent_total + ZX(old_size)
    new_total = parent_total + ZX(new_size)
    new_total_cap = new_total << 1                            # shl<1>
    nb = fresh('newhandle')
    old = st.buf; junk = fresh_arr('junk_alloc')
    i = BitVec('i_%d' % ctr[0], 64)
    if nozero or NC == 'nozero':
        nbuf = Lambda([i], If(ULT(i, old_total), old[i], junk[i]))
    else:
        nbuf = Lambda([i], If(ULT(i, old_total), old[i],     # memcpy
                       If(ULT(i, new_total_cap), BitVecVal(0, 8), junk[i])))  # bzero
    st.buf = nbuf
    st.cap = Extract(31, 0, new_total_cap - parent_total)
    st.handle = nb
    st.data = nb + parent_total
    st.pc.append(And(Extract(4, 0, nb) == 0, ULE(parent_total, B64(2**30 - 1))))
    return st

def raw_increase(prog, cond, st, regs):
    """monad_vm_runtime_increase_memory_raw_{v1,mip3} incl. .increase_capacity"""
    def oog(c, s, r): return []
    def inc_cap(c, s, r):
        saved_rax = r['rax']
        s = increase_capacity(s, Extract(31, 0, r['rsi']), Extract(31, 0, r['rdx']))
        r['rax'] = saved_rax         # callee-save restore (context.S:156-190)
        return [(c, s, r)]
    return run_asm(prog, st, regs, cond,
                   {'.out_of_gas_exit': oog, '.increase_capacity': inc_cap})

def expand_memory(st, min_size, mip3):
    """types.hpp:314-345 Context::expand_memory (C++), returns list of states"""
    ms = Extract(31, 0, min_size)
    res = []
    no = st.copy(); no.pc = st.pc + [Not(ULT(st.size, ms))]
    res.append(no)
    y = st.copy(); y.pc = st.pc + [ULT(st.size, ms)]
    wc = LShR(ms + 31, 5)
    new_size = wc << 5
    if mip3:
        y.pc.append(ULE(Extract(31, 0, y.data - y.handle) + new_size, B32(0x800000)))
        new_cost = ZX(LShR(wc, 1))
    else:
        c = ZX(wc); new_cost = UDiv(c * c, 512) + 3 * c
    y.gas = y.gas - (new_cost - y.cost)
    if not GAS_FREE:
        y.pc.append(y.gas >= 0)
    old_size = y.size
    y.size = new_size; y.cost = new_cost
    yc = y.copy(); yc.pc = y.pc + [ULT(y.cap, new_size)]
    yc = increase_capacity(yc, old_size, new_size)
    yn = y.copy(); yn.pc = y.pc + [Not(ULT(y.cap, new_size))]
    return [no, yn, yc]

def get_memory_offset(st, v):
    st.pc.append(ULT(v, B64(1 << 28)))    # is_bounded_by_bits<28> else exit OOG
    return v

def touch(st, off, read_size, form, mip3, touched=None):
    """emitter.cpp:6277-6383 touch_memory.  form: 'lit' | 'reg'.
    touched: touched_memory_size of the stack element (non-literal only).
    Returns list of (state, buffer_index)."""
    prog = port.RAW_MIP3 if mip3 else port.RAW_V1
    T = port.TOUCH
    if form == 'reg' and touched is not None:
        fast = touched >= read_size
        if NC == 'fastpath32':
            fast = touched + 32 >= read_size          # planted: bound off by 32
        if fast:
            rax = off + st.data                        # fast_add
            return [(st, rax - st.handle)]
    st = st.copy(); st.pc = list(st.pc)
    get_memory_offset(st, off)                         # 'bound'
    regs = {r: fresh(r) for r in REG64}
    regs['rbx'] = B64(0)
    out = []
    if form == 'lit':
        assert isinstance(off, int) or is_bv_value(off)
        lit = off if isinstance(off, int) else off.as_long()
        read_end = lit + read_size                     # lit_end
        cmpv = BitVecVal(read_end, 32)
        skip = UGE(st.size, cmpv)                      # lit_cmp + lit_jae
        regs_c = dict(regs); regs_c['rdi'] = B64(read_end)   # lit_mov
    else:
        regs['rax'] = off
        regs['rdi'] = regs['rax'] + read_size          # reg_lea
        skip = UGE(st.size, Extract(31, 0, regs['rdi']))     # reg_cmp + reg_jae
        regs_c = regs
    a = st.copy(); a.pc = st.pc + [skip]
    paths = [(a, dict(regs))]
    b = st.copy(); b.pc = st.pc + [Not(skip)]
    for c, s2, r2 in raw_increase(prog, BoolVal(True), b, dict(regs_c)):
        s2.pc = s2.pc + [c]
        paths.append((s2, r2))
    for s3, r3 in paths:
        if form == 'lit':
            rax = s3.data                              # lit_after
            addr = rax + lit + (8 if NC == 'litdisp' else 0)   # lit_ret
        else:
            addr = r3['rax'] + s3.data                 # reg_after / reg_ret
        if feasible(s3.pc):
            out.append((s3, addr - s3.handle))
    return out

def write_be(buf, idx, v, n=32):
    for k in range(n):
        buf = Store(buf, idx + k, Extract(8 * (n - 1 - k) + 7, 8 * (n - 1 - k), v))
    return buf
def read_be(buf, idx, n=32):
    return Concat(*[buf[idx + k] for k in range(n)])

# ----------------------------------------------------------- EVM reference
class Evm:
    def __init__(s, mem, size): s.mem = mem; s.size = size
    def expand(s, end):
        e = s.copy(); new = LShR(end + 31, 5) << 5
        e.size = If(UGT(end, s.size), new, s.size); return e
    def copy(s): return Evm(s.mem, s.size)

def evm_mstore(e, off, v):
    e = e.expand(off + 32); e.mem = write_be(e.mem, off, v); return e

# ---------------------------------------------------------- initial states
def initial(mip3, tag):
    Mi = fresh_arr('M' + tag); Se = fresh('Se' + tag)
    J = fresh_arr('J' + tag)
    P = fresh('P' + tag); cap = fresh('cap' + tag, 32); Hb = fresh('H' + tag)
    i = BitVec('i_' + tag, 64)
    pre = [Extract(4, 0, Se) == 0, ULE(Se, B64(1 << 28)),
           Extract(4, 0, P) == 0, ULE(P, B64(1 << 26)),
           Extract(4, 0, Hb) == 0,
           Extract(4, 0, cap) == 0, ULE(Extract(31, 0, Se), cap), ULE(cap, B32(1 << 30))]
    evm = Evm(Lambda([i], If(ULT(i, Se), Mi[i], BitVecVal(0, 8))), Se)
    buf = Lambda([i], If(And(UGE(i, P), ULT(i, P + Se)), Mi[i - P],
                     If(And(UGE(i, P + Se), ULT(i, P + ZX(cap))), BitVecVal(0, 8), J[i])))
    st = Monad(size=Extract(31, 0, Se), cap=cap, data=Hb + P, handle=Hb, gas=fresh('gas'),
               cost=fresh('cost'), buf=buf, pc=list(pre))
    return st, evm, P

def inv_violation(st, evm, P, jc=None):
    """Disjunction: sizes differ, or some byte < cap differs from EVM memory, or
    the parent offset moved.  jc(j) optionally restricts the byte index (used to
    split one query into region queries whose disjunction is the full query)."""
    j = fresh('j')
    byte_bad = And(ULT(j, ZX(st.cap)), st.buf[P + j] != evm.mem[j])
    if jc is not None:
        byte_bad = And(byte_bad, jc(j))
    return Or(ZX(st.size) != evm.size, (st.data - st.handle) != P, byte_bad,
              ULT(st.cap, st.size))

RESULTS = []
def feasible(pc):
    s = Solver(); s.set('timeout', 60000); s.add(*pc)
    return s.check() != unsat

def solve(name, pc, bad, expect, timeout=600000):
    reach = feasible(pc)
    s = Solver(); s.set('timeout', timeout)
    s.add(*pc); s.add(bad)
    t = time.time(); r = s.check(); dt = time.time() - t
    rec = {'check': name, 'result': str(r), 'expect': expect, 'secs': round(dt, 1), 'nc': NC,
           'path_reachable': reach}
    if r == sat:
        mdl = s.model(); rec['model'] = {str(d): str(mdl[d]) for d in list(mdl.decls())[:40]
                                          if mdl[d].sort().kind() != Z3_ARRAY_SORT}
    RESULTS.append(rec)
    print(json.dumps({k: v for k, v in rec.items() if k != 'model'}), flush=True)
    return r

# ------------------------------------------------------------------ checks
def check_delta_slot(mip3):
    """CurrencyDelta._computeSlot: mstore(0,t); mstore(0x20,c); keccak256(0,0x40)"""
    st, evm, P = initial(mip3, 'ds')
    t = fresh('t', 256); c = fresh('c', 256)
    n = 0
    for s1, i1 in touch(st, 0, 32, 'lit', mip3):
        s1.buf = write_be(s1.buf, i1, t)
        for s2, i2 in touch(s1, 0x20, 32, 'lit', mip3):
            s2.buf = write_be(s2.buf, i2, c)
            off = get_memory_offset(s2, B64(0)); size = B64(0x40)
            for s3 in expand_memory(s2, off + size, mip3):      # keccak.hpp:38
                base = s3.data - s3.handle + off                # keccak.hpp:44
                hashed = read_be(s3.buf, base, 64)
                e = evm_mstore(evm_mstore(evm, B64(0), t), B64(0x20), c).expand(B64(0x40))
                ehashed = read_be(e.mem, B64(0), 64)
                bad = Or(hashed != Concat(t, c), hashed != ehashed, inv_violation(s3, e, P))
                solve('delta_slot mip3=%s path%d' % (mip3, n), s3.pc, bad, 'unsat'); n += 1

def check_keccak_generic(mip3):
    """KECCAK256(off,size) bytes == EVM bytes, off in {0,0x20,0x40, symbolic fmp}"""
    for size in (32, 64, 68):
        for offn in (0, 0x20, 0x40, 'fmp'):
            st, evm, P = initial(mip3, 'kg')
            off = fresh('fmp') if offn == 'fmp' else B64(offn)
            pre = [UGE(off, 0x80), ULT(off, B64(1 << 28))] if offn == 'fmp' else []
            st.pc += pre
            get_memory_offset(st, off)
            for k, s3 in enumerate(expand_memory(st, off + size, mip3)):
                e = evm.expand(off + size)
                bad = Or(bytes_differ(s3.buf, s3.data - s3.handle + off, e.mem, off, size),
                         inv_violation(s3, e, P))
                solve('keccak off=%s size=%d mip3=%s path%d' % (offn, size, mip3, k),
                      s3.pc, bad, 'unsat')

def child_call(s, realloc):
    """Effect of a sub-call on the parent frame (call.cpp:172-173, types.hpp:
    358-378): child memory starts at data+size, child scribbles, return_to
    zeroes [child.data, child.data+child.size) and, if the child reallocated,
    repoints the parent."""
    s = s.copy(); s.pc = list(s.pc)
    base = s.data - s.handle + ZX(s.size)           # child region (buffer index)
    csize = fresh('csize'); scrib = fresh_arr('scrib')
    i = BitVec('ic_%d' % ctr[0], 64)
    s.pc += [Extract(4, 0, csize) == 0, ULE(csize, B64(1 << 26))]
    if not realloc:
        s.pc.append(ULE(ZX(s.size) + csize, ZX(s.cap)))
        old = s.buf
        dirty = Lambda([i], If(And(UGE(i, base), ULT(i, base + csize)), scrib[i], old[i]))
        clean = Lambda([i], If(And(UGE(i, base), ULT(i, base + csize)), BitVecVal(0, 8), dirty[i]))
        s.buf = dirty if NC == 'nochildzero' else clean
        return s
    # child reallocates: its Memory(han, dat, cap) has data=parent.data+size
    ch = Monad(size=B32(0), cap=s.cap - s.size, data=s.data + ZX(s.size), handle=s.handle,
               gas=fresh('cgas'), cost=B64(0), buf=s.buf, pc=s.pc)
    cold = fresh('cold')       # child size before realloc (written bytes)
    s.pc += [Extract(4, 0, cold) == 0, ULE(cold, ZX(ch.cap)), ULT(cold, csize),
             ULT(ZX(ch.cap), csize)]
    ch.buf = Lambda([i], If(And(UGE(i, base), ULT(i, base + cold)), scrib[i], ch.buf[i]))
    ch = increase_capacity(ch, Extract(31, 0, cold), Extract(31, 0, csize))
    ch.size = Extract(31, 0, csize)
    scrib2 = fresh_arr('scrib2')
    ch.buf = Lambda([i], If(And(UGE(i, base), ULT(i, base + csize)), scrib2[i], ch.buf[i]))
    # return_to: bzero child region, repoint parent
    if NC != 'nochildzero':
        ch.buf = Lambda([i], If(And(UGE(i, base), ULT(i, base + csize)), BitVecVal(0, 8), ch.buf[i]))
    s.buf = ch.buf
    s.data = ch.data - ZX(s.size)
    s.cap = ch.cap + s.size
    s.handle = ch.handle
    s.pc = ch.pc
    return s

def bytes_differ(A, a0, Bm, b0, n):
    q = fresh('q')
    return And(ULT(q, B64(n)), A[a0 + q] != Bm[b0 + q])

def check_mstore_mload(mip3):
    """MSTORE / MLOAD through touch_memory, both forms, from an arbitrary state
    satisfying the invariant (inductive step).  reg form: symbolic offset in
    [0x80, 2^28) covers fmp, fmp+4, fmp+36, fmp+0x20, fmp+0x40, result+0x20..;
    lit form: 0, 0x20, 0x40."""
    for form, offs in (('lit', (0, 0x20, 0x40)), ('reg', ('sym',))):
        for o in offs:
            for kind in ('mstore', 'mload'):
                st, evm, P = initial(mip3, 'ms')
                if o == 'sym':
                    off = fresh('off'); st.pc += [UGE(off, 0x80), ULT(off, B64(1 << 28))]
                else:
                    off = B64(o)
                v = fresh('v', 256)
                e = evm_mstore(evm, off, v) if kind == 'mstore' else evm.expand(off + 32)
                for k, (s1, i1) in enumerate(touch(st, o if o != 'sym' else off, 32, form, mip3)):
                    if kind == 'mstore' and '--split' in sys.argv:
                        s1.buf = write_be(s1.buf, i1, v)
                        regions = (('below', lambda j: ULT(j, off)),
                                   ('word', lambda j: And(UGE(j, off), ULT(j, off + 32))),
                                   ('above', lambda j: UGE(j, off + 32)))
                        for rn, jc in regions:
                            bad = Or(i1 != (s1.data - s1.handle) + off, inv_violation(s1, e, P, jc))
                            solve('%s %s off=%s mip3=%s path%d split=%s' % (kind, form, o, mip3, k, rn),
                                  s1.pc, bad, 'unsat')
                        continue
                    if kind == 'mstore':
                        s1.buf = write_be(s1.buf, i1, v)
                        bad = Or(i1 != (s1.data - s1.handle) + off, inv_violation(s1, e, P))
                    else:
                        bad = Or(i1 != (s1.data - s1.handle) + off,
                                 bytes_differ(s1.buf, i1, e.mem, off, 32), inv_violation(s1, e, P))
                    solve('%s %s off=%s mip3=%s path%d' % (kind, form, o, mip3, k), s1.pc, bad, 'unsat')

def check_call(mip3, realloc):
    """call.cpp:57-193 for call(gas, currency, 0, fmp, 68, 0, 32) (Currency.sol:70):
    calldata bytes == EVM bytes [fmp, fmp+68); after the sub-call (child scribbles
    in its region, optionally reallocates) and output copy of min(32, L) bytes to
    offset 0, the frame memory equals the EVM memory."""
    st, evm, P = initial(mip3, 'cl')
    fmp = fresh('fmp'); L = fresh('L'); R = fresh_arr('ret')
    st.pc += [UGE(fmp, 0x80), ULT(fmp, B64(1 << 28)), ULE(L, B64(64))]
    a_off = get_memory_offset(st, fmp); a_sz = B64(68); r_off = B64(0); r_sz = B64(32)
    end = If(UGT(a_off + a_sz, r_off + r_sz), a_off + a_sz, r_off + r_sz)
    e = evm.expand(end)
    k = BitVec('kc', 64)
    cp = If(ULT(L, B64(32)), L, B64(32))
    ee = e.copy(); em = e.mem
    ee.mem = Lambda([k], If(ULT(k, cp), R[k], em[k]))
    for n, s4 in enumerate(expand_memory(st, end, mip3)):
        bad_in = bytes_differ(s4.buf, s4.data - s4.handle + a_off, e.mem, fmp, 68)
        solve('call calldata mip3=%s path%d' % (mip3, n), s4.pc,
              Or(bad_in, inv_violation(s4, e, P)), 'unsat')
        if not realloc and n == 0 and False: pass
        s5 = child_call(s4, realloc)
        ob = s5.buf; base = s5.data - s5.handle + r_off
        s5.buf = Lambda([k], If(And(UGE(k, base), ULT(k, base + cp)), R[k - base], ob[k]))
        solve('call return mip3=%s child_realloc=%s path%d' % (mip3, realloc, n), s5.pc,
              inv_violation(s5, ee, P), 'unsat')

def check_returndatacopy(mip3):
    """data.cpp:164-191 returndatacopy(result+0x20, 0, rds) (Hooks.sol:146)"""
    st, evm, P = initial(mip3, 'rc')
    res = fresh('result'); rds = fresh('rds'); R = fresh_arr('rdata')
    st.pc += [UGE(res, 0x80), ULT(res, B64(1 << 27)), ULE(rds, B64(0x80)), rds != 0]
    dst = res + 0x20
    get_memory_offset(st, dst)
    e = evm.expand(dst + rds); em = e.mem
    k = BitVec('kr', 64)
    e.mem = Lambda([k], If(And(UGE(k, dst), ULT(k, dst + rds)), R[k - dst], em[k]))
    for n, s3 in enumerate(expand_memory(st, dst + rds, mip3)):
        ob = s3.buf; base = s3.data - s3.handle + dst
        s3.buf = Lambda([k], If(And(UGE(k, base), ULT(k, base + rds)), R[k - base], ob[k]))
        solve('returndatacopy mip3=%s path%d' % (mip3, n), s3.pc, inv_violation(s3, e, P), 'unsat')

def check_mcopy(mip3):
    """memory.hpp:55-70 mcopy -> std::memmove, overlapping and not"""
    for size in (32, 64, 68):
        for overlap in ((True,) if NC in ('memmove_fwd', 'memmove_ctl') else (True, False)):
            st, evm, P = initial(mip3, 'mc')
            dst = fresh('dst'); src = fresh('src')
            st.pc += [ULT(dst, B64(1 << 16)), ULT(src, B64(1 << 16))]
            ov = Or(And(ULT(dst, src + size), ULT(src, dst + size)))
            st.pc.append(ov if overlap else Not(ov))
            if NC in ('memmove_fwd', 'memmove_ctl'):  # small query; memmove_ctl = same domain, no fault
                st.pc += [ULT(src, B64(256)), dst == src + (1 if overlap else size)]
            sz = get_memory_offset(st, B64(size)); s_ = get_memory_offset(st, src)
            d_ = get_memory_offset(st, dst)
            mx = If(UGT(dst, src), dst, src)
            e = evm.expand(mx + size); em = e.mem
            k = BitVec('km', 64)
            e.mem = Lambda([k], If(And(UGE(k, dst), ULT(k, dst + size)), em[src + (k - dst)], em[k]))
            for j, s3 in enumerate(expand_memory(st, mx + size, mip3)):
                b = s3.data - s3.handle
                if NC == 'memmove_fwd':
                    buf = s3.buf
                    for q in range(size):       # forward byte copy (wrong on overlap)
                        buf = Store(buf, b + dst + q, buf[b + src + q])
                    s3.buf = buf
                else:
                    ob = s3.buf
                    s3.buf = Lambda([k], If(And(UGE(k, b + dst), ULT(k, b + dst + size)),
                                            ob[k - dst + src], ob[k]))
                solve('mcopy size=%d overlap=%s mip3=%s path%d' % (size, overlap, mip3, j),
                      s3.pc, inv_violation(s3, e, P), 'unsat')

def check_fastpath(mip3):
    """touched_memory_size fast path: earlier touch with rs0 >= rs guarantees
    [off, off+rs) < size later.  Also exercise rs0=1 (mstore8) then mload."""
    for rs0, rs in ((32, 32), (32, 1), (1, 1), (1, 32)):
        st, evm, P = initial(mip3, 'fp')
        off = fresh('off'); st.pc += [ULT(off, B64(1 << 28))]
        e = evm.expand(off + rs0)
        for s1, i1 in touch(st, off, rs0, 'reg', mip3):
            # arbitrary later growth (memory never shrinks)
            grow = fresh('grow', 32)
            s1 = s1.copy(); s1.pc = s1.pc + [Extract(4, 0, grow) == 0, ULE(grow, B32(1 << 20)),
                                               ULE(s1.size + grow, s1.cap)]
            s1.size = s1.size + grow
            e1 = e.copy(); e1.size = e.size + ZX(grow)
            for s2, i2 in touch(s1, off, rs, 'reg', mip3, touched=rs0):
                e2 = e1.expand(off + rs)
                bad = Or(UGT(i2 - (s2.data - s2.handle) + rs, ZX(s2.size)), ZX(s2.size) != e2.size)
                r = solve('fastpath rs0=%d rs=%d mip3=%s' % (rs0, rs, mip3), s2.pc, bad, 'unsat')

def check_bounded():
    """is_bounded_by_bits<28> (emitter.cpp:6197-6262) general/stack branches:
    jnz-not-taken iff value < 2^28, and imm32 mask sign-extension."""
    v = BitVec('v', 256)
    q = [Extract(64 * i + 63, 64 * i, v) for i in range(4)]
    mask = (ZeroExt if NC == 'maskzx' else SignExt)(32, BitVecVal(0xF0000000, 32))  # imm32 -> r64
    live = (q[0] & mask) | q[1] | q[2] | q[3]
    nonlive_a = q[3] | q[2]; nonlive_b = q[1] | (q[0] & mask); nonlive = nonlive_a | nonlive_b
    stack = q[1] | q[2] | q[3]
    for nm, z in (('live', live == 0), ('nonlive', nonlive == 0),
                  ('stack', And(stack == 0, (q[0] & mask) == 0))):
        solve('is_bounded %s' % nm, [], z != ULT(v, BitVecVal(1 << 28, 256)), 'unsat')

if __name__ == '__main__':
    which = [a for a in sys.argv[1:] if not a.startswith('--') and a != NC] or \
        ['bounded', 'delta', 'keccak', 'fastpath', 'mcopy', 'mem', 'call', 'rdc']
    which = [w for w in which if w not in ('nozero', 'fastpath32', 'memmove_fwd', 'litdisp', 'memmove_ctl', 'nochildzero', 'maskzx')]
    for mip3 in (False, True):
        if 'bounded' in which and not mip3: check_bounded()
        if 'delta' in which: check_delta_slot(mip3)
        if 'keccak' in which: check_keccak_generic(mip3)
        if 'fastpath' in which: check_fastpath(mip3)
        if 'mcopy' in which: check_mcopy(mip3)
        if 'mem' in which: check_mstore_mload(mip3)
        if 'call' in which:
            check_call(mip3, False); check_call(mip3, True)
        if 'rdc' in which: check_returndatacopy(mip3)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results',
                       'z3_%s_%s.json' % ('-'.join(which), NC))
    json.dump(RESULTS, open(out, 'w'), indent=1)
    bad = [r for r in RESULTS if r['expect'] == 'unsat' and r['result'] != 'unsat']
    print('TOTAL %d checks, %d not-unsat (expected unsat)' % (len(RESULTS), len(bad)))
