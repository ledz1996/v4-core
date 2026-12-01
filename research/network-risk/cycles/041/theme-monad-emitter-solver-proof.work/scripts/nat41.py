"""Cycle 41. The translator against the processor. For each chosen block the emitted stream is assembled by the system
assembler (GNU as, Intel syntax) inside a wrapper that loads every general register, every ymm register, the flags, the
stack size counter and a window of 24 stack words from a record, runs the stream on this machine's CPU, and stores
all of them again. The same record is put into the z3 terms that x86z3.py builds for the stream (helpers as the
mathematical operations) and every register, flag, ymm register, stack cell, the counter, rbp, the exit and the storage
calls are compared. Terms that contain a value the SDM leaves undefined are skipped and counted.

Helper calls go to stubs written here in C (schoolbook 256 bit multiply, bit-serial remainder and quotient), which
then overwrite every caller-saved register, every ymm register and the flags with words from the record.

usage: python3 -I nat41.py <dump.json> <outdir> <builddir> <nruns> <seed> [--fault NAME] <block> [...]"""
import sys, os, json, re, struct, random, subprocess, time, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(100000)
import z3
import ufs as UF, x86z3 as X, zcompile as ZC, prove41 as P41

LOWW, HIGHW = 16, 8
NW = LOWW + HIGHW
GP = X.GP
M64 = (1 << 64) - 1; M256 = (1 << 256) - 1
FLAGBITS = {'cf': 0, 'zf': 6, 'sf': 7, 'of': 11}
IN_SIZE = 128 + 8 + 512 + 8 + 32 * NW + 72 + 512 + 8 + 32
OUT_SIZE = 8 + 8 + 128 + 8 + 512 + 8 + 8 + 32 * NW + 8 + 4 * 80
STUBS = {'MUL': 'stub_mul', 'MULMOD': 'stub_mulmod', 'DIV': 'stub_udiv', 'SLOAD': 'stub_sload', 'SSTORE': 'stub_sstore'}


def asm_block(name, lines, rod):
    """GNU as text for one stream."""
    out = ['.globl run_%s' % name, 'run_%s:' % name,
           'push rbx', 'push rbp', 'push r12', 'push r13', 'push r14', 'push r15', 'sub rsp, 0x58', 'mov [rsp+0x40], rdi',
           'mov rax, [rdi+648]', 'mov [rsp+0x30], rax']
    out += ['vmovdqu ymm%d, YMMWORD PTR [rdi+%d]' % (i, 136 + 32 * i) for i in range(16)]
    out += ['push QWORD PTR [rdi+128]', 'popfq']
    for i, r in enumerate(GP):
        if r in ('rsp', 'rdi', 'rbp', 'rbx'): continue
        out.append('mov %s, [rdi+%d]' % (r, 8 * i))
    out += ['mov rbx, [rdi+664]', 'mov rbp, [rdi+656]', 'mov rdi, [rdi+40]']
    targets = {}
    body = []
    i = 0
    while i < len(lines):
        l = lines[i].strip()
        if l.endswith(':'):
            body.append('%s_%s:' % (l[:-1], name)); i += 1; continue
        mn, _, rest = l.partition(' ')
        if mn == 'lea' and '[JumpTable]' in rest:
            idx = re.search(r'\[\w+\+(\w+)\*4', lines[i + 1]).group(1)
            body += ['mov QWORD PTR [rip+g_exit_dest], %s' % idx, 'mov QWORD PTR [rip+g_exit_id], 3', 'jmp done_%s' % name]
            i += 4; continue
        if mn == 'jmp' or mn in X.COND:
            t = rest.strip(); targets[t] = 1; body.append('%s %s_%s' % (mn, t, name)); i += 1; continue
        ops = [o.strip() for o in rest.split(',')] if rest.strip() else []
        hasreg32 = any(o in X.SUBREG and X.SUBREG[o][1] == 32 for o in ops)
        hasymm = any(re.match(r'^ymm\d+$', o) for o in ops)
        new = []
        for o in ops:
            m = re.match(r'^(?:(\w+) PTR )?\[(.*)\]$', o)
            if m:
                size = m.group(1); inner = m.group(2)
                a = re.match(r'^0x7([0-9a-f]{8})$', inner)
                if a: inner = 'rip+rod_%s+0x%x' % (name, int(inner, 16) - X.ROD_BASE)
                if mn == 'lea': size = None
                elif mn.startswith('v'):
                    if hasymm and mn not in ('vmovd', 'vmovq', 'vpinsrq', 'vinserti128'): size = 'YMMWORD'
                    elif mn == 'vinserti128': size = 'XMMWORD'
                elif hasreg32 and size == 'QWORD': size = 'DWORD'
                o = ('%s PTR ' % size if size else '') + '[%s]' % inner
            if re.match(r'^0x[0-9a-f]{16}$', o) and int(o, 16) >> 63: o = str(int(o, 16) - (1 << 64))
            new.append(o)
        body.append('%s %s' % (mn, ', '.join(new))); i += 1
    out += body
    out += ['mov QWORD PTR [rip+g_exit_id], 0', 'jmp done_%s' % name]
    for t in targets:
        if re.match(r'^L\d+$', t): continue
        out.append('%s_%s:' % (t, name))
        if t == 'Error': out += ['mov QWORD PTR [rip+g_exit_id], 2']
        else: out += ['mov QWORD PTR [rip+g_exit_id], 1', 'mov QWORD PTR [rip+g_exit_dest], 0x%s' % t[1:]]
        out.append('jmp done_%s' % name)
    out += ['done_%s:' % name, 'pushfq', 'pop QWORD PTR [rsp+0x48]', 'mov [rsp+0x38], rax', 'mov rax, [rsp+0x40]']
    for i, r in enumerate(GP):
        if r == 'rax': continue
        out.append('mov [rax+%d], %s' % (688 + 8 * i, r))
    out += ['mov rcx, [rsp+0x38]', 'mov [rax+688], rcx', 'mov rcx, [rsp+0x48]', 'mov [rax+816], rcx']
    out += ['vmovdqu YMMWORD PTR [rax+%d], ymm%d' % (824 + 32 * i, i) for i in range(16)]
    out += ['mov rcx, [rsp+0x30]', 'mov [rax+1336], rcx', 'mov [rax+1344], rbp', 'vzeroupper', 'add rsp, 0x58',
            'pop r15', 'pop r14', 'pop r13', 'pop r12', 'pop rbp', 'pop rbx', 'ret']
    size = (max(rod) + 1 + 63) // 64 * 64 if rod else 64
    data = ['.globl rod_%s' % name, 'rod_%s: .space %d' % (name, size)]
    return out, data, size


