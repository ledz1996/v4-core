"""Cycle 41, T2 and T3 for chains of blocks.
T2: the emitted streams of a chain run one after another on one symbolic machine state (registers, ymm, flags, stack
cells and rbp carried over exactly as the processor would carry them; nothing is reset between blocks) and are compared
with the chain's EVM bytecode run on one symbolic EVM stack. For every x86 path z3 must show that the bytecode takes
the same successors and leaves the same words, storage calls and exit. Helpers are uninterpreted on both sides; MULMOD
with the literal modulus 2^96 is the limb form rm96 on both sides (lemma96.py).
T3: the chain's bytecode against the arithmetic of the Solidity source, written here from the source lines as 256 and
512 bit terms, with each helper equal to its mathematical operation (axioms on the applications that occur).

usage: python3 -I chain41.py <dump.json> <out.json> wide|donate|donate3 [--timeout S] [--fault NAME]"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z3
import ufs as UF, x86z3 as X, evmz3 as EV, prove41 as P41

CODESIZE = 24009
M256 = (1 << 256) - 1
BV = lambda v, n=256: z3.BitVecVal(v, n)


def rodof(B): return {int(k, 16): v for k, v in B['rod'].items()}


def x86_chain(D, start, stop_at, S, u, faults=None, maxblocks=24):
    """-> list of (state, [blocks], exit, last block). Faults: {block hex: [(old, new, occ)]}."""
    B0 = D[hex(start)]
    st = X.State('c', u, rodof(B0), S.entry_cell)
    for r, v in S.reginit.items(): st.r[r] = v
    for n, v in S.yinit.items(): st.y[n] = v
    storage0 = st.storage; out = []; work = [(st, start, [start])]; hits = 0
    while work:
        s, b, seq = work.pop()
        B = D[hex(b)]; s.rod = rodof(B); lines = B['stream']
        if faults and hex(b) in faults:
            lines, n = P41.apply_fault(lines, faults[hex(b)]); hits += n
        for s2, ex in X.run(lines, s):
            nxt = None
            if ex[0] == 'block': nxt = ex[1]
            elif ex[0] == 'fall': nxt = B['next']
            elif ex[0] == 'table':
                idx = z3.simplify(ex[1])
                if z3.is_bv_value(idx): nxt = idx.as_long()
            if nxt is not None and hex(nxt) in D and nxt not in stop_at and len(seq) < maxblocks:
                if ex[0] == 'fall' and B['keepFlag'] == 0 or ex[0] != 'fall' or True:
                    work.append((s2, nxt, seq + [nxt]))
            else:
                out.append((s2, seq, ex, nxt))
    return out, storage0, hits


def evm_along(D, seq, ex, nxt_final, S, u, storage0):
    """Run the bytecode of the blocks in seq on one EVM stack. Returns (block object, obligations that the bytecode
    takes the same way as the x86 path, final dest term)."""
    blk = EV.Block(S.word, S.top, u, storage0); ob = []; dest = None
    for j, b in enumerate(seq):
        B = D[hex(b)]; blk.run(bytes.fromhex(B['body'])); kind = B['kind']
        dest = blk.pop() if kind in ('Jump', 'JumpI') else None
        cond = blk.pop() if kind == 'JumpI' else None
        last = j == len(seq) - 1
        nxt = nxt_final if last else seq[j + 1]
        how = ex[0] if last else None
        dl = z3.simplify(dest) if dest is not None else None
        if kind == 'JumpI':
            taken_target = dl.as_long() if z3.is_bv_value(dl) else None
            if (how == 'fall') or (how is None and nxt == B['next'] and taken_target != nxt):
                ob.append(('%x: bytecode falls through' % b, cond == 0))
            elif how == 'error': ob.append(('%x: error exit from a JumpI' % b, z3.BoolVal(False)))
            else:
                ob.append(('%x: bytecode jumps' % b, cond != 0)); ob.append(('%x: jump target' % b, dest == BV(nxt)))
        elif kind == 'Jump':
            if how == 'error': ob.append(('%x: invalid destination' % b, z3.UGE(dest, BV(CODESIZE))))
            elif how == 'table' and nxt is None: pass          # symbolic destination, compared by the caller
            else: ob.append(('%x: jump target' % b, dest == BV(nxt)))
        else: raise X.Unsupported('terminator %s' % kind)
    return blk, ob, dest


def check(name, hyps, term, timeout):
    term = z3.simplify(term)
    if z3.is_true(term): return [name, 'unsat', 0.0, 'by simplification'], None
    sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
    for h in hyps: sol.add(h)
    sol.add(z3.Not(term)); t = time.time(); r = sol.check()
    return [name, str(r), round(time.time() - t, 2)], (sol.model() if r == z3.sat else None)


def t2(D, start, stop_at, timeout, faults=None, inline96=True):
    u = P41.UFsInline96() if inline96 else UF.UFs('uf')
    S = P41.Setup(D[hex(start)], 'c')
    paths, storage0, hits = x86_chain(D, start, stop_at, S, u, faults)
    x86_apps = list(u.apps)
    res = {'start': hex(start), 'stopAt': [hex(x) for x in sorted(stop_at)], 'paths': [], 'faultHits': hits, 'inline96': inline96}
    allok = True
    for s, seq, ex, nxt in paths:
        nb = len(u.apps)
        blk, ob, dest = evm_along(D, seq, ex, nxt, S, u, storage0)
        evm_apps = u.apps[nb:]
        B = D[hex(seq[-1])]
        if ex[0] == 'table' and nxt is None: ob.append(('dest word', dest == z3.ZeroExt(192, ex[1])))
        if ex[0] != 'error':
            if ex[0] == 'fall' and B['keepFlag']: raise X.Unsupported('chain ends on a kept fall-through')
            top = blk.top
            ob.append(('rbp at 32*(top+1)', z3.BoolVal(s.rbp_off == 32 * (top + 1))))
            ob.append(('counter', s.ssize == s.ssize0 + BV((top - S.top) % (1 << 64), 64)))
            lowest = min([o // 32 for o in s.written if o // 32 <= top] + [blk.low, S.lo])
            for ix in range(lowest, top + 1): ob.append(('word %d' % ix, blk.peek(ix) == s.word_at(32 * ix)))
            xs = s.events; es = blk.events
            ob.append(('event count', z3.BoolVal(len(xs) == len(es) and all(a[0] == b[0] for a, b in zip(xs, es)))))
            for k, (a, b) in enumerate(zip(xs, es)):
                ob.append(('%s %d key' % (a[0], k), a[1] == b[1])); ob.append(('%s %d value' % (a[0], k), a[2] == b[2]))
        hyps = list(s.path) + u.commutativity()
        rec = {'blocks': [hex(b) for b in seq], 'exit': [ex[0]] + ([hex(ex[1])] if ex[0] == 'block' else []), 'next': hex(nxt) if nxt is not None else None,
               'pathConds': len(s.path), 'obligations': [], 'result': 'unsat', 'sstoreGas': [str(z3.simplify(ev[3])) for ev in s.events if ev[0] == 'sstore']}
        t0 = time.time()
        # auxiliary lemmas: a helper application of the bytecode has the same arguments as one of the stream. Each is
        # proven from the path conditions alone before it is used; one that is not proven is simply not used.
        rec['lemmas'] = []
        for ea in evm_apps:
            for xa in x86_apps:
                if xa[0] != ea[0] or any(z3.eq(xa[k], ea[k]) for k in (1,)) and all(z3.eq(xa[k], ea[k]) for k in range(1, len(ea))): continue
                same = z3.And(*[xa[k] == ea[k] for k in range(1, len(ea))])
                swap = z3.And(xa[1] == ea[2], xa[2] == ea[1], *[xa[k] == ea[k] for k in range(3, len(ea))])
                for nm, lem in (('same', same), ('swapped', swap)):
                    r, m = check('lemma %s args %s' % (ea[0], nm), hyps, lem, min(timeout, 90))
                    if r[1] == 'unsat': hyps = hyps + [lem]; rec['lemmas'].append([ea[0], nm, r[2]]); break
        for name, term in ob:
            r, m = check(name, hyps, term, timeout); rec['obligations'].append(r)
            print('   ', r, flush=True)
            if r[1] == 'unsat': hyps = hyps + [term]
            if r[1] == 'sat':
                rec['result'] = 'sat'; allok = False
                if 'witness' not in rec:
                    rec['failed'] = name
                    rec['witness'] = {str(ix): hex(m.eval(S.word(ix), model_completion=True).as_long()) for ix in sorted(S.words)}
            elif r[1] != 'unsat':
                allok = False
                if rec['result'] == 'unsat': rec['result'] = 'unknown'
        sol = z3.Solver(); sol.set('timeout', 60000)
        for c in s.path: sol.add(c)
        rec['reachable'] = str(sol.check()); rec['seconds'] = round(time.time() - t0, 2)
        res['paths'].append(rec)
        print('T2', rec['blocks'], rec['exit'], rec['result'], rec.get('failed'), rec['reachable'], rec['seconds'], flush=True)
    res['verdict'] = 'unsat on every path' if allok else 'NOT PROVEN'
    res['helperApplications'] = sorted({a[0] for a in u.apps}); res['mulmod96Replaced'] = getattr(u, 'used96', None)
    return res


# ---------------------------------------------------------------------------------------------------------------------
def evm_paths(D, start, stop_at, S, u, storage0, maxblocks=24):
    """Every path of the bytecode chain: (block object, [blocks], conditions, final) with final ('stop', pc),
    ('dyn', dest term)."""
    out = []
    def clone(b):
        c = EV.Block(b.entry_word, b.top, b.ufs, b.storage, b.env); c.stk = dict(b.stk); c.events = list(b.events); c.low = b.low; return c
    work = [(EV.Block(S.word, S.top, u, storage0), start, [start], [])]
    while work:
        blk, b, seq, conds = work.pop()
        B = D[hex(b)]; blk.run(bytes.fromhex(B['body'])); kind = B['kind']
        dest = z3.simplify(blk.pop()); cond = blk.pop() if kind == 'JumpI' else None
        succ = []
        if kind == 'JumpI':
            if not z3.is_bv_value(dest): raise X.Unsupported('JUMPI with a symbolic destination')
            succ.append((dest.as_long(), conds + [cond != 0], clone(blk))); succ.append((B['next'], conds + [cond == 0], blk))
        else:
            if not z3.is_bv_value(dest): out.append((blk, seq, conds, ('dyn', dest))); continue
            succ.append((dest.as_long(), conds, blk))
        for nxt, cs, bk in succ:
            if hex(nxt) in D and nxt not in stop_at and len(seq) < maxblocks: work.append((bk, nxt, seq + [nxt], cs))
            else: out.append((bk, seq, cs, ('stop', nxt)))
    return out


def math_axioms(u, pairs):
    """Each helper application equals the mathematical operation. pairs: list of (a term, b term, P) with P a 512 bit
    variable that stands for the product a*b; MUL and MULMOD of that pair are read off P. DIV is unsigned division with
    zero for a zero divisor. The reduction modulo 2^256-1 is written as a conditional subtraction of the 257 bit sum of
    the two halves (crt41.py proves that this is the remainder)."""
    ax = []
    for ap in u.apps:
        if ap[0] == 'div':
            ax.append(u.DIVF(ap[1], ap[2]) == z3.If(ap[2] == 0, BV(0), z3.UDiv(ap[1], ap[2])))
        if ap[0] not in ('mul', 'mulmod'): continue
        for a, b, Pv in pairs:
            match = z3.Or(z3.And(ap[1] == a, ap[2] == b), z3.And(ap[1] == b, ap[2] == a))
            p0 = z3.Extract(255, 0, Pv); p1 = z3.Extract(511, 256, Pv)
            if ap[0] == 'mul': ax.append(z3.Implies(match, u.MULF(ap[1], ap[2]) == p0))
            if ap[0] == 'mulmod':
                s = z3.ZeroExt(1, p0) + z3.ZeroExt(1, p1); Mx = BV(M256, 257)
                crt = z3.Extract(255, 0, z3.If(z3.UGE(s, Mx), s - Mx, s))
                ax.append(z3.Implies(z3.And(match, ap[3] == BV(M256)), u.MULMODF(ap[1], ap[2], ap[3]) == crt))
                ax.append(z3.Implies(z3.And(match, ap[3] == BV(1 << 96)), u.MULMODF(ap[1], ap[2], ap[3]) == z3.ZeroExt(160, z3.Extract(95, 0, Pv))))
    return ax


def t3_wide(D, timeout):
    """src/libraries/SqrtPriceMath.sol:234-253 with roundUp = true and FullMath.mulDiv (src/libraries/FullMath.sol:14-102)
    on the denominator 2^96. Entry words of block 0x59e2: s(-1) and s(-2) the two prices, s(-3) the liquidity."""
    start = 0x59e2; stop_at = {0x330}
    u = UF.UFs('uf'); S = P41.Setup(D[hex(start)], 'c')
    storage0 = z3.Array('c_storage0', z3.BitVecSort(256), z3.BitVecSort(256))
    paths = evm_paths(D, start, stop_at, S, u, storage0)
    m160 = BV((1 << 160) - 1); m128 = BV((1 << 128) - 1)
    pa = S.word(-1) & m160; pb = S.word(-2) & m160
    Dw = z3.If(z3.UGT(pa, pb), pa - pb, pb - pa)             # SqrtPriceMath.sol:239 absDiff of the two uint160
    Lw = S.word(-3) & m128                                   # SqrtPriceMath.sol:241 uint256(liquidity), a uint128
    Pv = z3.BitVec('P', 512)
    # P stands for liquidity * numerator. The only fact used about it is its size: (2^128-1)*(2^160-1) < 2^288.
    hyp0 = [z3.ULT(Pv, z3.BitVecVal(1 << 288, 512))]
    src = z3.Extract(255, 0, z3.LShR(Pv, 96)) + z3.If(z3.Extract(95, 0, Pv) != 0, BV(1), BV(0))   # floor(P / 2^96) + (P mod 2^96 > 0 and roundUp)
    if os.environ.get('MUTATE') == 'wide-no-rounding': src = z3.Extract(255, 0, z3.LShR(Pv, 96))
    res = {'chain': 'wide', 'paths': [], 'source': 'SqrtPriceMath.sol:239-252, FullMath.sol:14-102'}
    allok = True
    for blk, seq, conds, fin in paths:
        ax = math_axioms(u, [(Lw, Dw, Pv)])
        hyps = hyp0 + conds + ax + u.commutativity()
        rec = {'blocks': [hex(b) for b in seq], 'final': [fin[0], hex(fin[1]) if fin[0] == 'stop' else str(fin[1])[:80]], 'obligations': [], 'result': 'unsat'}
        sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
        for h in hyps: sol.add(h)
        t0 = time.time(); rec['reachable'] = str(sol.check()); ob = []
        if fin == ('stop', 0x330):
            # FullMath.sol:30 require(denominator > prod1) cannot fail for a uint128 times a uint160
            rec['claim'] = 'unreachable'
            if rec['reachable'] != 'unsat': allok = False; rec['result'] = 'reachable'
        else:
            wide = 0x5860 in seq
            ob.append(('result word', blk.peek(blk.top) == src))
            ob.append(('wide iff P >= 2^256', z3.UGE(Pv, z3.BitVecVal(1 << 256, 512)) if wide else z3.ULT(Pv, z3.BitVecVal(1 << 256, 512))))
            ob.append(('returns to the caller word s(-4)', fin[1] == S.word(-4)))
            rec['resultIndex'] = blk.top
            for name, term in ob:
                r, m = check(name, hyps, term, timeout); rec['obligations'].append(r)
                print('   ', r, flush=True)
                if r[1] != 'unsat':
                    allok = False; rec['result'] = r[1]
                    if m is not None: rec['witness'] = {'P': hex(m.eval(Pv, model_completion=True).as_long()), 's-1': hex(m.eval(S.word(-1), model_completion=True).as_long()), 's-2': hex(m.eval(S.word(-2), model_completion=True).as_long()), 's-3': hex(m.eval(S.word(-3), model_completion=True).as_long())}
        rec['seconds'] = round(time.time() - t0, 2); res['paths'].append(rec)
        print('T3', rec['blocks'], rec['final'], rec['result'], rec['reachable'], rec['seconds'], flush=True)
    res['verdict'] = 'proven' if allok else 'NOT PROVEN'
    return res


def t4_wide(D, timeout, faults=None):
    """The emitted streams of the wide chain directly against the source arithmetic (no bytecode in between): helpers and
    the inline limb products are tied to one 512 bit variable P that stands for liquidity * numerator, P < 2^288.
    With a planted fault, unsat on every path means the fault cannot be seen on any real operands (an equivalent mutant)."""
    start = 0x59e2; stop_at = {0x330}
    u = UF.UFs('uf'); S = P41.Setup(D[hex(start)], 'c')
    paths, storage0, hits = x86_chain(D, start, stop_at, S, u, faults)
    m160 = BV((1 << 160) - 1); m128 = BV((1 << 128) - 1)
    pa = S.word(-1) & m160; pb = S.word(-2) & m160
    Dw = z3.If(z3.UGT(pa, pb), pa - pb, pb - pa); Lw = S.word(-3) & m128
    Pv = z3.BitVec('P', 512)
    hyp0 = [z3.ULT(Pv, z3.BitVecVal(1 << 288, 512))]
    # lemma96.py: the limb form is the product modulo 2^96
    hyp0.append(z3.Extract(95, 0, P41.rm96(u, Lw, Dw)) == z3.Extract(95, 0, Pv)); hyp0.append(z3.Extract(95, 0, P41.rm96(u, Dw, Lw)) == z3.Extract(95, 0, Pv))
    src = z3.Extract(255, 0, z3.LShR(Pv, 96)) + z3.If(z3.Extract(95, 0, Pv) != 0, BV(1), BV(0))
    if os.environ.get('MUTATE') == 'wide-no-rounding': src = z3.Extract(255, 0, z3.LShR(Pv, 96))
    res = {'chain': 'wide', 'paths': [], 'faultHits': hits, 'source': 'SqrtPriceMath.sol:239-252, FullMath.sol:14-102', 'mutate': os.environ.get('MUTATE')}
    allok = True
    for s, seq, ex, nxt in paths:
        hyps = hyp0 + list(s.path) + math_axioms(u, [(Lw, Dw, Pv)]) + u.commutativity()
        rec = {'blocks': [hex(b) for b in seq], 'exit': [ex[0]] + ([hex(ex[1])] if ex[0] == 'block' else []), 'obligations': [], 'result': 'unsat'}
        sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
        for h in hyps: sol.add(h)
        t0 = time.time(); rec['reachable'] = str(sol.check()); ob = []
        if ex == ('block', 0x330):
            rec['claim'] = 'unreachable'
            if rec['reachable'] != 'unsat':
                allok = False; rec['result'] = 'reachable'
                if rec['reachable'] == 'sat':
                    m = sol.model(); rec['witness'] = {'P': hex(m.eval(Pv, model_completion=True).as_long())}
        elif ex[0] == 'error':
            ob.append(('return word is no code offset', z3.UGE(S.word(-4), BV(CODESIZE))))
        else:
            top = s.rbp_off // 32 - 1
            ob.append(('result word', s.word_at(32 * top) == src))
            ob.append(('wide iff P >= 2^256', z3.UGE(Pv, z3.BitVecVal(1 << 256, 512)) if 0x5860 in seq else z3.ULT(Pv, z3.BitVecVal(1 << 256, 512))))
            ob.append(('returns to the caller word s(-4)', z3.ZeroExt(192, ex[1]) == S.word(-4)))
            rec['resultIndex'] = top
        for name, term in ob:
            r, m = check(name, hyps, term, timeout); rec['obligations'].append(r)
            if r[1] != 'unsat':
                allok = False; rec['result'] = r[1]
                if m is not None and 'witness' not in rec:
                    rec['failed'] = name
                    rec['witness'] = {'P': hex(m.eval(Pv, model_completion=True).as_long()), 's-1': hex(m.eval(S.word(-1), model_completion=True).as_long()), 's-2': hex(m.eval(S.word(-2), model_completion=True).as_long()), 's-3': hex(m.eval(S.word(-3), model_completion=True).as_long())}
        rec['seconds'] = round(time.time() - t0, 2); res['paths'].append(rec)
        print('T4', rec['blocks'], rec['exit'], rec['result'], rec.get('failed'), rec['reachable'], rec['seconds'], flush=True)
    res['verdict'] = 'proven' if allok else 'NOT PROVEN'
    return res


def t3_donate(D, timeout):
    """src/libraries/Pool.sol:466-480 from block 0x27cf to the entry of 0x282c. Entry words are identified below from
    the bytecode's own storage keys: the state slot word, amount0 and amount1."""
    start = 0x27cf; stop_at = {0x282c, 0x291b, 0x30c8}
    u = UF.UFs('uf'); S = P41.Setup(D[hex(start)], 'c')
    storage0 = z3.Array('c_storage0', z3.BitVecSort(256), z3.BitVecSort(256))
    paths = evm_paths(D, start, stop_at, S, u, storage0)
    res = {'chain': 'donate', 'paths': [], 'source': 'Pool.sol:466-480, SafeCast toInt128, BalanceDelta toBalanceDelta, UnsafeMath.sol:24-28'}
    slot = S.word(DONATE_WORDS['slot']); a0 = S.word(DONATE_WORDS['amount0']); a1 = S.word(DONATE_WORDS['amount1'])
    m128 = BV((1 << 128) - 1)
    liq = z3.Select(storage0, slot + 3) & m128                       # Pool.sol:467 uint128 liquidity = state.liquidity
    # UnsafeMath.sol:26 div(mul(a, 2^128), liquidity). DIV is the helper function itself (u.DIVF): the statement is about
    # which division is done and where its result goes; that the helper divides is the stated assumption on the helper.
    def q(a): return u.DIVF(a << 128, liq)
    fits0 = z3.ULT(a0, BV(1 << 127)); fits1 = z3.ULT(a1, BV(1 << 127))
    allok = True
    for blk, seq, conds, fin in paths:
        hyps = list(conds)
        rec = {'blocks': [hex(b) for b in seq], 'final': [fin[0], hex(fin[1]) if fin[0] == 'stop' else str(fin[1])[:80]], 'obligations': [], 'result': 'unsat'}
        sol = z3.Solver(); sol.set('timeout', int(timeout * 1000))
        for h in hyps: sol.add(h)
        t0 = time.time(); rec['reachable'] = str(sol.check()); ob = []
        k1 = slot + (2 if os.environ.get('MUTATE') == 'donate-slot' else 1)
        st1 = z3.If(a0 != 0, z3.Store(storage0, k1, z3.Select(storage0, k1) + q(a0)), storage0)
        st2 = z3.If(a1 != 0, z3.Store(st1, slot + 2, z3.Select(st1, slot + 2) + q(a1)), st1)
        if fin == ('stop', 0x291b):
            ob.append(('NoLiquidityToReceiveFees iff liquidity == 0', liq == 0)); ob.append(('no storage write', z3.BoolVal(not [e for e in blk.events if e[0] == 'sstore'])))
        elif fin == ('stop', 0x30c8):
            ob.append(('SafeCast overflow iff an amount is 2^127 or more', z3.And(liq != 0, z3.Not(z3.And(fits0, fits1)))))
            ob.append(('no storage write', z3.BoolVal(not [e for e in blk.events if e[0] == 'sstore'])))
        elif fin == ('stop', 0x282c):
            ob.append(('liquidity nonzero and both amounts fit int128', z3.And(liq != 0, fits0, fits1)))
            for k in (1, 2, 3):
                ob.append(('storage word at slot+%d' % k, z3.Select(blk.storage, slot + k) == z3.Select(st2, slot + k)))
            other = z3.BitVec('otherkey', 256)
            ob.append(('no other storage word changes', z3.Implies(z3.And(other != slot + 1, other != slot + 2), z3.Select(blk.storage, other) == z3.Select(storage0, other))))
            # Pool.sol:471 delta = toBalanceDelta(-(amount0.toInt128()), -(amount1.toInt128())): high half -amount0, low half -amount1
            delta = (((BV(0) - a0) & m128) << 128) | ((BV(0) - a1) & m128)
            found = [ix for ix in range(blk.low, blk.top + 1)]
            ob.append(('the BalanceDelta word is on the stack', z3.Or(*[blk.peek(ix) == delta for ix in found])))
        else:
            ob.append(('unexpected end %r' % (fin,), z3.BoolVal(False)))
        for name, term in ob:
            r, m = check(name, hyps, term, timeout); rec['obligations'].append(r)
            if r[1] != 'unsat': allok = False; rec['result'] = r[1]
            else: hyps = hyps + [term]
        rec['seconds'] = round(time.time() - t0, 2); res['paths'].append(rec)
        print('T3', rec['blocks'], rec['final'], rec['result'], rec['reachable'], rec['seconds'], flush=True)
    # coverage: the three ends together are exhaustive because evm_paths forks on cond != 0 and cond == 0 only
    res['verdict'] = 'proven' if allok else 'NOT PROVEN'
    return res


