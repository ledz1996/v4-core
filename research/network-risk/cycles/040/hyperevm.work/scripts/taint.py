"""Offline taint replay over the compact traces of scripts/ctrace.js.

Source of taint: every SLOAD executed with the PoolManager as storage address. The label is the
version of the word (slot, n-th value written since deployment). Sinks: LOG topics and data in frames
that do not revert, the value operand of CALL, JUMPI conditions. SSTORE into the PoolManager creates a
new version whose parents are the labels on the stored value. No arithmetic is executed: only the
positions of values on the stack, in memory, calldata, return data and (transient) storage are tracked,
so the result does not depend on any EVM implementation of this review.

Faults can be planted with FAULT=<name> in the environment (see scripts/selftest_taint.py)."""
import sys, os, json, gzip, re
FAULT = os.environ.get('FAULT', '')
PM = '0x12d4fd9c5dedd00ab8a0bce2cf0167bbf94b6b1f'

# ---------- label sets ----------
SETS = [frozenset()]; SET_ID = {frozenset(): 0}; UMEMO = {}
def mk(fs):
    i = SET_ID.get(fs)
    if i is None:
        i = len(SETS); SETS.append(fs); SET_ID[fs] = i
    return i
def U(a, b):
    if a == b or b == 0: return a
    if a == 0: return b
    k = (a, b) if a < b else (b, a)
    r = UMEMO.get(k)
    if r is None:
        r = mk(SETS[a] | SETS[b]); UMEMO[k] = r
    return r
def Ul(xs):
    r = 0
    for x in set(xs):
        if x: r = U(r, x)
    return r

# pops, pushes for the generic rule: result label = union of popped labels
GEN = {}
for op in (0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x0a, 0x0b, 0x10, 0x11, 0x12, 0x13, 0x14, 0x16, 0x17, 0x18, 0x1a, 0x1b, 0x1c, 0x1d): GEN[op] = (2, 1)
for op in (0x08, 0x09): GEN[op] = (3, 1)
for op in (0x15, 0x19): GEN[op] = (1, 1)
CLEAN_PUSH = {0x30, 0x32, 0x33, 0x34, 0x36, 0x38, 0x3a, 0x3d, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x4a, 0x58, 0x59, 0x5a, 0x5f}
CLEAN_1_1 = {0x31, 0x3b, 0x3f, 0x40, 0x49}

class Frame:
    __slots__ = ('addr', 'stack', 'mem', 'cd', 'rd', 'ret', 'jlen', 'loglen', 'call', 'ispm')
    def __init__(self, addr, cd):
        self.addr = addr; self.stack = []; self.mem = []; self.cd = cd; self.rd = []; self.ret = []
        self.call = None; self.ispm = addr == PM

def mrange(mem, off, n):
    if n == 0: return []
    e = off + n
    if e > len(mem): mem.extend([0] * (e - len(mem)))
    return mem[off:e]
def mwrite(mem, off, vals):
    n = len(vals)
    if n == 0: return
    e = off + n
    if e > len(mem): mem.extend([0] * (e - len(mem)))
    mem[off:e] = vals

class Global:
    """Word versions of the PoolManager across all transactions."""
    def __init__(self):
        self.cur = {}        # slot -> version id
        self.ver = [None]    # id -> dict
        self.breaks = []     # chain breaks: read value differs from the last traced write
        self.keccak = {}     # preimage hex seen in PoolManager frames
    def new(self, slot, value, tx, parents, kind):
        vid = len(self.ver)
        self.ver.append({'slot': slot, 'value': value, 'tx': tx, 'parents': parents, 'origin': kind, 'log': None, 'logn': 0, 'pmlog': None,
                         'branch': 0, 'native': 0, 'reads': 0, 'readtx': set(), 'dead_tx': None, 'ext': None})
        return vid

