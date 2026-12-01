"""Cycle 40 model chains. Each compiled block of a chain is emitted whole by the emit functions of the shipped gcc 15.2.0
build of monad 0.16.7 (interpreted from the package's objdump text in the cycle 27 x86 model, cycle 33 block.py machinery),
from the virtual stack states the cycle 31 hook logged; the stream must equal the listing of the clang build of the same
source for that block (term.strict). The chain then runs in the x86 model: the first block starts from the entry stack of an
opcode trace of the attacker's call, and every later block starts from the words the block before it left. The words are
carried between blocks by this script; inside a block nothing is touched. Storage runtime calls are served by a Python dict
and overwrite every caller-saved register. Per block, the successor and every exit word are compared with pyevm.py on the
block's own bytecode; per chain, the caller compares the end words with fresh40.py (no pyevm.py, no v4math.py)."""
import sys, os, json, re, random, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mload40 as ML
bm = ML.bm; term = ML.term; ra = ML.ra; g = ML.g; Stop = ML.Stop; allocdrv = ML.allocdrv; E = ML.E; helpers = ML.helpers
pyevm = ML.pyevm; CODE = ML.CODE; STATES = ML.STATES; rs = ML.rs
M = (1 << 256) - 1; M64 = (1 << 64) - 1
BLKS = sorted({s['b'] for s in STATES})
RT = {'KECCAK256': 0x343f90, 'SLOAD': 0x450670, 'SSTORE': 0x451fd0, 'TLOAD': 0x340570}
CR = {'KECCAK256': 0x351e00, 'SLOAD': 0x351f40, 'SSTORE': 0x352400, 'TLOAD': 0x351f40}
# MSTORE of a literal word and friends allocate literal elements (cycle 33 task3.py / cycle 37 blk_de6.py)
term.STOPS.discard(0x3ad360)
if 0x3ad360 not in ra['clos']: ra['clos'].append(0x3ad360)
_build = ra['build']
def _build2(*a, **k):
    m, ids, info = _build(*a, **k); m.c.externs.pop(0x3ad360, None)
    return m, ids, info
ra['build'] = _build2
bm['EMIT'].update({'SIGNEXTEND': 0x388440, 'CALLER': 0x36fe10, 'MSTORE': 0x3a9dc0, 'MLOAD': 0x3a9fa0, 'CALLDATALOAD': 0x3936a0})
bm['EMIT'].update(CR)
GASARG = 0
_orig_emit = bm['emit_site']
def emit_site(kind, st, faults, table):
    if kind not in CR: return _orig_emit(kind, st, faults, table)
    ent = CR[kind]; gas = GASARG
    if kind == 'SSTORE':
        # remaining_base_gas is an immediate of the site that the hook log does not carry; read it from the listing (as cycle 34 inl.py)
        grp = bm['site_lines'](bm['block_listing'](st['b']))
        ls = [ls_ for c_, ls_ in grp if re.match(r'^//\s+0x%x: SSTORE' % st['pc'], c_)][0]
        gas = int(re.search(r'mov rcx, (-?\d+)$', [l for l in ls if l.startswith('mov rcx')][0]).group(1))
    for _ in range(20):
        clos = term.closure_of([ent] + ra['clos'])
        g['ENTRY'][kind] = [ent] + [a for a in clos if a != ent]
        m, ids, info = ra['build'](kind, st, faults, table)
        term.Equip(m, st)
        allocdrv.TAB[:] = m.table(); m._ids, m._info, m._tabpre = ids, info, m.table()
        try:
            m.c.call(ent, [E, gas, 1, RT[kind]], maxsteps=5000000)
            return m
        except Exception as e:
            mm = re.match(r'pc ([0-9a-f]+) not in program', str(e))
            if type(e).__name__ != 'Stop' or not mm: raise
            a = int(mm.group(1), 16)
            if a in ra['clos']: raise
            ra['clos'].append(a)
    raise Stop('closure did not settle')
bm['emit_site'] = emit_site

RUN = {'store': None, 'calls': None, 'rnd': None, 'fault': None}
_oc = helpers.CallCPU.i_call
def i_call(self, o, pc, n):
    s = o[0]
    if 'PTR' in s:
        t = self.get(self.opnd(s)); R = RUN; rnd = R['rnd']
        if t == RT['SLOAD']:
            key = self.read(self.r['rdx'], 32); v = R['store'].get(key, 0)
            if R['fault'] == 'sload-key-high-limb-dropped': v = R['store'].get(key & ((1 << 192) - 1), 0)
            R['calls'].append(('sload', key, v)); self.write(self.r['rsi'], 32, v)
        elif t == RT['SSTORE']:
            key = self.read(self.r['rsi'], 32); v = self.read(self.r['rdx'], 32)
            R['calls'].append(('sstore', key, v, self.r['rcx'])); R['store'][key] = v
        else:
            return _oc(self, o, pc, n)
        for r in ('rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9', 'r10', 'r11'): self.r[r] = rnd.getrandbits(64)
        for i in range(16): self.y[i] = rnd.getrandbits(256)
        for f in ('cf', 'zf', 'sf', 'of'): setattr(self, f, rnd.getrandbits(1))
        return n
    return _oc(self, o, pc, n)
