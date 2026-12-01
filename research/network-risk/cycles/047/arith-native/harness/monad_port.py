"""Line-by-line python port of Monad's integer kernel used by BOTH the interpreter and the x86 compiler runtime
calls (category-labs/monad 2690448babbf, tag v0.16.7):
  category/core/runtime/uint256.hpp        udivrem / knuth_div / long_div / mulmod / addmod / sdivrem
  category/core/runtime/uint256/intrinsics.hpp  truncating_mul templates (mul_line, mul_add_line)
  category/vm/runtime/math.S               monad_vm_runtime_mul, monad_vm_runtime_mul_192 (instruction by instruction)
Every implementation branch records a tag in TRACE.
"""
M64 = (1 << 64) - 1
M128 = (1 << 128) - 1
TRACE = set()


def tag(t):
    TRACE.add(t)


def clz64(x):
    return 64 - x.bit_length()


def shld(high, low, s):
    s &= 63
    return high if s == 0 else ((high << s) & M64) | (low >> (64 - s))


def shrd(high, low, s):
    s &= 63
    return low if s == 0 else (low >> s) | ((high << (64 - s)) & M64)


def div64(u_hi, u_lo, v):
    assert u_hi < v, "x86 div #DE: quotient overflow (u_hi >= v)"
    n = (u_hi << 64) | u_lo
    return n // v, n % v


def count_significant_words(x):
    for i in range(len(x), 0, -1):
        if x[i - 1] != 0:
            return i
    return 0


def long_div(m, u, v, quot):
    q, r = div64(0, u[m - 1], v)
    quot[m - 1] = q
    for i in range(m - 2, -1, -1):
        q, r = div64(r, u[i], v)
        quot[i] = q
    return r


def knuth_div(m, u, n, v, quot, plant=None):
    for ix in range(m - n, -1, -1):
        assert u[ix + n] <= v[n - 1], "u[ix+n] > v[n-1]"
        if u[ix + n] == v[n - 1]:
            tag("knuth:q_hat_max")
            q_hat = M64
        else:
            q_hat0, r_hat0 = div64(u[ix + n], u[ix + n - 1], v[n - 1])
            if q_hat0 == 0:
                tag("knuth:q_hat_zero_continue")
                continue
            q_hat = q_hat0
            r_hat = r_hat0
            if q_hat * v[n - 2] > (r_hat << 64) + u[ix + n - 2]:
                tag("knuth:pre_adjust")
                q_hat -= 1
        t = 0
        k = 0
        for j in range(n):
            prod = (q_hat * v[j]) & M128
            t = (u[j + ix] - k - (prod & M64)) & M128
            u[j + ix] = t & M64
            # k = (prod >> 64) - (u128)((i128)t >> 64)
            ts = t - (1 << 128) if t >> 127 else t
            k = ((prod >> 64) - ((ts >> 64) & M128)) & M128
        t = (u[ix + n] - k) & M128
        u[ix + n] = t & M64
        if t >> 127:
            tag("knuth:add_back")
            if plant != "no_add_back":
                q_hat -= 1
                k = 0
                for j in range(n):
                    t = u[ix + j] + v[j] + k
                    u[ix + j] = t & M64
                    k = t >> 64
                u[ix + n] = (u[ix + n] + k) & M64
        quot[ix] = q_hat & M64


def udivrem(u, v, plant=None):
    """u: list of M words, v: list of N words (v != 0). returns (quot[M], rem[N])"""
    Mw, Nw = len(u), len(v)
    m = count_significant_words(u)
    n = count_significant_words(v)
    assert n
    quot = [0] * Mw
    rem = [0] * Nw
    if m < n:
        tag("udivrem:m_lt_n")
        return quot, list(u[:Nw]) + [0] * max(0, Nw - Mw)
    if m == 1:
        tag("udivrem:m_eq_1")
        q0, r0 = div64(0, u[0], v[0])
        quot[0] = q0
        rem[0] = r0
        return quot, rem
    if n == 1:
        tag("udivrem:long_div")
        rem[0] = long_div(m, u, v[0], quot)
        return quot, rem
    s = clz64(v[n - 1])
    tag("udivrem:knuth_shift0" if s == 0 else "udivrem:knuth_shift")
    u_norm = [0] * (Mw + 1)
    u_norm[0] = (u[0] << s) & M64
    for i in range(1, Mw):
        u_norm[i] = shld(u[i], u[i - 1], s)
    u_norm[Mw] = (u[Mw - 1] >> 1) >> (63 - s)
    v_norm = [0] * Nw
    v_norm[0] = (v[0] << s) & M64
    for i in range(1, Nw):
        v_norm[i] = shld(v[i], v[i - 1], s)
    knuth_div(m, u_norm, n, v_norm, quot, plant)
    for i in range(Nw - 1):
        rem[i] = shrd(u_norm[i + 1], u_norm[i], s)
    rem[Nw - 1] = u_norm[Nw - 1] >> s
    return quot, rem