def run_tx(G, txh, txpos, trace, receipt_logs=None):
    """Returns per-transaction info. Mutates G."""
    toks = trace.split(' ')
    frames = []; enters = []
    journal = []           # undo records
    logs = []              # (addr, labelset, pc, topic0)
    tstore = {}; ostore = {}
    info = {'steps': 0, 'pmreads': 0, 'pmwrites': 0, 'logs': 0, 'warn': []}
    pending = None         # call operands of the last CALL-like op in the current frame
    lastop = None
    f = None
    def undo(to):
        while len(journal) > to:
            k = journal.pop()
            if k[0] == 'cur':
                if k[2] is None: G.cur.pop(k[1], None)
                else: G.cur[k[1]] = k[2]
                G.ver[k[3]]['dead_tx'] = txh; G.ver[k[3]]['origin'] = 'reverted'
            elif k[0] == 't':
                if k[2] is None: tstore.pop(k[1], None)
                else: tstore[k[1]] = k[2]
            elif k[0] == 'o':
                if k[2] is None: ostore.pop(k[1], None)
                else: ostore[k[1]] = k[2]
            elif k[0] == 'sink':
                v = G.ver[k[1]]; v[k[2]] = k[3]
    i = 0; n = len(toks)
    sload_slot = None
    while i < n:
        t = toks[i]; i += 1
        c = t[0]
        if c == '@':
            d, addr = t[1:].split(':'); d = int(d)
            if d == len(frames) + 1:
                cd = []
                if frames and pending is not None:
                    par = frames[-1]
                    cd = mrange(par.mem, pending['ao'], pending['as']) if pending['as'] < (1 << 24) else []
                    cd = list(cd)
                nf = Frame(addr, cd); nf.jlen = len(journal); nf.loglen = len(logs); nf.call = pending
                frames.append(nf)
                if enters: enters[-1]['stepped'] = True
                pending = None
            elif d == len(frames):
                pass
            else:
                info['warn'].append(f'depth jump {len(frames)}->{d} at token {i}')
                while len(frames) > d: frames.pop()
            f = frames[-1]
            if f.addr != addr and lastop not in (0xf4, 0xf2): pass
            continue
        if c == '>':
            typ, to, inl = t[1:].split(':')
            enters.append({'stepped': False, 'to': to, 'type': typ, 'pending': pending, 'depth': len(frames)})
            continue
        if c == '<':
            outl, err = t[1:].split(':'); outl = int(outl); err = err == '1'
            if not enters:
                info['warn'].append('exit without enter'); continue
            e = enters.pop()
            if e['stepped']:
                ch = frames.pop()
                ret = ch.ret if lastop_ret.get(id(ch)) else []
                if len(ret) != outl:
                    ret = (ret + [0] * outl)[:outl] if ret else [0] * outl
                if err:
                    undo(ch.jlen); del logs[ch.loglen:]
                op_c = ch.call
            else:
                op_c = e['pending']
                ret = []
                if outl and op_c is not None and frames:
                    par = frames[-1]
                    lab = Ul(mrange(par.mem, op_c['ao'], op_c['as'])) if op_c['as'] < (1 << 24) else 0
                    ret = [lab] * outl
            if frames and op_c is not None:
                par = frames[-1]
                par.rd = ret
                k = min(op_c['rs'], len(ret))
                if k: mwrite(par.mem, op_c['ro'], ret[:k])
            pending = None
            f = frames[-1] if frames else None
            continue
        if c == '=':
            if sload_slot is not None:
                val = int(t[1:], 16)
                slot, lab_slot, frame_ispm = sload_slot
                sload_slot = None
                if frame_ispm:
                    if FLIP['next']: val ^= 1; FLIP['next'] = False
                    vid = G.cur.get(slot)
                    if vid is None:
                        vid = G.new(slot, val, txh, set(), 'unwritten' if val == 0 else 'unknown-writer')
                        if val != 0: G.breaks.append({'tx': txh, 'slot': hex(slot), 'read': hex(val), 'expected': 'no traced write'})
                        G.cur[slot] = vid
                    elif G.ver[vid]['value'] != val:
                        G.breaks.append({'tx': txh, 'slot': hex(slot), 'read': hex(val), 'expected': hex(G.ver[vid]['value'])})
                        vid = G.new(slot, val, txh, set(), 'unknown-writer'); G.cur[slot] = vid
                    v = G.ver[vid]; v['reads'] += 1; v['readtx'].add(txh)
                    info['pmreads'] += 1
                    f.stack[-1] = mk(frozenset([vid])) if FAULT != 'no-source' else 0
            continue
        if c == '!':
            continue
        # ---- an opcode step ----
        info['steps'] += 1
        p = t.find('(')
        if p < 0: op = int(t, 16); args = None
        else: op = int(t[:p], 16); args = t[p + 1:-1].split(',')
        st = f.stack
        lastop = op
        if 0x60 <= op <= 0x7f or op in CLEAN_PUSH: st.append(0); continue
        if 0x80 <= op <= 0x8f: st.append(st[-(op - 0x7f)]); continue
        if 0x90 <= op <= 0x9f:
            k = op - 0x8f; st[-1], st[-1 - k] = st[-1 - k], st[-1]; continue
        g = GEN.get(op)
        if g:
            if g[0] == 2:
                a = st.pop(); st[-1] = U(a, st[-1]) if FAULT != 'drop-binop' else st[-1]
            elif g[0] == 3:
                a = st.pop(); b = st.pop(); st[-1] = U(U(a, b), st[-1])
            continue
        if op == 0x50: st.pop(); continue
        if op == 0x5b or op == 0x00: continue
        if op == 0x51:
            st.pop(); off = int(args[0], 16)
            st.append(Ul(mrange(f.mem, off, 32)) if off < (1 << 24) else 0); continue
        if op == 0x52:
            st.pop(); v = st.pop(); off = int(args[0], 16)
            if off < (1 << 24): mwrite(f.mem, off, [v] * 32 if FAULT != 'drop-mstore' else [0] * 32)
            continue
        if op == 0x53:
            st.pop(); v = st.pop(); off = int(args[0], 16)
            if off < (1 << 24): mwrite(f.mem, off, [v])
            continue
        if op == 0x56: st.pop(); continue
        if op == 0x57:
            st.pop(); cnd = st.pop()
            if cnd:
                for vid in SETS[cnd]:
                    v = G.ver[vid]
                    if not v['branch']: journal.append(('sink', vid, 'branch', 0)); v['branch'] = 1
            continue
        if op == 0x54 or op == 0x5c:
            ls = st.pop(); slot = int(args[1], 16)
            if op == 0x54:
                st.append(ostore.get((f.addr, slot), 0) if not f.ispm else 0)
                sload_slot = (slot, ls, f.ispm)
            else:
                st.append(tstore.get((f.addr, slot), 0))
                sload_slot = None
            continue
        if op == 0x55 or op == 0x5d:
            st.pop(); v = st.pop(); slot = int(args[1], 16); val = int(args[2], 16)
            if op == 0x5d:
                journal.append(('t', (f.addr, slot), tstore.get((f.addr, slot)))); tstore[(f.addr, slot)] = v if FAULT != 'drop-tstore' else 0
            elif f.ispm:
                old = G.cur.get(slot)
                vid = G.new(slot, val, txh, set(SETS[v]), 'written')
                G.ver[vid]['pc'] = int(args[0])
                journal.append(('cur', slot, old, vid)); G.cur[slot] = vid
                info['pmwrites'] += 1
            else:
                journal.append(('o', (f.addr, slot), ostore.get((f.addr, slot)))); ostore[(f.addr, slot)] = v
            continue
        if op == 0x20:
            st.pop(); st.pop(); off = int(args[0], 16); ln = int(args[1], 16)
            st.append(Ul(mrange(f.mem, off, ln)) if ln < (1 << 24) and off < (1 << 24) else 0)
            if len(args) > 2 and f.ispm: G.keccak[args[2]] = 1
            continue
        if op == 0x35:
            st.pop(); off = int(args[0], 16)
            st.append(Ul(f.cd[off:off + 32]) if off < len(f.cd) else 0); continue
        if op in (0x37, 0x39, 0x3e):
            st.pop(); st.pop(); st.pop()
            dst = int(args[0], 16); src = int(args[1], 16); ln = int(args[2], 16)
            if ln and ln < (1 << 24) and dst < (1 << 24):
                if op == 0x39: vals = [0] * ln
                else:
                    buf = f.cd if op == 0x37 else f.rd
                    vals = buf[src:src + ln] if src < len(buf) else []
                    if len(vals) < ln: vals = list(vals) + [0] * (ln - len(vals))
                    if FAULT == 'drop-copy': vals = [0] * ln
                mwrite(f.mem, dst, vals)
            continue
        if op == 0x3c:
            st.pop(); st.pop(); st.pop(); st.pop()
            dst = int(args[0], 16); ln = int(args[2], 16)
            if ln and ln < (1 << 24) and dst < (1 << 24): mwrite(f.mem, dst, [0] * ln)
            continue
        if op == 0x5e:
            st.pop(); st.pop(); st.pop()
            dst = int(args[0], 16); src = int(args[1], 16); ln = int(args[2], 16)
            if ln and ln < (1 << 24): mwrite(f.mem, dst, list(mrange(f.mem, src, ln)))
            continue
        if op in CLEAN_1_1: st[-1] = 0; continue
        if 0xa0 <= op <= 0xa4:
            nt = op - 0xa0
            st.pop(); st.pop(); tl = [st.pop() for _ in range(nt)]
            off = int(args[1], 16); ln = int(args[2], 16)
            lab = Ul(list(mrange(f.mem, off, ln)) + tl) if ln < (1 << 24) else Ul(tl)
            if FAULT == 'drop-log': lab = 0
            logs.append((f.addr, lab, int(args[0]), args[3] if len(args) > 3 else ''))
            continue
        if op in (0xf1, 0xf2, 0xf4, 0xfa):
            if op in (0xf1, 0xf2):
                st.pop(); st.pop(); vl = st.pop(); st.pop(); st.pop(); st.pop(); st.pop()
                if vl and int(args[5], 16) != 0:
                    for vid in SETS[vl]:
                        v = G.ver[vid]
                        if not v['native']: journal.append(('sink', vid, 'native', 0)); v['native'] = 1
            else:
                for _ in range(6): st.pop()
            st.append(0)
            pending = {'to': int(args[0], 16), 'ao': int(args[1], 16), 'as': int(args[2], 16), 'ro': int(args[3], 16), 'rs': int(args[4], 16)}
            f.rd = []
            continue
        if op in (0xf3, 0xfd):
            st.pop(); st.pop()
            off = int(args[0], 16); ln = int(args[1], 16)
            f.ret = list(mrange(f.mem, off, ln)) if ln < (1 << 24) else []
            lastop_ret[id(f)] = True
            continue
        if op in (0xf0, 0xf5):
            for _ in range(3 if op == 0xf0 else 4): st.pop()
            st.append(0)
            pending = {'to': 0, 'ao': int(args[0], 16), 'as': int(args[1], 16), 'ro': 0, 'rs': 0}
            continue
        if op == 0xff: st.pop(); continue
        if op == 0xfe: continue
        raise RuntimeError(f'unhandled opcode {op:#x} in {txh}')
    # ---- end of transaction: commit sinks of surviving logs ----
    info['logs'] = len(logs)
    for li, (addr, lab, pc, t0) in enumerate(logs):
        if lab:
            for vid in SETS[lab]:
                v = G.ver[vid]; v['logn'] += 1
                if v['log'] is None: v['log'] = (txh, li, addr, pc)
                if addr == PM and v['pmlog'] is None: v['pmlog'] = (txh, li, pc)
                if addr != PM and v['ext'] is None: v['ext'] = (txh, li, addr)
    info['logaddrs'] = [(a, t0) for (a, _, _, t0) in logs]
    info['loglabels'] = [len(SETS[l]) for (_, l, _, _) in logs]
    return info
lastop_ret = {}
FLIP = {'next': False}