STUB_ASM = '''
.globl stub_mul, stub_mulmod, stub_udiv, stub_sload, stub_sstore
stub_mul: sub rsp, 8
 call c_mul
 add rsp, 8
 jmp clobber
stub_mulmod: sub rsp, 8
 call c_mulmod
 add rsp, 8
 jmp clobber
stub_udiv: sub rsp, 8
 call c_udiv
 add rsp, 8
 jmp clobber
stub_sload: sub rsp, 8
 call c_sload
 add rsp, 8
 jmp clobber
stub_sstore: sub rsp, 8
 call c_sstore
 add rsp, 8
 jmp clobber
clobber:
''' + ''.join(' vmovdqu ymm%d, YMMWORD PTR [rip+gar_ymm+%d]\n' % (i, 32 * i) for i in range(16)) + ''' push QWORD PTR [rip+gar_flags]
 popfq
''' + ''.join(' mov %s, [rip+gar_gp+%d]\n' % (r, 8 * i) for i, r in enumerate(X.CALLER_SAVED)) + ' ret\n'

C_SRC = r'''
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef unsigned long long u64; typedef unsigned __int128 u128;
struct io { u64 gp[16]; u64 flags; unsigned char ymm[16][32]; u64 ssize; u64 rbp; u64 ctx; u64 exit_id; u64 exit_dest; u64 ogp[16]; u64 oflags; unsigned char oymm[16][32]; u64 ossize; u64 orbp; };
u64 g_exit_id, g_exit_dest, gar_gp[9], gar_flags; unsigned char gar_ymm[16][32] __attribute__((aligned(32)));
u64 sload_value[4]; u64 nlog; struct { u64 kind; u64 key[4]; u64 val[4]; u64 gas; } logs[4];
u64 ov_n; u64 ov_key[4][4], ov_val[4][4];
static void mul512(u64 *p, const u64 *a, const u64 *b) { memset(p, 0, 64); for (int i = 0; i < 4; i++) { u64 c = 0; for (int j = 0; j < 4; j++) { u128 t = (u128)a[i] * b[j] + p[i + j] + c; p[i + j] = (u64)t; c = (u64)(t >> 64); } p[i + 4] = c; } }
void c_mul(u64 *out, const u64 *a, const u64 *b) { u64 p[8]; mul512(p, a, b); memcpy(out, p, 32); }
static int ge(const u64 *r, const u64 *n, int k) { for (int i = k - 1; i >= 0; i--) { u64 nv = i < 4 ? n[i] : 0; if (r[i] != nv) return r[i] > nv; } return 1; }
static void divrem(u64 *q, u64 *rem, const u64 *num, int nl, const u64 *n) {
  u64 r[5] = {0}; if (q) memset(q, 0, 8 * nl);
  for (int bit = 64 * nl - 1; bit >= 0; bit--) {
    for (int i = 4; i > 0; i--) r[i] = (r[i] << 1) | (r[i - 1] >> 63);
    r[0] = (r[0] << 1) | ((num[bit / 64] >> (bit % 64)) & 1);
    if (ge(r, n, 5)) { u64 br = 0; for (int i = 0; i < 5; i++) { u64 nv = i < 4 ? n[i] : 0; u128 t = (u128)r[i] - nv - br; r[i] = (u64)t; br = (u64)(t >> 64) & 1; } if (q) q[bit / 64] |= 1ULL << (bit % 64); }
  }
  if (rem) memcpy(rem, r, 32);
}
static int iszero(const u64 *n) { return !(n[0] | n[1] | n[2] | n[3]); }
void c_mulmod(u64 *out, const u64 *a, const u64 *b, const u64 *n) { u64 p[8], nn[4], r[4]; memcpy(nn, n, 32); mul512(p, a, b); if (iszero(nn)) { memset(out, 0, 32); return; } divrem(0, r, p, 8, nn); memcpy(out, r, 32); }
void c_udiv(u64 *out, const u64 *a, const u64 *b) { u64 aa[4], bb[4], q[4]; memcpy(aa, a, 32); memcpy(bb, b, 32); if (iszero(bb)) { memset(out, 0, 32); return; } divrem(q, 0, aa, 4, bb); memcpy(out, q, 32); }
void c_sload(void *ctx, u64 *out, const u64 *key) { u64 k[4]; memcpy(k, key, 32); const u64 *v = sload_value; for (u64 i = 0; i < ov_n; i++) if (!memcmp(ov_key[i], k, 32)) v = ov_val[i];
  if (nlog < 4) { logs[nlog].kind = 1; memcpy(logs[nlog].key, k, 32); memcpy(logs[nlog].val, v, 32); logs[nlog].gas = 0; } nlog++; memcpy(out, v, 32); }
void c_sstore(void *ctx, const u64 *key, const u64 *val, long gas) { if (ov_n < 4) { memcpy(ov_key[ov_n], key, 32); memcpy(ov_val[ov_n], val, 32); ov_n++; }
  if (nlog < 4) { logs[nlog].kind = 2; memcpy(logs[nlog].key, key, 32); memcpy(logs[nlog].val, val, 32); logs[nlog].gas = (u64)gas; } nlog++; }
extern void stub_mul(void), stub_mulmod(void), stub_udiv(void), stub_sload(void), stub_sstore(void);
%(decls)s
int main(int argc, char **argv) {
  void (*fn)(struct io *) = 0;
  %(inits)s
  if (!fn) return 2;
  FILE *fi = fopen(argv[2], "rb"), *fo = fopen(argv[3], "wb"); unsigned char rec[%(insz)d]; static unsigned char win[32 * %(nw)d] __attribute__((aligned(32)));
  static struct io io;
  while (fread(rec, 1, sizeof rec, fi) == sizeof rec) {
    unsigned char *p = rec; memcpy(io.gp, p, 128); p += 128; memcpy(&io.flags, p, 8); p += 8; memcpy(io.ymm, p, 512); p += 512; memcpy(&io.ssize, p, 8); p += 8;
    memcpy(win, p, sizeof win); p += sizeof win; memcpy(gar_gp, p, 72); p += 72; memcpy(gar_ymm, p, 512); p += 512; memcpy(&gar_flags, p, 8); p += 8; memcpy(sload_value, p, 32);
    io.rbp = (u64)(win + 32 * %(loww)d); io.ctx = 0x5a5a0000; nlog = 0; ov_n = 0; g_exit_id = 99; g_exit_dest = 0; memset(logs, 0, sizeof logs);
    fn(&io);
    u64 d = io.orbp - io.rbp;
    fwrite(&g_exit_id, 8, 1, fo); fwrite(&g_exit_dest, 8, 1, fo); fwrite(io.ogp, 128, 1, fo); fwrite(&io.oflags, 8, 1, fo); fwrite(io.oymm, 512, 1, fo); fwrite(&io.ossize, 8, 1, fo); fwrite(&d, 8, 1, fo);
    fwrite(win, sizeof win, 1, fo); fwrite(&nlog, 8, 1, fo); fwrite(logs, 80, 4, fo);
  }
  fclose(fo); return 0;
}
'''


