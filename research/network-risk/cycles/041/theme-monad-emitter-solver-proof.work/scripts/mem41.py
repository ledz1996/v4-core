"""Cycle 41, H2 rest. Extends the block proof of prove41.py to the five donate blocks it left UNSUPPORTED because they read
calldata, memory or the result fields of runtime::Context, or call KECCAK256 and LOG3 runtime functions:
0x2735 (CALLDATALOAD x3), 0x278e (MSTORE x2, KECCAK256 x2), 0x27a9 (MLOAD, CALLER), 0x2839 (MLOAD x2, MSTORE x2, LOG3,
CALLER), 0x288d (MLOAD, MSTORE, RETURN).

Model, written from category/vm/runtime/types.hpp and category/vm/compiler/ir/x86/emitter.cpp at tag v0.16.7
(Context: env.input_data pointer at 0x90, env.input_data_size uint32 at 0xa8, result.offset 32 bytes at 0xc0, result.size
32 bytes at 0xe0, result.status uint64 at 0x100 with Success = 0, memory.size uint32 at 0x108, memory.data pointer at
0x110):
  EVM memory and calldata are byte arrays indexed by 64 bit offsets, one array shared by both sides (same initial term).
  The x86 side reaches them only through the pointers it loads from the context; a pointer register carries its
  symbolic byte offset. KECCAK256 and LOG3 are the runtime functions sha3 (0x343f90) and log3 (0x44d3c0); KECCAK256 is
  one uninterpreted function of (memory array, offset, size) on both sides, LOG3 is an event (offset, size, three topics,
  memory array). monad_vm_runtime_increase_memory_raw_v1 (0x433410) gives memory.size a fresh value and keeps the bytes.
  A jump to a label that the block stream does not contain (the load_bounded_le handler that finish_contract emits
  after the epilogue) ends the path as 'cold' and is not compared: that arm is outside this proof.
  An Error exit must match an EVM memory access with offset >= 2^28 (Memory::offset_bits), which costs more than 2^36 gas
  in EVM memory expansion; the gas bound is outside the proof.
Helpers stay outside the proof as in prove41.py. Shares no code with pyevm.py.
usage: python3 -I mem41.py <dump.json> <out.json> [--fault NAME] [--timeout S] <block> [...]"""
import sys, os, json, time, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z3
import ufs as UF, x86z3 as X, evmz3 as EV, prove41 as P41

BV = z3.BitVecVal
A8 = z3.ArraySort(z3.BitVecSort(64), z3.BitVecSort(8))
KECCAKF = z3.Function('KECCAKF', A8, z3.BitVecSort(256), z3.BitVecSort(256), z3.BitVecSort(256))
MEMLIM = 1 << 28
RT_INCMEM, RT_SHA3, RT_LOG3, RT_LOADB = 0x433410, 0x343f90, 0x44d3c0, 0x452270


def bytes_le(arr, off, n):
    bs = [z3.Select(arr, off + BV(k, 64)) for k in range(n)]
    return bs[0] if n == 1 else z3.Concat(*bs[::-1])