helpers.CallCPU.i_call = i_call

FAULTHITS = [0]
TEXTFAULT = [None]            # list of (old, new) replacements on the stream text of selected blocks
_st = allocdrv.seqtext
def seqtext(sq):
    tx = _st(sq)
    if TEXTFAULT[0]:
        for a, b in TEXTFAULT[0]: FAULTHITS[0] += tx.count(a); tx = tx.replace(a, b)
    return tx
allocdrv.seqtext = seqtext

def _unique_labels(seq, per):
    """Local labels are numbered from 0 at every site; make them unique over the block (as blk_de6.py)."""
    out = []; k = 0
    for si, (pc_, kd, n) in enumerate(per):
        for mn, ops in seq[k:k + n]:
            def fix(o):
                if o[0] == 'label' and o[1] >= term.NBASE: return ('label', term.NBASE + 0x100 * (si + 1) + o[1] - term.NBASE) + tuple(o[2:])
                return o
            out.append((mn, [fix(o) for o in ops]))
        k += n
    assert k == len(seq)
    return out

def prepare(b, tablefile=None):
    """Emit block b from the shipped emitter; search the entry limb table as block.py does; return the block record."""
    sts0 = [s for s in STATES if s['b'] == b]
    lst = bm['block_listing'](b); grp = bm['site_lines'](lst); cb = [l for c_, ls in grp for l in ls]
    tab0 = term.TermModel('Jump', [s for s in sts0 if s['w'] == 't'][0], {}).m.table()
    known = None
    if tablefile and os.path.exists(tablefile):
        try: known = json.load(open(tablefile)).get(hex(b))
        except Exception: known = None
        if known: tab0 = known
    def score(gl_):
        a_, b_ = term.strict(gl_), term.strict(cb)
        return sum(1 for x, y in zip(a_, b_) if x == y) - abs(len(a_) - len(b_))
    def build(tb):
        res = bm['build_block'](b, {}, tb)
        seq = _unique_labels(res[1], res[3])
        return res, seq, term.text_lines(seq), list(bm['build_block'].tables)
    res, seq, gl, tables = build(tab0); table = [list(r) for r in tab0]
    if term.strict(gl) != term.strict(cb):
        best = (score(gl), table, (res, seq, gl, tables))
        for _pass in range(2):
            for r in range(3):
                for perm in itertools.permutations(tab0[r]):
                    tb = [list(x) for x in best[1]]; tb[r] = list(perm)
                    if tb == best[1]: continue
                    try: cand = build(tb)
                    except Exception: continue
                    sc = score(cand[2])
                    if sc > best[0]: best = (sc, tb, cand)
            if term.strict(best[2][2]) == term.strict(cb): break
        table = best[1]; res, seq, gl, tables = best[2]
    sts, _seq, rod, per, tm, kind = res
    equal = term.strict(gl) == term.strict(cb)
    if tablefile and equal:
        try: d = json.load(open(tablefile)) if os.path.exists(tablefile) else {}
        except Exception: d = {}
        if d.get(hex(b)) != table:
            d[hex(b)] = table; tmp = tablefile + '.%d.tmp' % os.getpid(); json.dump(d, open(tmp, 'w')); os.replace(tmp, tablefile)
    e = [s for s in sts if s['w'] == 'e'][0]; t = [s for s in sts if s['w'] == 't'][0]
    # bind local labels the block leaves unbound (out-of-line slow paths) to a marker after the terminator
    bound = {o[0][1] for mn, o in seq if mn == 'bind'}
    unb = sorted({op[1] for mn, ops in seq if mn != 'bind' for op in ops if op[0] == 'label' and op[1] >= term.NBASE} - bound)
    for u in unb: seq.append(('bind', [('label', u)]))
    nxt = BLKS[BLKS.index(b) + 1] if BLKS.index(b) + 1 < len(BLKS) else len(CODE)
    return {'b': b, 'seq': seq, 'rod': rod, 'per': per, 'tm': tm, 'kind': kind, 'table': table, 'tables': tables, 'e': e, 't': t, 'equal': equal,
            'gccLines': len(gl), 'clangLines': len(cb), 'gl': gl, 'cb': cb, 'unbound': len(unb), 'next': nxt,
            'body': CODE[b:t['pc']] if kind != 'FallThrough' else CODE[b:nxt]}

def ref_block(P, entry, store):
    """pyevm.py on the block's own bytecode from PUSH32 entry words; returns exit words (top first) and the store after."""
    t = P['t']; lo = P['e']['min']; depth = t['top'] - lo + 1
    body = P['body']
    if body[:1] == b'\x5b': body = body[1:]
    pre = b''.join(b'\x7f' + w.to_bytes(32, 'big') for w in entry)
    post = b''
    for k in range(depth): post += b'\x61' + (32 * k).to_bytes(2, 'big') + b'\x52'
    post += b'\x61' + (32 * depth).to_bytes(2, 'big') + b'\x5f\xf3'
    w = pyevm.World({0xaa: pre + body + post})
    for k, v in store.items(): w.storage[(0xaa, k)] = v
    ok, ret = w.call(1, 0xaa, 0, b'', False, 0)
    assert ok, 'reference block run failed'
    return [int.from_bytes(ret[32 * k:32 * k + 32], 'big') for k in range(depth)], {k[1]: v for k, v in w.storage.items()}

