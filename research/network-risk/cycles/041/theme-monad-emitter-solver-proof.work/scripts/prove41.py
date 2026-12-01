"""Cycle 41, T1: for one compiled block, prove with z3 that the emitted x86 stream and the block's EVM bytecode leave the
same words, take the same successor and make the same storage calls, for every 256 bit value of every stack word the
block reads. Helper calls (MUL, MULMOD, DIV) are uninterpreted functions shared by both sides; SLOAD and SSTORE act on
one z3 array.

Entry and exit conventions come from the virtual stack states the cycle 31 hook logged (dump41.py): where each entry
word sits (stack cell, general register row, ymm register) and, for a fall-through that keeps the virtual stack, where
each word is left. For every other exit the words must be at rbp(entry) + 32*index and rbp and the stack size counter
at [rsp+0x30] must have moved by the block's delta.

usage: python3 -I prove41.py <dump.json> <out.json> [--fault NAME] [--timeout S] <block> [...]"""
import sys, os, json, time, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z3
import ufs as UF, x86z3 as X, evmz3 as EV

CODESIZE = 24009


def lit(h): return z3.BitVecVal(int(h, 16), 256)


class Setup:
    """Entry state of one block, shared by the x86 side and the EVM side."""
    def __init__(self, B, tag):
        self.B = B; self.tag = tag; e = B['e']
        self.lo = e['min']; self.top = e['top']
        self.words = {}; self.cells = {}; self.junk = {}; self.below = set()
        self.reginit = {}; self.yinit = {}
        have = {el['i']: el for el in e['elems']}
        for ix in range(self.lo, self.top + 1):
            w = self.word(ix); el = have.get(ix)
            placed = False
            if el is None or 'so' in el:
                so = ix if el is None else el['so'][0]
                for k in range(4): self.cells[32 * so + 8 * k] = z3.Extract(64 * k + 63, 64 * k, w)
                placed = True
            if el is not None and 'gen' in el:
                for k, r in enumerate(B['table'][el['gen']]): self.reginit[r] = z3.Extract(64 * k + 63, 64 * k, w)
                placed = True
            if el is not None and 'avx' in el: self.yinit[el['avx']] = w; placed = True
            if el is not None and 'lit' in el: raise X.Unsupported('literal in entry state')
            assert placed

    def word(self, i):
        if i not in self.words: self.words[i] = z3.BitVec('%s_s%d' % (self.tag, i) if i >= 0 else '%s_sm%d' % (self.tag, -i), 256)
        return self.words[i]

    def entry_cell(self, off):
        if off in self.cells: return self.cells[off]
        i, k = divmod(off, 32)
        if i < self.lo:
            # deeper than the block reads by its logged state: canonical position of that word
            self.below.add(i); return z3.Extract(8 * k + 63, 8 * k, self.word(i))
        if off not in self.junk: self.junk[off] = z3.BitVec('%s_junk_%s%d' % (self.tag, 'm' if off < 0 else 'p', abs(off)), 64)
        return self.junk[off]


def apply_fault(lines, fault):
    """fault: list of (old, new, occurrence or None). Returns new lines and the number of replacements."""
    n = 0; out = list(lines)
    for old, new, occ in fault:
        idx = [i for i, l in enumerate(out) if l == old]
        if occ is not None: idx = idx[occ:occ + 1]
        for i in idx: out[i] = new; n += 1
    return out, n


def extra_axioms(u):
    return getattr(u, 'axioms', [])