def build(D, blocks, bdir, faults=None):
    os.makedirs(bdir, exist_ok=True)
    asm = ['.intel_syntax noprefix', '.text']; data = ['.data', '.balign 64']; decls = []; inits = []
    for b in blocks:
        name = b[2:]; B = D[b]; rod = {int(k, 16): v for k, v in B['rod'].items()}
        lines = B['stream']
        if faults and b in faults: lines, _ = P41.apply_fault(lines, faults[b])
        t, d, size = asm_block(name, lines, rod); asm += t; data += d
        decls.append('extern void run_%s(struct io *); extern unsigned char rod_%s[%d];' % (name, name, size))
        ini = 'if (!strcmp(argv[1], "%s")) { fn = run_%s; static const unsigned char r[%d] = {%s}; memcpy(rod_%s, r, %d);' % (b, name, size, ','.join(str(rod.get(k, 0)) for k in range(size)), name, size)
        for k in sorted(rod):
            if k % 8 == 0 and all((k + j) in rod for j in range(8)):
                v = sum(rod[k + j] << (8 * j) for j in range(8))
                if v in X.HELPERS: ini += ' { void *s = (void *)%s; memcpy(rod_%s + %d, &s, 8); }' % (STUBS[X.HELPERS[v]], name, k)
        inits.append(ini + ' }')
    open(os.path.join(bdir, 'streams.S'), 'w').write('\n'.join(asm) + '\n' + STUB_ASM + '\n'.join(data) + '\n.section .note.GNU-stack,"",@progbits\n')
    open(os.path.join(bdir, 'drv.c'), 'w').write(C_SRC.replace('%(decls)s', '\n'.join(decls)).replace('%(inits)s', '\n  '.join(inits)).replace('%(insz)d', str(IN_SIZE)).replace('%(nw)d', str(NW)).replace('%(loww)d', str(LOWW)))
    exe = os.path.join(bdir, 'nat41')
    r = subprocess.run(['gcc', '-O1', '-no-pie', '-o', exe, os.path.join(bdir, 'drv.c'), os.path.join(bdir, 'streams.S')], capture_output=True, text=True)
    if r.returncode: raise SystemExit('build failed:\n' + r.stderr[:3000])
    return exe