def run_block(P, stack, rnd, store, check=True):
    """One block in the x86 model from the top words of `stack`. Returns (successor, new stack, bad list)."""
    e, t, kind, tm = P['e'], P['t'], P['kind'], P['tm']
    lo = e['min']; n_in = e['top'] - lo + 1
    assert n_in <= len(stack), 'chain stack shorter than the block reads'
    entry = list(stack[len(stack) - n_in:]) if n_in else []
    npop = {'JumpI': 2, 'Jump': 1}.get(kind, 0)
    init = []; have = {el['i'] for el in e['elems']}
    for ix in range(lo, e['top'] + 1):
        if ix not in have: init.append((entry[ix - lo], {'stack': ix}))
    for el in e['elems']:
        d = {}
        if 'so' in el: d['stack'] = el['so'][0]
        if 'gen' in el: d['gen'] = el['gen']
        if 'avx' in el: d['avx'] = el['avx']
        if 'lit' in el: raise Stop('literal in entry state')
        init.append((entry[el['i'] - lo], d))
    flags = tuple(rnd.getrandbits(1) for _ in range(4))
    store0 = dict(store)
    RUN.update(store=store, calls=[], rnd=rnd)
    allocdrv.TAB[:] = P['table']
    c, ex_, rbp, SP = term.run_stream(P['rod'], P['seq'], init, rnd, flags, 300 + rnd.randrange(50))
    nat = {'block': lambda: ('jump', ex_[1]), 'table': lambda: ('jump', ex_[1]), 'error': lambda: 'invalid', 'epilogue': lambda: 'halt', 'fall': lambda: 'fall'}[ex_[0]]()
    keep = tm.m.c.read(E + 0x3e0, 1)
    outs = {}
    live = range(lo, t['top'] - npop + 1)
    if nat == 'fall' and kind == 'JumpI' and keep:
        kept = {}
        for el in t['elems'][:len(t['elems']) - npop]:
            d = {k2: v2 for k2, v2 in tm.m.loc(tm.ids[el['id']]).items() if k2 in ('gen', 'avx', 'stack')}
            vals = set(rs['word_at'](c, d).values())
            if 'lit' in el and not vals: vals = {int(el['lit'], 16)}
            kept[el['i']] = vals
        for ix in live:
            if ix in kept:
                outs[ix] = sorted(kept[ix])[0] if len(kept[ix]) >= 1 else None
                if len(kept[ix]) != 1: outs[ix] = ('ambiguous', sorted(kept[ix]))
            else: outs[ix] = term.word(c, rbp, ix)
    elif nat in ('invalid', 'halt'):
        pass
    else:
        for ix in live: outs[ix] = term.word(c, rbp, ix)
    bad = []
    if check:
        ref, store_ref = ref_block(P, entry, store0)
        refw = {t['top'] - k: v for k, v in enumerate(ref)}
        if kind == 'JumpI': rdec = term.world_call(refw[t['top'] - 1], refw[t['top']])
        elif kind == 'Jump': rdec = term.world_call(1, refw[t['top']])
        else: rdec = 'fall'
        if nat != rdec: bad.append(('successor', repr(nat), repr(rdec)))
        for ix in outs:
            if outs[ix] != refw[ix]: bad.append(('word', ix, outs[ix] if not isinstance(outs[ix], int) else hex(outs[ix]), hex(refw[ix])))
        if nat not in ('invalid', 'halt') and not (nat == 'fall' and kind == 'JumpI' and keep):
            if c.r['rbp'] != (rbp + 32 * t['delta']) & M64: bad.append(('rbp', c.r['rbp'] - rbp, 32 * t['delta']))
        if {k: v for k, v in store.items() if v} != {k: v for k, v in store_ref.items() if v}: bad.append(('store', len(store), len(store_ref)))
    if nat == 'fall': succ = t['pc'] + 1 if kind == 'JumpI' else P['next']
    elif isinstance(nat, tuple): succ = nat[1]
    else: succ = nat
    new = list(stack[:len(stack) - n_in]) + [outs[ix] for ix in live] if outs or not list(live) else None
    return succ, new, bad

def run_chain(PB, start, stack, rnd, store, stop_at, maxblocks=64):
    """Run blocks from `start` until the successor is in stop_at (or leaves PB). Returns (path, final successor, stack, bad)."""
    b = start; path = []; allbad = []
    for _ in range(maxblocks):
        succ, stack, bad = run_block(PB[b], stack, rnd, store)
        path.append(b)
        if bad: allbad.append((hex(b), bad[:3]))
        if succ in stop_at or succ not in PB or not isinstance(succ, int): return path, succ, stack, allbad
        b = succ
    raise Stop('chain did not stop')