def prove_block(B, tag='b', timeout=600, fault=None, mode='uf', want_model=True, ufs=None):
    t0 = time.time()
    u = ufs if ufs is not None else UF.UFs(mode); S = Setup(B, tag); kind = B['kind']; e = B['e']; t = B['t']
    npop = {'JumpI': 2, 'Jump': 1}.get(kind, 0)
    lines = B['stream']; nfault = None
    if fault: lines, nfault = apply_fault(lines, fault)
    rod = {int(k, 16): v for k, v in B['rod'].items()}
    st = X.State(tag, u, rod, S.entry_cell)
    for r, v in S.reginit.items(): st.r[r] = v
    for n, v in S.yinit.items(): st.y[n] = v
    storage0 = st.storage
    # runtime::Context fields the streams read (category/vm/runtime/types.hpp at v0.16.7: env.sender 20 bytes big endian at
    # 0x3c, env.value 32 bytes big endian at 0x50, env.input_data_size uint32 at 0xa8)
    caller = z3.BitVec(tag + '_caller', 160); value = z3.BitVec(tag + '_callvalue', 256); cdsize = z3.BitVec(tag + '_calldatasize', 32)
    def ctxbyte(off):
        if 0x3c <= off < 0x50: k = off - 0x3c; return z3.Extract(159 - 8 * k, 152 - 8 * k, caller)
        if 0x50 <= off < 0x70: k = off - 0x50; return z3.Extract(255 - 8 * k, 248 - 8 * k, value)
        if 0xa8 <= off < 0xac: k = off - 0xa8; return z3.Extract(8 * k + 7, 8 * k, cdsize)
        raise X.Unsupported('context byte %#x' % off)
    st.ctxbyte = ctxbyte
    env = {'caller': z3.ZeroExt(96, caller), 'callvalue': value, 'calldatasize': z3.ZeroExt(224, cdsize), 'tstorage': st.tstorage}
    paths = X.run(lines, st)
    # reference side
    blk = EV.Block(S.word, S.top, u, storage0, env).run(bytes.fromhex(B['body']))
    dest = cond = None
    if kind in ('JumpI', 'Jump'): dest = blk.pop()
    if kind == 'JumpI': cond = blk.pop()
    live = list(range(S.lo, blk.top + 1))
    assert blk.top == t['top'] - npop, (blk.top, t['top'], npop)
    assert blk.low >= S.lo, 'bytecode reads below the logged minimum'
    ref = {ix: blk.peek(ix) for ix in live}
    res = {'block': hex(B['e']['b']), 'kind': kind, 'paths': [], 'live': live, 'faultHits': nfault, 'helpers': sorted({a[0] for a in u.apps}), 'readBelowMin': None}
    allok = True
    for s, ex in paths:
        ob = []     # (name, bool term that must hold)
        kept = False
        if ex[0] == 'block':
            if kind == 'JumpI': ob.append(('cond nonzero', cond != 0))
            ob.append(('dest', dest == z3.BitVecVal(ex[1], 256)))
        elif ex[0] == 'fall':
            if kind != 'JumpI': ob.append(('fall from a block that does not fall through', z3.BoolVal(False)))
            else: ob.append(('cond zero', cond == 0))
            kept = bool(B['keepFlag'])
        elif ex[0] == 'table':
            if kind != 'Jump': ob.append(('table exit from a JumpI', z3.BoolVal(False)))
            else: ob.append(('dest', dest == z3.ZeroExt(192, ex[1])))
        elif ex[0] == 'error':
            ob.append(('invalid destination', z3.UGE(dest, z3.BitVecVal(CODESIZE, 256)) if kind == 'Jump' else z3.BoolVal(False)))
        if ex[0] != 'error':
            if kept:
                ob.append(('rbp kept', z3.BoolVal(s.rbp_off == 0))); ob.append(('counter kept', s.ssize == s.ssize0))
                locs = {k['i']: k for k in B['kept']}
                for ix in live:
                    k = locs[ix]; l = k['loc']
                    if k['lit'] is not None: ob.append(('lit %d' % ix, ref[ix] == lit(k['lit'])))
                    if 'gen' in l:
                        row = B['tables'][-1][l['gen']]
                        ob.append(('word %d in gen %d' % (ix, l['gen']), ref[ix] == z3.Concat(*[s.r[r] for r in row[::-1]])))
                    if 'avx' in l: ob.append(('word %d in ymm%d' % (ix, l['avx']), ref[ix] == s.y[l['avx']]))
                    if 'stack' in l: ob.append(('word %d at stack %d' % (ix, l['stack']), ref[ix] == s.word_at(32 * l['stack'])))
                    if not l and k['lit'] is None: ob.append(('word %d has no location' % ix, z3.BoolVal(False)))
            else:
                ob.append(('rbp delta', z3.BoolVal(s.rbp_off == 32 * t['delta'])))
                ob.append(('counter delta', s.ssize == s.ssize0 + z3.BitVecVal(t['delta'] % (1 << 64), 64)))
                for ix in live: ob.append(('word %d' % ix, ref[ix] == s.word_at(32 * ix)))
            xs = [ev for ev in s.events]; es = blk.events
            ob.append(('event count', z3.BoolVal(len(xs) == len(es) and all(a[0] == b[0] for a, b in zip(xs, es)))))
            for a, b in zip(xs, es):
                ob.append((a[0] + ' key', a[1] == b[1])); ob.append((a[0] + ' value', a[2] == b[2]))
            wr = sorted(o for o in s.written if o < 32 * S.lo and o not in S.cells)
            ob.append(('no write below the block minimum', z3.BoolVal(not wr)))
        # one query per obligation: path conditions and commutativity instances, and the negated obligation
        rec = {'exit': [ex[0]] + ([hex(ex[1])] if ex[0] == 'block' else []), 'pathConds': len(s.path), 'obligations': [], 'result': 'unsat', 'seconds': 0,
               'gas': [str(z3.simplify(ev[3])) for ev in s.events if ev[0] == 'sstore']}
        t1 = time.time()
        for name, term in ob:
            term = z3.simplify(term)
            if z3.is_true(term): rec['obligations'].append([name, 'unsat', 0.0, 'by simplification']); continue
            sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
            for c in s.path: sol.add(c)
            for c in u.commutativity(): sol.add(c)
            for c in extra_axioms(u): sol.add(c)
            sol.add(z3.Not(term))
            t2 = time.time(); r = sol.check(); rec['obligations'].append([name, str(r), round(time.time() - t2, 2)])
            if r == z3.sat:
                allok = False; rec['result'] = 'sat'
                if want_model and 'witness' not in rec:
                    m = sol.model()
                    rec['failed'] = name
                    rec['witness'] = {str(ix): hex(m.eval(S.word(ix), model_completion=True).as_long()) for ix in sorted(S.words)}
                    rec['witnessStore'] = [[hex(m.eval(ev[1], model_completion=True).as_long()), hex(m.eval(ev[2], model_completion=True).as_long())] for ev in s.events if ev[0] == 'sload']
            elif r != z3.unsat:
                allok = False
                if rec['result'] == 'unsat': rec['result'] = 'unknown'
        rec['seconds'] = round(time.time() - t1, 2)
        # is the path reachable at all (a path that cannot be taken proves nothing)
        sol2 = z3.Solver(); sol2.set('timeout', 60000)
        for c in s.path: sol2.add(c)
        rec['reachable'] = str(sol2.check())
        res['paths'].append(rec)
    res['readBelowMin'] = sorted(S.below)
    res['verdict'] = 'unsat on every path' if allok else 'NOT PROVEN'
    res['seconds'] = round(time.time() - t0, 2)
    return res