DONATE_WORDS = {'slot': None, 'amount0': None, 'amount1': None}


def identify_donate_words(D):
    """Read from the bytecode which entry words of block 0x27cf are the state slot and the two amounts: the first SLOAD
    key is slot+3 (liquidity), the fee growth writes are at slot+1 and slot+2 and take amount0 and amount1."""
    u = UF.UFs('uf'); S = P41.Setup(D['0x27cf'], 'c')
    storage0 = z3.Array('c_storage0', z3.BitVecSort(256), z3.BitVecSort(256))
    info = {}
    for blk, seq, conds, fin in evm_paths(D, 0x27cf, {0x282c, 0x291b, 0x30c8}, S, u, storage0):
        if fin == ('stop', 0x282c) and len([e for e in blk.events if e[0] == 'sstore']) == 2:
            ev = blk.events
            info['events'] = [(e[0], str(z3.simplify(e[1]))[:120]) for e in ev]
            k0 = z3.simplify(ev[0][1] - 3)
            for i, w in S.words.items():
                if z3.eq(k0, w): DONATE_WORDS['slot'] = i
            for e in ev:
                if e[0] != 'sstore': continue
                which = 'amount0' if z3.is_true(z3.simplify(e[1] == S.word(DONATE_WORDS['slot']) + 1)) else 'amount1'
                for ap in u.apps:
                    if ap[0] == 'div':
                        for i, w in S.words.items():
                            if z3.eq(z3.simplify(ap[1]), z3.simplify(w << 128)) and z3.is_true(z3.simplify(z3.simplify(e[2] - z3.Select(storage0, e[1])) == u.DIVF(ap[1], ap[2]))): DONATE_WORDS[which] = i
    info['words'] = dict(DONATE_WORDS)
    return info