def limbs(w): return [(w >> (64 * k)) & M64 for k in range(4)]


PAT = [0, 1, 2, (1 << 32) - 1, 1 << 32, (1 << 63), M64, M64 - 1]
def patword(rnd):
    return sum(rnd.choice(PAT + [rnd.getrandbits(64)]) << (64 * k) for k in range(4))
def inv_odd(x, bits):
    return pow(x, -1, 1 << bits)


def directed(b, i, rnd):
    """-> ({stack index: word}, class name, sload value or None) for run i of block b. Class 'random' leaves the window random."""
    r = i % 16
    if r == 0: return {}, 'random', None
    if r == 1: return {k: patword(rnd) for k in range(-LOWW, HIGHW)}, 'limb-patterns', patword(rnd)
    if b == '0x5810':
        if r in (2, 3):
            return {-1: rnd.getrandbits(128), -2: rnd.getrandbits(160)}, 'uint128-times-uint160', None
        if r in (4, 5, 6, 7, 8, 9, 10):
            # product whose low k limbs are all ones (minus a small number): the sum p0 + p1 then carries through k limbs,
            # and the three sbb chains of the block (LT, SUB, SUB) take every borrow between limbs
            k = [1, 2, 3, 4, 1, 2, 3][r - 4]; bits = 64 * k
            bw = rnd.getrandbits(rnd.choice([96, 128, 160])) | 1
            small = rnd.choice([0, 0, 1, rnd.getrandbits(20)])
            a = ((((1 << bits) - 1 - small) % (1 << bits)) * inv_odd(bw % (1 << bits), bits)) % (1 << bits)
            if r >= 8: a |= rnd.getrandbits(256 - bits) << bits if bits < 256 else 0
            return {-1: a, -2: bw}, 'low-%d-limbs-of-product-all-ones' % k, None
        if r in (11, 12):
            # prod1 at the edge of the 2^96 comparison: a = 2^255, b = 2*p1 (+1)
            p1 = (1 << 96) + rnd.choice([-2, -1, 0, 1, 2]) if r == 11 else rnd.choice([1 << 128, (1 << 128) - 1, 1 << 192, (1 << 160) + 5, (1 << 96) - 1 + (1 << 64)])
            return {-1: 1 << 255, -2: 2 * p1 + rnd.choice([0, 1])}, 'prod1-at-2^96-edge' if r == 11 else 'prod1-high-limbs', None
        if r == 13: return {-1: rnd.choice([0, 1, M256, M256 - 1]), -2: rnd.choice([0, 1, M256, M256 - 1, rnd.getrandbits(256)])}, 'edges', None
        return {-1: rnd.getrandbits(rnd.choice([64, 127, 128])), -2: rnd.getrandbits(rnd.choice([64, 128, 129, 160]))}, 'narrow-or-wide', None
    if b == '0x5860':
        a = rnd.getrandbits(rnd.choice([128, 256])); bb = rnd.getrandbits(rnd.choice([160, 256]))
        rem = (a * bb) % (1 << 96)
        w = {-3: a, -4: bb}
        if r in (2, 3, 4, 5):
            # prod0 around the remainder: the cmp/sbb chain of GT and the sub/sbb chain of prod0 - remainder borrow or not
            hi = [0, 1 << 96, (1 << 128) | (1 << 96), rnd.getrandbits(160) << 96][r - 2]
            w[-6] = (hi + rem + rnd.choice([-2, -1, 0, 1, 2])) % (1 << 256)
            w[-5] = rnd.choice([0, 1, 2, 1 << 64, (1 << 64) - 1, (1 << 96) - 1, rnd.getrandbits(32), rnd.getrandbits(96)])
            return w, 'prod0-near-remainder-high-part-%d' % (r - 2), None
        if r in (6, 7):
            w[-6] = rnd.choice([0, 1, rem >> 64 << 64, rem & M64, (rem & ~M64) | ((rem - 1) & M64)]); w[-5] = rnd.choice([0, 1, 1 << 64, 1 << 128, 1 << 192, M256])
            return w, 'prod1-borrow-through-limbs', None
        if r in (8, 9):
            w[-6] = patword(rnd); w[-5] = patword(rnd); w[-3] = patword(rnd); w[-4] = patword(rnd)
            return w, 'limb-patterns-operands', None
        if r == 10:
            # inline MULMOD: high half of a0*b0 with low 32 bits all ones
            y0 = rnd.getrandbits(64) | 1; tgt = (rnd.getrandbits(32) << 96) | (0xffffffff << 64) | rnd.getrandbits(64); x0 = min(tgt // y0, M64)
            w[-3] = x0 | (rnd.getrandbits(64) << 64); w[-4] = y0 | (rnd.getrandbits(96) << 64); w[-6] = rnd.getrandbits(256); w[-5] = rnd.getrandbits(32)
            return w, 'mulmod-carry-into-high-32', None
        if r == 11:
            w[-7] = rnd.choice([0, 0x5a34, 24008, 24009, 24010, 1 << 64, 1 << 128, 1 << 192, M256, rnd.getrandbits(14)])
            return w, 'return-address-edges', None
        w[-6] = rnd.getrandbits(256); w[-5] = rnd.getrandbits(rnd.choice([1, 32, 33, 96]))
        return w, 'chain-shaped', None
    if b == '0x5a34':
        w = {-5: rnd.getrandbits(rnd.choice([128, 256])), -2: rnd.getrandbits(rnd.choice([160, 256])), -3: rnd.choice([1 << 96, 1 << 96, 0, 1, rnd.getrandbits(256), M256])}
        w[-4] = rnd.choice([1, 1, 0, 2, 3, M256, 1 << 64])
        if r in (2, 3, 4, 5, 6, 7):
            # the add of the rounding bit carries through k limbs
            k = [1, 2, 3, 4, 1, 2][r - 2]; w[-1] = ((1 << (64 * k)) - 1) | ((rnd.getrandbits(256 - 64 * k) << (64 * k)) if k < 4 and r >= 6 else 0)
            if r % 2 == 0: w[-3] = 1 << 96; w[-4] = 1
            return w, 'quotient-low-%d-limbs-all-ones' % k, None
        if r == 8:
            w[-5] = (rnd.getrandbits(64) << 96); w[-1] = M64; return w, 'remainder-zero', None
        if r == 9:
            w[-6] = rnd.choice([0, 0x5079, 24008, 24009, 1 << 64, 1 << 128, 1 << 192, M256]); return w, 'return-address-edges', None
        w[-1] = rnd.getrandbits(rnd.choice([64, 192, 256]))
        return w, 'chain-shaped', None
    if b in ('0x2907', '0x28f2'):
        am = -8 if b == '0x2907' else -7
        L = rnd.choice([1, 2, 3, (1 << 127), (1 << 128) - 1, rnd.getrandbits(128) or 1, rnd.getrandbits(64) or 1, 0, rnd.getrandbits(256)])
        a = rnd.choice([1, 2, (1 << 127) - 1, 1 << 64, rnd.getrandbits(127), rnd.getrandbits(256), 0])
        w = {am: a, -2: L, -1: rnd.getrandbits(256)}
        q = (((a << 128) & M256) // L) if L else 0
        if r in (2, 3, 4, 5):
            k = r - 1; w[-1] = ((1 << (64 * k)) - 1 - rnd.choice([0, 1])) | ((rnd.getrandbits(256 - 64 * k) << (64 * k)) if k < 4 else 0)
            return w, 'slot-increment-carries-%d-limbs' % k, rnd.getrandbits(256)
        if r in (6, 7, 8, 9, 10):
            # old fee growth + quotient carries through k limbs, and wraps at 2^256
            k = [1, 2, 3, 4, 4][r - 6]; m = (1 << (64 * k))
            old = ((m - (q % m) - rnd.choice([0, 1, 0])) % m) | ((rnd.getrandbits(256 - 64 * k) << (64 * k)) if k < 4 else 0)
            if r == 10: old = (M256 - q + rnd.choice([0, 1, 2])) & M256
            return w, 'feegrowth-add-carries-%d-limbs' % k if r < 10 else 'feegrowth-wraps-2^256', old
        if r == 11: w[-2] = rnd.choice([0, 1, M256]); return w, 'divisor-edges', rnd.getrandbits(256)
        return w, 'source-shaped', rnd.getrandbits(256)
    if b == '0x59e2':
        pa = rnd.getrandbits(160); k = rnd.choice([0, 1, 2]); d = rnd.choice([0, 1, 2, rnd.getrandbits(32), rnd.getrandbits(64)])
        if r in (2, 3, 4, 5):
            # the two prices differ by a small amount around a limb boundary: sub/sbb borrows and add/adc carries of absDiff
            base = (rnd.getrandbits(160) >> (64 * (k + 1)) << (64 * (k + 1))) | [(1 << (64 * (k + 1))) - 1, 0, 1 << (64 * k), (1 << (64 * k)) - 1][r - 2] if True else 0
            base &= (1 << 160) - 1
            pb = (base + rnd.choice([-1, 1]) * d) % (1 << 160)
            w = {-1: base | (rnd.getrandbits(96) << 160 if i % 3 == 0 else 0), -2: pb | (rnd.getrandbits(96) << 160 if i % 5 == 0 else 0), -3: rnd.getrandbits(256)}
            return w, 'prices-at-limb-boundary', None
        if r == 6: return {-1: pa, -2: pa, -3: rnd.getrandbits(128)}, 'equal-prices', None
        if r == 7: return {-1: rnd.choice([0, (1 << 160) - 1, M256]), -2: rnd.choice([0, (1 << 160) - 1, M256, 1]), -3: rnd.choice([0, M256, (1 << 128) - 1, 1 << 128])}, 'extremes', None
        return {-1: rnd.getrandbits(160), -2: rnd.getrandbits(160), -3: rnd.getrandbits(128)}, 'source-shaped', None
    return {}, 'random', None


def gen_records(b, n, seed, first=None):
    rnd = random.Random(seed); recs = []; meta = []
    for i in range(n):
        ws, cls, sv = directed(b, i, rnd)
        ra = {'0x5860': -7, '0x5a34': -6, '0x5881': -5}.get(b)
        if ra is not None and ra not in ws and cls != 'random': ws[ra] = rnd.choice([0x5a34, 0x5079, rnd.randrange(24009)])
        gp = [rnd.getrandbits(64) for _ in range(16)]
        flags = 0x202 | sum(rnd.getrandbits(1) << bit for bit in (0, 2, 4, 6, 7, 11))
        ymm = [rnd.getrandbits(256) for _ in range(16)]
        ssize = rnd.randrange(0, 1024)
        win = [rnd.getrandbits(256) for _ in range(NW)]
        for ix, w in ws.items(): win[ix + LOWW] = w & M256
        ggp = [rnd.getrandbits(64) for _ in range(9)]; gymm = [rnd.getrandbits(256) for _ in range(16)]
        gfl = 0x202 | sum(rnd.getrandbits(1) << bit for bit in (0, 2, 4, 6, 7, 11))
        if sv is None: sv = rnd.getrandbits(256)
        m = {'cls': cls, 'gp': gp, 'flags': flags, 'ymm': ymm, 'ssize': ssize, 'win': win, 'ggp': ggp, 'gymm': gymm, 'gfl': gfl, 'sv': sv}
        if i == 0 and first:
            m['cls'] = 'z3-witness'
            for ix, w in first.get('words', {}).items(): m['win'][int(ix) + LOWW] = w
            if first.get('sv') is not None: m['sv'] = first['sv']
        recs.append(pack(m)); meta.append(m)
    return recs, meta


def pack(m):
    rec = struct.pack('<16Q', *m['gp']) + struct.pack('<Q', m['flags']) + b''.join(y.to_bytes(32, 'little') for y in m['ymm']) + struct.pack('<Q', m['ssize']) + b''.join(w.to_bytes(32, 'little') for w in m['win'])
    rec += struct.pack('<9Q', *m['ggp']) + b''.join(y.to_bytes(32, 'little') for y in m['gymm']) + struct.pack('<Q', m['gfl']) + m['sv'].to_bytes(32, 'little')
    assert len(rec) == IN_SIZE
    return rec


def parse_out(buf):
    o = 0; d = {}
    d['exit'], d['dest'] = struct.unpack_from('<2Q', buf, o); o += 16
    d['gp'] = list(struct.unpack_from('<16Q', buf, o)); o += 128
    d['flags'] = struct.unpack_from('<Q', buf, o)[0]; o += 8
    d['ymm'] = [int.from_bytes(buf[o + 32 * i:o + 32 * i + 32], 'little') for i in range(16)]; o += 512
    d['ssize'], d['rbpd'] = struct.unpack_from('<2Q', buf, o); o += 16
    d['cells'] = list(struct.unpack_from('<%dQ' % (4 * NW), buf, o)); o += 32 * NW
    n = struct.unpack_from('<Q', buf, o)[0]; o += 8; d['nlog'] = n; d['log'] = []
    for k in range(min(n, 4)):
        kind = struct.unpack_from('<Q', buf, o + 80 * k)[0]
        key = int.from_bytes(buf[o + 80 * k + 8:o + 80 * k + 40], 'little'); val = int.from_bytes(buf[o + 80 * k + 40:o + 80 * k + 72], 'little')
        gas = struct.unpack_from('<Q', buf, o + 80 * k + 72)[0]; d['log'].append((kind, key, val, gas))
    return d


def has_undef(e, cache):
    k = e.get_id()
    if k in cache: return cache[k][0]
    r = False
    if z3.is_const(e) and e.decl().kind() == z3.Z3_OP_UNINTERPRETED: r = '_undef_' in e.decl().name()
    else: r = any(has_undef(c, cache) for c in e.children())
    cache[k] = (r, e); return r


def terms_for(B, lines):
    """Translate the stream (helpers concrete). Returns per path: conds, exit, list of (label, term, native getter)."""
    u = UF.UFs('concrete'); rod = {int(k, 16): v for k, v in B['rod'].items()}
    cells = {}
    def entry_cell(off):
        if off not in cells: cells[off] = z3.BitVec('n_cell_%s%d' % ('m' if off < 0 else 'p', abs(off)), 64)
        return cells[off]
    st = X.State('n', u, rod, entry_cell)
    out = []; uc = {}
    for s, ex in X.run(lines, st):
        items = []
        for i, r in enumerate(GP):
            if r in ('rbp', 'rsp'): continue
            items.append(('reg ' + r, s.r[r], ('gp', i)))
        for k, bit in FLAGBITS.items(): items.append(('flag ' + k, s.f[k], ('flag', bit)))
        for i in range(16): items.append(('ymm%d' % i, s.y[i], ('ymm', i)))
        items.append(('counter', s.ssize, ('ssize',)))
        for c in range(4 * NW):
            off = 8 * c - 32 * LOWW
            items.append(('cell %d' % off, s.mem.get(('S', off), entry_cell(off)), ('cell', c)))
        for n, ev in enumerate(s.events):
            items.append(('%s %d key' % (ev[0], n), ev[1], ('log', n, 1))); items.append(('%s %d value' % (ev[0], n), ev[2], ('log', n, 2)))
            if ev[0] == 'sstore': items.append(('sstore %d gas' % n, ev[3], ('log', n, 3)))
        if ex[0] == 'table': items.append(('table index', ex[1], ('dest',)))
        skipped = [lab for lab, t, g in items if has_undef(t, uc)]
        items = [(lab, t, g) for lab, t, g in items if not has_undef(t, uc)]
        out.append({'conds': list(s.path), 'exit': ex, 'rbp_off': s.rbp_off, 'items': items, 'skipped': skipped, 'events': [e[0] for e in s.events]})
    return out


def env_of(m, names):
    env = {}
    for nm in names:
        mm = re.match(r'^n_(\w+?)0$', nm)
        if nm == 'RBP0': env[nm] = 0; continue
        if nm == 'n_ssize0': env[nm] = m['ssize']; continue
        if nm == 'n_storage0': env[nm] = (lambda k, v=m['sv']: v); continue
        a = re.match(r'^n_cell_([mp])(\d+)$', nm)
        if a:
            off = int(a.group(2)) * (-1 if a.group(1) == 'm' else 1); c = (off + 32 * LOWW) // 8
            env[nm] = (m['win'][c // 4] >> (64 * (c % 4))) & M64; continue
        a = re.match(r'^n_ymm(\d+)_0$', nm)
        if a: env[nm] = m['ymm'][int(a.group(1))]; continue
        a = re.match(r'^n_(cf|zf|sf|of)0$', nm)
        if a: env[nm] = bool((m['flags'] >> FLAGBITS[a.group(1)]) & 1); continue
        a = re.match(r'^n_clob_ymm(\d+)_\d+$', nm)
        if a: env[nm] = m['gymm'][int(a.group(1))]; continue
        a = re.match(r'^n_clob_(\w+)_\d+$', nm)
        if a: env[nm] = m['ggp'][X.CALLER_SAVED.index(a.group(1))]; continue
        a = re.match(r'^n_clobf_(cf|zf|sf|of)_\d+$', nm)
        if a: env[nm] = bool((m['gfl'] >> FLAGBITS[a.group(1)]) & 1); continue
        if nm == 'n_rbx0': env[nm] = 0x5a5a0000; continue
        if mm and mm.group(1) in GP: env[nm] = m['gp'][GP.index(mm.group(1))]; continue
        raise KeyError('no value for variable ' + nm)
    return env


def native_get(o, g):
    if g[0] == 'gp': return o['gp'][g[1]]
    if g[0] == 'flag': return bool((o['flags'] >> g[1]) & 1)
    if g[0] == 'ymm': return o['ymm'][g[1]]
    if g[0] == 'ssize': return o['ssize']
    if g[0] == 'cell': return o['cells'][g[1]]
    if g[0] == 'dest': return o['dest']
    if g[0] == 'log': return o['log'][g[1]][g[2]] if g[1] < len(o['log']) else None


def run_block(D, b, exe, outd, n, seed, fault=None, zcheck=int(os.environ.get('ZCHECK', '60')), first=None, tagx=''):
    B = D[b]; lines = B['stream']
    if fault: lines, hits = P41.apply_fault(lines, fault)
    recs, meta = gen_records(b, n, seed, first)
    tag = '%s-s%d%s' % (b[2:], seed, ('-fault' + tagx) if fault else '')
    fin = os.path.join(outd, 'in-%s.bin' % tag); fout = os.path.join(outd, 'native-%s.bin' % tag)
    open(fin, 'wb').write(b''.join(recs))
    r = subprocess.run([exe, b, fin, fout], capture_output=True)
    if r.returncode: raise SystemExit('native run failed %d' % r.returncode)
    buf = open(fout, 'rb').read(); assert len(buf) == OUT_SIZE * n, (len(buf), OUT_SIZE * n)
    paths = terms_for(B, lines)
    comp = []
    for p in paths:
        f, names = ZC.compile_terms(p['conds'] + [t for lab, t, g in p['items']])
        comp.append((f, names))
    EXIT = {'fall': 0, 'block': 1, 'error': 2, 'table': 3}
    stats = {'block': b, 'runs': n, 'seed': seed, 'mismatchRuns': 0, 'compared': 0, 'classes': {}, 'paths': {}, 'skippedUndefined': sorted({s for p in paths for s in p['skipped']}),
             'itemsPerPath': [len(p['items']) for p in paths], 'examples': [], 'z3OwnEvaluation': {'runs': 0, 'values': 0, 'mismatches': 0},
             'inSha256': hashlib.sha256(b''.join(recs)).hexdigest(), 'outSha256': hashlib.sha256(buf).hexdigest()}
    for i in range(n):
        o = parse_out(buf[OUT_SIZE * i:OUT_SIZE * (i + 1)]); m = meta[i]
        cs = stats['classes'].setdefault(m['cls'], {'runs': 0, 'mismatches': 0}); cs['runs'] += 1
        taken = []; vals = None
        for pi, p in enumerate(paths):
            f, names = comp[pi]; env = env_of(m, names); v = f(env); nc = len(p['conds'])
            if all(v[:nc]): taken.append(pi); vals = v[nc:]; tp = p; tenv = env
        bad = []
        if len(taken) != 1: bad.append(('paths whose conditions hold', taken))
        else:
            p = tp; ex = p['exit']; key = ex[0] + ('-%x' % ex[1] if ex[0] == 'block' else '')
            stats['paths'][key] = stats['paths'].get(key, 0) + 1
            if o['exit'] != EXIT[ex[0]] or (ex[0] == 'block' and o['dest'] != ex[1]): bad.append(('exit', o['exit'], o['dest'], ex[0]))
            if (o['rbpd'] - p['rbp_off']) % (1 << 64): bad.append(('rbp', o['rbpd'], p['rbp_off']))
            if o['nlog'] != len(p['events']): bad.append(('storage calls', o['nlog'], len(p['events'])))
            for (lab, t, g), v in zip(p['items'], vals):
                nv = native_get(o, g); stats['compared'] += 1
                if nv != v: bad.append((lab, hex(nv) if isinstance(nv, int) and not isinstance(nv, bool) else nv, hex(v) if isinstance(v, int) and not isinstance(v, bool) else v))
            if i < zcheck and not fault:
                # z3's own evaluation of the same terms on this record
                subs = []
                for nm in comp[taken[0]][1]:
                    val = tenv[nm]
                    if nm == 'n_storage0': continue
                    if isinstance(val, bool): subs.append((z3.Bool(nm), z3.BoolVal(val)))
                    else:
                        bits = 256 if 'ymm' in nm else 64
                        subs.append((z3.BitVec(nm, bits), z3.BitVecVal(val, bits)))
                kk = z3.BitVec('kk', 256); st0 = z3.Array('n_storage0', z3.BitVecSort(256), z3.BitVecSort(256))
                subs.append((st0, z3.K(z3.BitVecSort(256), z3.BitVecVal(m['sv'], 256))))
                stats['z3OwnEvaluation']['runs'] += 1
                for (lab, t, g), v in zip(p['items'], vals):
                    zv = z3.simplify(z3.substitute(t, *subs))
                    zz = z3.is_true(zv) if z3.is_bool(zv) else (zv.as_long() if z3.is_bv_value(zv) else None)
                    stats['z3OwnEvaluation']['values'] += 1
                    if zz is None or zz != v: stats['z3OwnEvaluation']['mismatches'] += 1
        if bad:
            stats['mismatchRuns'] += 1; cs['mismatches'] += 1
            # differences in what the next block or the chain state can see (not in dead registers or flags)
            sem = [x for x in bad if str(x[0]).split(' ')[0] in ('cell', 'exit', 'sload', 'sstore', 'storage', 'table', 'rbp', 'counter', 'paths')]
            if sem:
                stats['semanticMismatchRuns'] = stats.get('semanticMismatchRuns', 0) + 1
                if len(stats.setdefault('semantic', [])) < 12: stats['semantic'].append({'run': i, 'class': m['cls'], 'bad': [list(map(str, x)) for x in sem[:4]], 'window': {str(k - LOWW): hex(w) for k, w in enumerate(m['win'])}, 'sv': hex(m['sv'])})
            if len(stats['examples']) < 6: stats['examples'].append({'run': i, 'class': m['cls'], 'bad': [list(map(str, x)) for x in bad[:8]], 'window': {str(k - LOWW): hex(w) for k, w in enumerate(m['win']) if -13 <= k - LOWW <= 0}, 'sv': hex(m['sv'])})
    return stats


def main():
    a = sys.argv[1:]; D = json.load(open(a[0])); outd = a[1]; bdir = a[2]; n = int(a[3]); seed = int(a[4]); a = a[5:]; fault = None
    if a and a[0] == '--fault': fault = a[1]; a = a[2:]
    os.makedirs(outd, exist_ok=True)
    faults = {P41.FAULTS[fault][0]: P41.FAULTS[fault][1]} if fault else None
    # a planted fault changes the z3 side only: the processor runs the unchanged stream
    exe = build(D, a, bdir)
    res = {}
    for b in a:
        t0 = time.time()
        st = run_block(D, b, exe, outd, n, seed, fault=faults.get(b) if faults else None)
        st['seconds'] = round(time.time() - t0, 1); st['fault'] = fault; res[b] = st
        print(b, 'runs', st['runs'], 'mismatch runs', st['mismatchRuns'], 'values compared', st['compared'], 'paths', st['paths'], 'z3 own', st['z3OwnEvaluation'], 'skipped', len(st['skippedUndefined']), st['seconds'], flush=True)
        json.dump(res, open(os.path.join(outd, 'nat41-s%d%s.json' % (seed, '-' + fault if fault else '')), 'w'), indent=1)


if __name__ == '__main__':
    main()