def rm96(u, x, y):
    """The limb form of (x*y) mod 2^96 that lemma96.py proves equal to the product: with x0, x1, y0, y1 the two low 64 bit
    limbs, low 64 bits = lo64(x0*y0), next 32 bits = lo32(y0)*lo32(x1) + lo32(hi64(x0*y0)) + lo32(y1)*lo32(x0).
    The 64x64 and 32x32 products go through u.mul64 and u.mul32 (uninterpreted in a proof, real in an evaluation)."""
    x0 = z3.Extract(63, 0, x); x1 = z3.Extract(127, 64, x); y0 = z3.Extract(63, 0, y); y1 = z3.Extract(127, 64, y)
    full = u.mul64(x0, y0)
    mid = u.mul32(z3.Extract(31, 0, y0), z3.Extract(31, 0, x1)) + z3.Extract(95, 64, full) + u.mul32(z3.Extract(31, 0, y1), z3.Extract(31, 0, x0))
    return z3.ZeroExt(160, z3.Concat(mid, z3.Extract(63, 0, full)))


class UFsInline96(UF.UFs):
    """MULMOD with the literal modulus 2^96 is the limb form rm96 (lemma96.py); every other helper stays uninterpreted."""
    def __init__(self, swap=False): super().__init__('uf'); self.swap = swap; self.used96 = 0
    def mulmod(self, a, b, n):
        n2 = z3.simplify(n)
        if z3.is_bv_value(n2) and n2.as_long() == 1 << 96:
            self.used96 += 1
            return rm96(self, b, a) if self.swap else rm96(self, a, b)
        return super().mulmod(a, b, n)