def main():
    a = sys.argv[1:]; D = json.load(open(a[0])); outf = a[1]; what = a[2]; timeout = 300; fault = None
    i = 3
    while i < len(a):
        if a[i] == '--timeout': timeout = float(a[i + 1]); i += 2
        elif a[i] == '--fault': fault = a[i + 1]; i += 2
        else: raise SystemExit('bad argument ' + a[i])
    out = json.load(open(outf)) if os.path.exists(outf) else {}
    faults = {P41.FAULTS[fault][0]: P41.FAULTS[fault][1]} if fault else None
    key = what + ('+' + fault if fault else '')
    if what == 'wide':
        r = {'T2': t2(D, 0x59e2, {0x330}, timeout, faults)}
        if not fault: r['T3'] = t3_wide(D, timeout)
    elif what == 'wide4':
        r = {'T4': t4_wide(D, timeout, faults)}
        if os.environ.get('MUTATE'): key += '+mutate-' + os.environ['MUTATE']
    elif what == 'donate3':
        r = {'T2': t2(D, 0x2907, {0x282c}, timeout, faults)}
    elif what == 'donate':
        r = {'T2': t2(D, 0x27cf, {0x282c, 0x291b, 0x30c8}, timeout, faults)}
        if not fault:
            r['identify'] = identify_donate_words(D); print(r['identify'])
            r['T3'] = t3_donate(D, timeout)
    r['z3'] = z3.get_version_string(); r['timeoutSeconds'] = timeout; r['fault'] = fault; r['mutate'] = os.environ.get('MUTATE')
    if os.environ.get('MUTATE') and what != 'wide4': key += '+mutate-' + os.environ['MUTATE']
    out[key] = r; json.dump(out, open(outf, 'w'), indent=1)
    print(key, {k: v.get('verdict') for k, v in r.items() if isinstance(v, dict) and 'verdict' in v})


if __name__ == '__main__':
    main()