def store_le(arr, off, v):
    for k in range(v.size() // 8): arr = z3.Store(arr, off + BV(k, 64), z3.Extract(8 * k + 7, 8 * k, v))
    return arr


class MState(X.State):
    def __init__(self, tag, ufs, rod, entry_cell, shared):
        super().__init__(tag, ufs, rod, entry_cell)
        self.memarr = shared['mem']; self.cdarr = shared['cd']; self.cdsize = shared['cdsize']; self.caller = shared['caller']
        self.memsize = z3.BitVec(tag + '_memsize0', 32)
        self.dptr = z3.BitVec(tag + '_memdata0', 64); self.cdptr = z3.BitVec(tag + '_cdptr0', 64)
        self.ctxw = {}

    def copy(self):
        s = X.State.copy(self)
        s.__class__ = MState
        s.memarr = self.memarr; s.cdarr = self.cdarr; s.cdsize = self.cdsize; s.caller = self.caller
        s.memsize = self.memsize; s.dptr = self.dptr; s.cdptr = self.cdptr; s.ctxw = dict(self.ctxw)
        return s

    def load(self, a, bits):
        loc = self.addr(a)
        if loc[0] == 'ctx':
            o = loc[1]
            if o == 0x108 and bits == 32: return self.memsize
            if o == 0x110 and bits == 64: return self.dptr
            if o == 0x90 and bits == 64: return self.cdptr
            if o == 0xa8 and bits == 32: return self.cdsize
            if 0x3c <= o and o + bits // 8 <= 0x50:
                bs = [z3.Extract(159 - 8 * (o + k - 0x3c), 152 - 8 * (o + k - 0x3c), self.caller) for k in range(bits // 8)]
                return bs[0] if len(bs) == 1 else z3.Concat(*bs[::-1])
            raise X.Unsupported('context read at %#x of %d bits' % (o, bits))
        if loc[0] in ('M', 'CD'):
            arr = self.memarr if loc[0] == 'M' else self.cdarr
            return bytes_le(arr, loc[1], bits // 8)
        return X.State.load(self, a, bits)

    def store(self, a, bits, v):
        loc = self.addr(a)
        if loc[0] == 'M': self.memarr = store_le(self.memarr, loc[1], v); return
        if loc[0] == 'CD': raise X.Unsupported('store to calldata')
        if loc[0] == 'ctx':
            if not 0xc0 <= loc[1] < 0x108: raise X.Unsupported('context write at %#x' % loc[1])
            self.ctxw[loc[1]] = (bits, v); return
        return X.State.store(self, a, bits, v)


def is_ctx_mem(op, disp):
    return op[0] == 'mem' and op[1]['base'] == 'rbx' and op[1]['index'] is None and op[1]['disp'] == disp and op[1]['label'] is None


def step(st, mn, ops):
    if mn == 'vpermq':
        d, s, im = ops; v = st.vec(s, 256); q = [z3.Extract(64 * k + 63, 64 * k, v) for k in range(4)]
        sel = [q[(im[1] >> (2 * i)) & 3] for i in range(4)]
        st.setvec(d[2], z3.Concat(*sel[::-1])); return
    if mn == 'vpshufb':
        d, s1, s2 = ops; a = st.vec(s1, 256); m = st.vec(s2, 256); m = z3.simplify(m)
        if not z3.is_bv_value(m): raise X.Unsupported('vpshufb with a variable mask')
        mv = m.as_long(); out = []
        for j in range(32):
            mb = (mv >> (8 * j)) & 0xff; lane = 16 * (j // 16)
            out.append(BV(0, 8) if mb & 0x80 else z3.Extract(8 * (lane + (mb & 15)) + 7, 8 * (lane + (mb & 15)), a))
        st.setvec(d[2], z3.Concat(*out[::-1])); return
    # pointers into calldata and memory
    if mn == 'mov' and len(ops) == 2 and ops[0][0] == 'reg' and ops[0][2] == 64 and (is_ctx_mem(ops[1], 0x90) or is_ctx_mem(ops[1], 0x110)):
        X.step(st, mn, ops); st.ptr[ops[0][1]] = ('CD' if ops[1][1]['disp'] == 0x90 else 'M', BV(0, 64)); return
    if mn == 'add' and ops[0][0] == 'reg' and ops[0][2] == 64 and is_ctx_mem(ops[1], 0x110):
        r = ops[0][1]
        if r in st.ptr: raise X.Unsupported('memory base added to a pointer')
        old = st.r[r]; X.step(st, mn, ops); st.ptr[r] = ('M', old); return
    if mn in ('add', 'sub') and ops[0][0] == 'reg' and ops[0][2] == 64 and ops[0][1] in st.ptr and st.ptr[ops[0][1]][0] in ('M', 'CD'):
        if ops[1][0] != 'imm': raise X.Unsupported('pointer arithmetic with a register')
        k, off = st.ptr[ops[0][1]]; X.step(st, mn, ops)
        d = BV(ops[1][1] % (1 << 64), 64); st.ptr[ops[0][1]] = (k, off + d if mn == 'add' else off - d); return
    X.step(st, mn, ops)


def clobber(st, gps=X.CALLER_SAVED, ymms=range(16)):
    for g in gps:
        st.r[g] = st.fr.bv('clob_' + g, 64); st.ptr.pop(g, None)
    for i in ymms: st.y[i] = st.fr.bv('clob_ymm%d' % i, 256)
    for k in ('cf', 'zf', 'sf', 'of'): st.f[k] = st.fr.bool('clobf_' + k)


# category/vm/runtime/context.S at v0.16.7, monad_vm_runtime_increase_memory_raw_v1: "Scratch registers: rdi, rsi, rcx,
# rdx, ymm5, ymm6, ..., ymm15. Callee save registers: rax, rsp, rbp, rbx, r8, r9, ..., r15, ymm0, ... ymm4"
INCMEM_SCRATCH = ['rdi', 'rsi', 'rcx', 'rdx']


def call(st, target):
    if target == RT_INCMEM:
        st.events.append(('incmem', z3.Extract(31, 0, st.r['rdi'])))
        st.memsize = st.fr.bv('memsize', 32); clobber(st, INCMEM_SCRATCH, range(5, 16)); return
    if target == RT_SHA3:
        if st.ptr.get('rdi') != ('ctx', 0): raise X.Unsupported('sha3 without the context in rdi')
        off = st.read_ptr('rdx'); size = st.read_ptr('rcx'); v = KECCAKF(st.memarr, off, size)
        st.events.append(('sha3', off, size, st.memarr)); st.write_ptr('rsi', v); clobber(st); return
    if target == RT_LOG3:
        if st.ptr.get('rdi') != ('ctx', 0): raise X.Unsupported('log3 without the context in rdi')
        args = [st.read_ptr(r) for r in ('rsi', 'rdx', 'rcx', 'r8', 'r9')]
        st.events.append(('log3',) + tuple(args) + (st.memarr,)); clobber(st); return
    X.call(st, target)


def run(lines, st, maxpaths=256):
    prog = [X.parse_line(l) for l in lines]
    labels = {p[1]: i for i, p in enumerate(prog) if p[0] == 'label'}
    out = []; work = [(0, st)]
    while work:
        i, s = work.pop()
        while True:
            if i >= len(prog): out.append((s, ('fall',))); break
            kind, mn, ops = prog[i]
            if kind == 'label': i += 1; continue
            if mn == 'call':
                loc = s.addr(ops[0][1])
                if loc[0] != 'rod': raise X.Unsupported('call through %r' % (loc,))
                call(s, s.rod_bits(loc[1], 64).as_long()); i += 1; continue
            if mn == 'jmp' or mn in X.COND:
                tgt = ops[0]
                if mn == 'jmp' and tgt[0] == 'reg': raise X.Unsupported('indirect jump')
                name = tgt[1]
                if re.match(r'^B[0-9a-f]+$', name): ex = ('block', int(name[1:], 16))
                elif name == 'Error': ex = ('error',)
                elif name == 'ContractEpilogue': ex = ('return',)
                elif name in labels: ex = None
                elif re.match(r'^L\d+$', name): ex = ('cold', name)
                else: raise X.Unsupported('jump target %s' % name)
                if mn == 'jmp':
                    if ex is None: i = labels[name]; continue
                    out.append((s, ex)); break
                c = z3.simplify(X.COND[mn](s.f))
                if z3.is_true(c):
                    if ex is None: i = labels[name]; continue
                    out.append((s, ex)); break
                if z3.is_false(c): i += 1; continue
                t = s.copy(); t.path.append(c); s.path.append(z3.Not(c))
                if ex is None: work.append((labels[name], t))
                else: out.append((t, ex))
                if len(out) + len(work) > maxpaths: raise X.Unsupported('too many paths')
                i += 1; continue
            step(s, mn, ops); i += 1
    return out


class MBlock(EV.Block):
    """EVM side: evmz3.Block plus MLOAD, MSTORE, CALLDATALOAD, KECCAK256, LOG3 from the execution specification."""
    def __init__(self, *a, shared=None, **k):
        super().__init__(*a, **k)
        self.mem = shared['mem']; self.cd = shared['cd']; self.cdsize256 = z3.ZeroExt(224, shared['cdsize'])
        self.memoffs = []

    def run(self, body):
        pc = 0
        while pc < len(body):
            op = body[pc]
            if 0x60 <= op <= 0x7f:
                EV.Block.run(self, body[pc:pc + 1 + op - 0x5f]); pc += 1 + op - 0x5f; continue
            pc += 1
            if op == 0x51:
                off = self.pop(); self.memoffs.append(off); idx = z3.Extract(63, 0, off)
                bs = [z3.Select(self.mem, idx + BV(k, 64)) for k in range(32)]
                self.push(z3.Concat(*bs)); continue
            if op == 0x52:
                off = self.pop(); v = self.pop(); self.memoffs.append(off); idx = z3.Extract(63, 0, off)
                for k in range(32): self.mem = z3.Store(self.mem, idx + BV(k, 64), z3.Extract(255 - 8 * k, 248 - 8 * k, v))
                continue
            if op == 0x35:
                off = self.pop(); bs = []
                for k in range(32):
                    p = off + BV(k, 256)
                    bs.append(z3.If(z3.And(z3.UGE(p, off), z3.ULT(p, self.cdsize256)), z3.Select(self.cd, z3.Extract(63, 0, p)), BV(0, 8)))
                self.push(z3.Concat(*bs)); continue
            if op == 0x20:
                off = self.pop(); size = self.pop(); self.memoffs.append(off)
                self.events.append(('sha3', off, size, self.mem)); self.push(KECCAKF(self.mem, off, size)); continue
            if op == 0xa3:
                off = self.pop(); size = self.pop(); t = [self.pop() for _ in range(3)]; self.memoffs.append(off)
                self.events.append(('log3', off, size) + tuple(t) + (self.mem,)); continue
            EV.Block.run(self, bytes([op]))
        return self


FAULTS = {
    # planted in the five blocks: each must come back sat
    'cdload-offset-plus-one-2735': ('0x2735', [('add rdi,0xa4', 'add rdi,0xa5', None)]),
    'cdload-shuffle-mask-2735': ('0x2735', [('vpermq ymm0,ymm15,0x1b', 'vpermq ymm0,ymm15,0x1e', None)]),
    'sha3-size-from-wrong-literal-278e': ('0x278e', [('lea rcx,[0x700000000]', 'lea rcx,[0x7000000c0]', None)]),
    'mstore-wrong-offset-278e': ('0x278e', [('vmovups QWORD PTR [rax+0x20],ymm0', 'vmovups QWORD PTR [rax+0x40],ymm0', None)]),
    'mload-offset-carry-dropped-27a9': ('0x27a9', [('adc r13,0x0', 'nop', 0)]),
    'caller-byte-order-27a9': ('0x27a9', [('movbe r13,QWORD PTR [rbx+0x40]', 'mov r13,QWORD PTR [rbx+0x40]', None)]),
    'log-data-offset-limb-2839': ('0x2839', [('adc r13,QWORD PTR [rbp-0x118]', 'add r13,QWORD PTR [rbp-0x118]', None)]),
    'log-topic-swapped-2839': ('0x2839', [('lea r8,[rbp-0x20]', 'lea r8,[rbp+0x0]', None)]),
    'return-size-wrong-word-288d': ('0x288d', [('vmovaps ymm0,QWORD PTR [rbp-0x120]', 'vmovaps ymm0,QWORD PTR [rbp-0x100]', None)]),
    'mem-bound-mask-288d': ('0x288d', [('and rax,0xfffffffff0000000', 'and rax,0xffffffffe0000000', None)]),
}


def prove(B, tag='m', timeout=300, fault=None):
    t0 = time.time()
    u = UF.UFs('uf'); S = P41.Setup(B, tag); kind = B['kind']; t = B['t']
    npop = {'JumpI': 2, 'Jump': 1, 'Return': 2}.get(kind, 0)
    lines = B['stream']; nfault = None
    if fault: lines, nfault = P41.apply_fault(lines, fault)
    shared = {'mem': z3.Array(tag + '_mem0', z3.BitVecSort(64), z3.BitVecSort(8)),
              'cd': z3.Array(tag + '_cd0', z3.BitVecSort(64), z3.BitVecSort(8)),
              'cdsize': z3.BitVec(tag + '_cdsize', 32), 'caller': z3.BitVec(tag + '_caller', 160)}
    rod = {int(k, 16): v for k, v in B['rod'].items()}
    st = MState(tag, u, rod, S.entry_cell, shared)
    for r, v in S.reginit.items(): st.r[r] = v
    for n, v in S.yinit.items(): st.y[n] = v
    storage0 = st.storage
    env = {'caller': z3.ZeroExt(96, shared['caller']), 'calldatasize': z3.ZeroExt(224, shared['cdsize']), 'tstorage': st.tstorage}
    paths = run(lines, st)
    blk = MBlock(S.word, S.top, u, storage0, env, shared=shared).run(bytes.fromhex(B['body']))
    dest = cond = roff = rsize = None
    if kind in ('JumpI', 'Jump'): dest = blk.pop()
    if kind == 'JumpI': cond = blk.pop()
    if kind == 'Return': roff = blk.pop(); rsize = blk.pop()
    live = list(range(S.lo, blk.top + 1))
    assert blk.top == t['top'] - npop, (blk.top, t['top'], npop)
    ref = {ix: blk.peek(ix) for ix in live}
    big = z3.Or([z3.UGE(o, BV(MEMLIM, 256)) for o in blk.memoffs]) if blk.memoffs else z3.BoolVal(False)
    res = {'block': hex(B['e']['b']), 'kind': kind, 'paths': [], 'faultHits': nfault, 'evmMemoryAccesses': len(blk.memoffs)}
    allok = True; cold = []
    for s, ex in paths:
        ob = []
        if ex[0] == 'cold':
            cold.append(ex[1])
            sol2 = z3.Solver(); sol2.set('timeout', 60000); [sol2.add(c) for c in s.path]
            res['paths'].append({'exit': list(ex), 'pathConds': len(s.path), 'result': 'not compared (cold handler outside the block)', 'reachable': str(sol2.check())})
            continue
        if ex[0] == 'error':
            inv = z3.UGE(dest, BV(P41.CODESIZE, 256)) if kind == 'Jump' else z3.BoolVal(False)
            ob.append(('EVM halts: an access at offset >= 2^28 or an invalid destination', z3.Or(big, inv)))
        else:
            if ex[0] == 'block':
                if kind == 'JumpI': ob.append(('cond nonzero', cond != 0))
                ob.append(('dest', dest == BV(ex[1], 256)))
            elif ex[0] == 'fall':
                ob.append(('cond zero', cond == 0) if kind == 'JumpI' else ('fall from a block that does not fall through', z3.BoolVal(False)))
            elif ex[0] == 'table':
                ob.append(('dest', dest == z3.ZeroExt(192, ex[1])) if kind == 'Jump' else ('table exit', z3.BoolVal(False)))
            elif ex[0] == 'return':
                if kind != 'Return': ob.append(('return from another kind', z3.BoolVal(False)))
                w = s.ctxw
                ok = all(k in w for k in (0xc0, 0xc8, 0xd0, 0xd8, 0xe0, 0x100))
                if not ok: ob.append(('result fields written', z3.BoolVal(False)))
                else:
                    ob.append(('result.offset', roff == z3.Concat(*[w[o][1] for o in (0xd8, 0xd0, 0xc8, 0xc0)])))
                    ob.append(('result.size', rsize == w[0xe0][1]))
                    ob.append(('result.status Success', w[0x100][1] == BV(0, 64)))
            if ex[0] in ('block', 'table') or (ex[0] == 'fall' and not B['keepFlag']):
                ob.append(('rbp delta', z3.BoolVal(s.rbp_off == 32 * t['delta'])))
                ob.append(('counter delta', s.ssize == s.ssize0 + BV(t['delta'] % (1 << 64), 64)))
                for ix in live: ob.append(('word %d' % ix, ref[ix] == s.word_at(32 * ix)))
            elif ex[0] == 'fall':
                ob.append(('rbp kept', z3.BoolVal(s.rbp_off == 0))); ob.append(('counter kept', s.ssize == s.ssize0))
                locs = {k['i']: k for k in B['kept']}
                for ix in live:
                    k = locs[ix]; l = k['loc']
                    if k['lit'] is not None: ob.append(('lit %d' % ix, ref[ix] == P41.lit(k['lit'])))
                    if 'gen' in l:
                        row = B['tables'][-1][l['gen']]
                        ob.append(('word %d in gen %d' % (ix, l['gen']), ref[ix] == z3.Concat(*[s.r[r] for r in row[::-1]])))
                    if 'avx' in l: ob.append(('word %d in ymm%d' % (ix, l['avx']), ref[ix] == s.y[l['avx']]))
                    if 'stack' in l: ob.append(('word %d at stack %d' % (ix, l['stack']), ref[ix] == s.word_at(32 * l['stack'])))
                    if not l and k['lit'] is None: ob.append(('word %d has no location' % ix, z3.BoolVal(False)))
            ob.append(('memory at exit', s.memarr == blk.mem))
            xs = [e for e in s.events if e[0] != 'incmem']; es = blk.events
            ob.append(('event kinds', z3.BoolVal([a[0] for a in xs] == [b[0] for b in es])))
            if [a[0] for a in xs] == [b[0] for b in es]:
                for n, (a, b) in enumerate(zip(xs, es)):
                    nb = len(b) if a[0] != 'sstore' else 3
                    for j in range(1, nb): ob.append(('%s %d field %d' % (a[0], n, j), a[j] == b[j]))
            wr = sorted(o for o in s.written if o < 32 * S.lo and o not in S.cells)
            ob.append(('no write below the block minimum', z3.BoolVal(not wr)))
        rec = {'exit': list(map(lambda v: hex(v) if isinstance(v, int) else v, ex)) if ex[0] != 'table' else ['table'], 'pathConds': len(s.path), 'obligations': [], 'result': 'unsat'}
        for name, term in ob:
            term = z3.simplify(term)
            if z3.is_true(term): rec['obligations'].append([name, 'unsat', 0.0, 'by simplification']); continue
            sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
            for c in s.path: sol.add(c)
            for c in u.commutativity(): sol.add(c)
            sol.add(z3.Not(term))
            t2 = time.time(); r = sol.check(); rec['obligations'].append([name, str(r), round(time.time() - t2, 2)])
            if r == z3.sat:
                allok = False; rec['result'] = 'sat'
                if 'failed' not in rec:
                    m = sol.model(); rec['failed'] = name
                    rec['witness'] = {str(ix): hex(m.eval(S.word(ix), model_completion=True).as_long()) for ix in sorted(S.words)}
            elif r != z3.unsat:
                allok = False
                if rec['result'] == 'unsat': rec['result'] = 'unknown'
        sol2 = z3.Solver(); sol2.set('timeout', 60000); [sol2.add(c) for c in s.path]
        rec['reachable'] = str(sol2.check())
        res['paths'].append(rec)
    res['coldArms'] = cold
    res['verdict'] = ('unsat on every compared path' + (' (cold arms not compared: %s)' % ', '.join(cold) if cold else '')) if allok else 'NOT PROVEN'
    res['seconds'] = round(time.time() - t0, 2)
    return res


def main():
    a = sys.argv[1:]; dumpf = a.pop(0); outf = a.pop(0); fault = None; timeout = 300
    while a and a[0].startswith('--'):
        k = a.pop(0)
        if k == '--fault': fault = a.pop(0)
        elif k == '--timeout': timeout = float(a.pop(0))
    D = json.load(open(dumpf)); out = json.load(open(outf)) if os.path.exists(outf) else {}
    blocks = a or ([FAULTS[fault][0]] if fault else [])
    for b in blocks:
        try:
            r = prove(D[b], timeout=timeout, fault=FAULTS[fault][1] if fault else None)
        except (X.Unsupported, EV.Unsupported) as ex:
            r = {'block': b, 'verdict': 'UNSUPPORTED', 'error': '%s: %s' % (type(ex).__name__, ex)}
        r['fault'] = fault; r['z3'] = z3.get_version_string(); r['timeoutSeconds'] = timeout
        out[(fault or b)] = r
        print(b, fault or '', r['verdict'], r.get('error', ''), [(p['exit'], p['result'], p.get('failed'), p['reachable']) for p in r.get('paths', [])], flush=True)
        json.dump(out, open(outf, 'w'), indent=1)


if __name__ == '__main__':
    main()