FAULTS = {
    # name: (block, [(old line, new line, occurrence or None)])
    'verifier-sbb-as-sub-5810-in-sub': ('0x5810', [('sbb r13,QWORD PTR [rbp+0x8]', 'sub r13,QWORD PTR [rbp+0x8]', 1)]),
    'verifier-sbb-as-sub-5810-in-lt': ('0x5810', [('sbb r13,QWORD PTR [rbp+0x8]', 'sub r13,QWORD PTR [rbp+0x8]', 0)]),
    'adc-r13-as-add-5a34': ('0x5a34', [('adc r13,QWORD PTR [rbp-0x98]', 'add r13,QWORD PTR [rbp-0x98]', None)]),
    'adc-r14-as-add-5a34': ('0x5a34', [('adc r14,QWORD PTR [rbp-0x90]', 'add r14,QWORD PTR [rbp-0x90]', None)]),
    'adc-r15-as-add-5a34': ('0x5a34', [('adc r15,QWORD PTR [rbp-0x88]', 'add r15,QWORD PTR [rbp-0x88]', None)]),
    'cmp-swapped-5860': ('0x5860', [('cmp r12,r8', 'cmp r8,r12', None)]),
    'shift-count-off-by-one-5860': ('0x5860', [('shrd rcx,rdi,0x20', 'shrd rcx,rdi,0x21', None)]),
    'shld-count-off-by-one-5860': ('0x5860', [('shld r13,r12,0x20', 'shld r13,r12,0x1f', None)]),
    'wrong-limb-offset-load-5860': ('0x5860', [('mov rsi,QWORD PTR [rbp-0xb8]', 'mov rsi,QWORD PTR [rbp-0xb0]', None)]),
    'sbb-as-sub-high-limb-5860': ('0x5860', [('sbb rdi,r11', 'sub rdi,r11', None)]),
    'borrow-compare-limb-dropped-5810': ('0x5810', [('sbb r14,0x0', 'nop', None)]),
    'absdiff-adc-as-add-59e2': ('0x59e2', [('adc r14,r10', 'add r14,r10', None)]),
    'shrd-count-off-by-one-5881': ('0x5881', [('shrd r13,r14,0x20', 'shrd r13,r14,0x1f', None)]),
    'feegrowth-adc-as-add-2907': ('0x2907', [('adc r10,QWORD PTR [rbp+0x30]', 'add r10,QWORD PTR [rbp+0x30]', None)]),
    'slot-increment-carry-dropped-28f2': ('0x28f2', [('adc r13,0x0', 'nop', None)]),
    'shift-128-wrong-limb-28f2': ('0x28f2', [('mov r11,QWORD PTR [rbp-0xd8]', 'mov r11,QWORD PTR [rbp-0xe0]', None)]),
    'vptest-wrong-slot-2826': ('0x2826', [('vmovaps ymm0,QWORD PTR [rbp-0xe0]', 'vmovaps ymm0,QWORD PTR [rbp-0xc0]', None)]),
    'eq-jne-as-je-585b': ('0x585b', [('jne L768', 'je L768', None)]),
}


def main():
    a = sys.argv[1:]; dumpf = a.pop(0); outf = a.pop(0); fault = None; timeout = 600; inline = None
    while a and a[0].startswith('--'):
        k = a.pop(0)
        if k == '--fault': fault = a.pop(0)
        elif k == '--timeout': timeout = float(a.pop(0))
        elif k == '--inline96': inline = a.pop(0)
    D = json.load(open(dumpf)); out = json.load(open(outf)) if os.path.exists(outf) else {}
    blocks = a
    if fault and not blocks: blocks = [FAULTS[fault][0]]
    for b in blocks:
        B = D[b]
        try:
            uf = UFsInline96(swap=(inline == 'swap')) if inline and b == '0x5860' else None
            r = prove_block(B, tag='b', timeout=timeout, fault=FAULTS[fault][1] if fault else None, ufs=uf)
            if uf is not None: r['inline96'] = {'order': inline, 'mulmodSitesReplaced': uf.used96}
        except (X.Unsupported, EV.Unsupported) as ex:
            r = {'block': b, 'verdict': 'UNSUPPORTED', 'error': '%s: %s' % (type(ex).__name__, ex)}
        r['fault'] = fault; r['z3'] = z3.get_version_string(); r['timeoutSeconds'] = timeout
        out[b if not fault else fault] = r
        print(b, fault or '', r['verdict'], r.get('error', ''), [(p['exit'], p['result'], p['seconds'], p.get('failed'), p['reachable'], len(p['obligations'])) for p in r.get('paths', [])], flush=True)
        json.dump(out, open(outf, 'w'), indent=1)


if __name__ == '__main__':
    main()