# ---------------------------------------------------------------- intrinsics.hpp truncating_mul<R,M,N>
def _mulx(x, y):
    p = x * y
    return p >> 64, p & M64  # hi, lo


def _adc_3(x2, x1, x0, y1, y0):
    t0 = x0 + y0
    t1 = x1 + y1 + (t0 >> 64)
    t2 = x2 + (t1 >> 64)
    return t2 & M64, t1 & M64, t0 & M64


def _adc_2a(x1, x0, y0):
    t0 = x0 + y0
    t1 = x1 + (t0 >> 64)
    return t1 & M64, t0 & M64


def _adc_2b(x1, x0, y1, y0):
    t0 = x0 + y0
    t1 = x1 + y1 + (t0 >> 64)
    return t1 & M64, t0 & M64


def truncating_mul(R, x, y):
    Mw, Nw = len(x), len(y)
    assert 0 < R <= Mw + Nw
    result = [None] * R
    # mul_line<R,M>(x, y[0], result)
    carry, result[0] = _mulx(y[0], x[0])
    I = 1
    while I < min(R, Mw):
        if I + 1 < R:
            hi, lo = _mulx(x[I], y[0])
            carry, result[I] = _adc_2a(hi, lo, carry)
        else:
            result[I] = (y[0] * x[I] + carry) & M64
        I += 1
    if Mw < R:
        result[Mw] = carry
    # truncating_mul_recur<1,R,M,N>
    for I in range(1, Nw):
        y_i = y[I]
        # mul_add_line<I,R,M>
        if I + 1 < R:
            c_hi, c_lo = _mulx(x[0], y_i)
        else:
            c_hi, c_lo = 0, (x[0] * y_i) & M64
        J = 0
        while J + 1 < Mw and I + J < R:
            if I + J + 2 < R:
                hi, lo = _mulx(x[J + 1], y_i)
                c_hi, c_lo, result[I + J] = _adc_3(hi, lo, result[I + J], c_hi, c_lo)
            elif I + J + 1 < R:
                lo = (x[J + 1] * y_i) & M64
                c_lo, result[I + J] = _adc_2b(lo, result[I + J], c_hi, c_lo)
            else:
                result[I + J] = (result[I + J] + c_lo) & M64
            J += 1
        if I + Mw < R:
            result[I + Mw], result[I + Mw - 1] = _adc_2a(c_hi, c_lo, result[I + Mw - 1])
        elif I + Mw < R + 1:
            result[I + Mw - 1] = (result[I + Mw - 1] + c_lo) & M64
    assert all(r is not None for r in result), "uninitialised result word"
    return result


def to_words(x, n=4):
    return [(x >> (64 * i)) & M64 for i in range(n)]


def from_words(w):
    return sum(v << (64 * i) for i, v in enumerate(w))


def mulmod(a, b, mod, plant=None):
    if mod == 0:
        return 0
    prod = truncating_mul(8, to_words(a), to_words(b))
    return from_words(udivrem(prod, to_words(mod), plant)[1])


def udiv(a, b, plant=None):
    return 0 if b == 0 else from_words(udivrem(to_words(a), to_words(b), plant)[0])


def umod(a, b, plant=None):
    return 0 if b == 0 else from_words(udivrem(to_words(a), to_words(b), plant)[1])


def sdivrem(x, y):
    W = (1 << 256) - 1
    x_neg, y_neg = x >> 255, y >> 255
    x_abs = (-x) & W if x_neg else x
    y_abs = (-y) & W if y_neg else y
    q, r = udivrem(to_words(x_abs), to_words(y_abs))
    q, r = from_words(q), from_words(r)
    return ((-q) & W if x_neg ^ y_neg else q), ((-r) & W if x_neg else r)


def sdiv(a, b):
    return 0 if b == 0 else sdivrem(a, b)[0]


def smod(a, b):
    return 0 if b == 0 else sdivrem(a, b)[1]


# ---------------------------------------------------------------- math.S, instruction by instruction
def _run_asm(lines, left, right, alias="none"):
    """Tiny x86 interpreter for the subset used by math.S.  rsi -> left words, rdx -> right words, rdi -> result."""
    reg = {}
    mem = {("rsi", 8 * i): left[i] for i in range(4)}
    mem.update({("rdxp", 8 * i): right[i] for i in range(4)})
    out = {}
    cf = 0
    rdx_is_ptr = True

    def rd(op):
        nonlocal rdx_is_ptr
        if op.startswith("["):
            inner = op[1:-1].replace(" ", "")
            base, _, off = inner.partition("+")
            off = int(off) if off else 0
            if base == "rdx":
                assert rdx_is_ptr, "read through rdx after rdx was overwritten"
                return mem[("rdxp", off)]
            if base == "rsi":
                return mem[("rsi", off)]
            raise ValueError(op)
        return reg[op]

    for ln in lines:
        ln = ln.strip()
        if not ln or ln.startswith("push") or ln.startswith("pop") or ln == "ret":
            continue
        ins, _, rest = ln.partition(" ")
        ops = [o.strip().replace("qword ptr ", "") for o in rest.split(",")]
        if ins == "mov":
            if ops[0].startswith("["):
                assert ops[0].replace(" ", "").startswith("[rdi")
                inner = ops[0][1:-1].replace(" ", "")
                off = int(inner.partition("+")[2] or 0)
                out[off] = rd(ops[1])
                if alias in ("left", "both"):      # rdi == rsi: the store is visible to later loads through rsi
                    mem[("rsi", off)] = out[off]
                if alias in ("right", "both"):
                    mem[("rdxp", off)] = out[off]
            else:
                v = rd(ops[1])
                reg[ops[0]] = v
                if ops[0] == "rdx":
                    rdx_is_ptr = False
        elif ins == "imul":
            reg[ops[0]] = (reg[ops[0]] * rd(ops[1])) & M64      # flags undefined afterwards; none of the code reads them
            cf = None
        elif ins == "mulx":
            assert not rdx_is_ptr
            p = reg["rdx"] * rd(ops[2])
            hi, lo = p >> 64, p & M64
            reg[ops[1]] = lo
            reg[ops[0]] = hi      # if both destinations are the same register the high half wins
        elif ins == "add":
            t = reg[ops[0]] + rd(ops[1])
            reg[ops[0]], cf = t & M64, t >> 64
        elif ins == "adc":
            assert cf is not None, "adc reads a flag clobbered by imul"
            t = reg[ops[0]] + rd(ops[1]) + cf
            reg[ops[0]], cf = t & M64, t >> 64
        else:
            raise ValueError(ln)
    return out


MUL_ASM = """
    mov     r8, qword ptr [rdx]
    mov     r9, qword ptr [rdx + 8]
    mov     r10, qword ptr [rdx + 16]
    mov     rax, qword ptr [rsi]
    mov     r13, rax
    imul    r13, qword ptr [rdx + 24]
    mov     rdx, r8
    mulx    r11, rcx, rax
    mov     rdx, r9
    mulx    r12, rdx, rax
    add     r11, rdx
    mov     rdx, r10
    mulx    rax, rdx, rax
    adc     r12, rdx
    adc     r13, rax
    mov     qword ptr [rdi], rcx
    mov     rax, qword ptr [rsi + 8]
    imul    r10, rax
    mov     rdx, r8
    mulx    rcx, rdx, rax
    add     r12, rcx
    adc     r13, r10
    add     r11, rdx
    mov     rdx, r9
    mulx    rax, rdx, rax
    adc     r12, rdx
    adc     r13, rax
    mov     rax, qword ptr [rsi + 16]
    imul    r9, rax
    mov     rdx, r8
    mulx    rax, rdx, rax
    add     r13, rax
    add     r12, rdx
    adc     r13, r9
    imul    r8, qword ptr [rsi + 24]
    add     r13, r8
    mov     qword ptr [rdi + 8], r11
    mov     qword ptr [rdi + 16], r12
    mov     qword ptr [rdi + 24], r13
""".strip().split("\n")

MUL192_ASM = """
    mov     r8, qword ptr [rdx]
    mov     r9, qword ptr [rdx + 8]
    mov     r10, qword ptr [rdx + 16]
    mov     rax, qword ptr [rsi]
    mov     rdx, r8
    mulx    r11, rcx, rax
    mov     qword ptr [rdi], rcx
    mov     rdx, r9
    mulx    rcx, rdx, rax
    add     r11, rdx
    mov     rdx, r10
    mulx    rax, rdx, rax
    adc     rcx, rdx
    mov     rax, qword ptr [rsi + 8]
    mov     rdx, r8
    mulx    r10, rdx, rax
    add     rcx, r10
    add     r11, rdx
    mov     rdx, r9
    mulx    rax, rdx, rax
    adc     rcx, rdx
    mov     rax, qword ptr [rsi + 16]
    mov     rdx, r8
    imul    rdx, rax
    add     rcx, rdx
    mov     qword ptr [rdi + 8], r11
    mov     qword ptr [rdi + 16], rcx
""".strip().split("\n")


def runtime_mul(a, b, alias="none"):
    """monad_vm_runtime_mul(result, left=a, right=b)"""
    out = _run_asm(MUL_ASM, to_words(a), to_words(b), alias)
    return out[0] | (out[8] << 64) | (out[16] << 128) | (out[24] << 192)


def runtime_mul_192(a, b, alias="none"):
    out = _run_asm(MUL192_ASM, to_words(a), to_words(b), alias)
    return out[0] | (out[8] << 64) | (out[16] << 128)
