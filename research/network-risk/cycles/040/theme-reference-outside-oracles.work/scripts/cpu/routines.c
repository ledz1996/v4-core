/* Routines written fresh for unit theme-reference-outside-oracles (cycle 040). They exist only to be compiled here and
   run twice on the same machine code: once by this machine's processor and once by the review's CPU models.
   They use the instruction classes the lifted client routines use: 64x64->128 multiply, 128/64 divide, add and
   subtract with carry, double shifts, conditional moves and sets, rotates, and (in scan.c) byte compares on vectors.
   Limbs are little endian: x[0] is the least significant 64 bits. */
#include <stdint.h>
#include <stddef.h>
typedef uint64_t u64;
typedef unsigned __int128 u128;
#define API __attribute__((visibility("default"), noinline))

static inline void mul_4x4(const u64 *a, const u64 *b, u64 *out) {
    u64 t[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    for (int i = 0; i < 4; i++) {
        u64 carry = 0;
        for (int j = 0; j < 4; j++) {
            u128 p = (u128)a[i] * b[j] + t[i + j] + carry;
            t[i + j] = (u64)p; carry = (u64)(p >> 64);
        }
        t[i + 4] = carry;
    }
    for (int i = 0; i < 8; i++) out[i] = t[i];
}
API void mul256(const u64 *a, const u64 *b, u64 *out) { mul_4x4(a, b, out); }

static inline u64 add256_i(const u64 *a, const u64 *b, u64 *out) {
    u64 c = 0;
    for (int i = 0; i < 4; i++) { u64 s; u64 c1 = __builtin_add_overflow(a[i], b[i], &s); u64 c2 = __builtin_add_overflow(s, c, &s); out[i] = s; c = c1 | c2; }
    return c;
}
API u64 add256(const u64 *a, const u64 *b, u64 *out) { return add256_i(a, b, out); }
API u64 sub256(const u64 *a, const u64 *b, u64 *out) {
    u64 c = 0;
    for (int i = 0; i < 4; i++) { u64 s; u64 c1 = __builtin_sub_overflow(a[i], b[i], &s); u64 c2 = __builtin_sub_overflow(s, c, &s); out[i] = s; c = c1 | c2; }
    return c;
}
/* addmod as the EVM defines it: (a + b) mod m over 257 bits, m != 0 handled by the caller */
API u64 lt256(const u64 *a, const u64 *b) { for (int i = 3; i >= 0; i--) { if (a[i] != b[i]) return a[i] < b[i]; } return 0; }
API u64 slt256(const u64 *a, const u64 *b) {
    if ((int64_t)a[3] != (int64_t)b[3]) return (int64_t)a[3] < (int64_t)b[3];
    for (int i = 2; i >= 0; i--) { if (a[i] != b[i]) return a[i] < b[i]; }
    return 0;
}
API u64 iszero256(const u64 *a) { return (a[0] | a[1] | a[2] | a[3]) == 0; }
/* branch-free select, as clients do for min and max: out = cond ? a : b */
API void select256(u64 cond, const u64 *a, const u64 *b, u64 *out) { for (int i = 0; i < 4; i++) out[i] = cond ? a[i] : b[i]; }

API void shl256(const u64 *a, u64 n, u64 *out) {
    u64 r[4] = {0, 0, 0, 0};
    if (n < 256) {
        unsigned w = (unsigned)(n >> 6), s = (unsigned)(n & 63);
        for (int i = 3; i >= (int)w; i--) {
            u64 v = a[i - w] << s;
            if (s && i - (int)w - 1 >= 0) v |= a[i - w - 1] >> (64 - s);
            r[i] = v;
        }
    }
    for (int i = 0; i < 4; i++) out[i] = r[i];
}
API void shr256(const u64 *a, u64 n, u64 *out) {
    u64 r[4] = {0, 0, 0, 0};
    if (n < 256) {
        unsigned w = (unsigned)(n >> 6), s = (unsigned)(n & 63);
        for (unsigned i = 0; i + w < 4; i++) {
            u64 v = a[i + w] >> s;
            if (s && i + w + 1 < 4) v |= a[i + w + 1] << (64 - s);
            r[i] = v;
        }
    }
    for (int i = 0; i < 4; i++) out[i] = r[i];
}
API void sar256(const u64 *a, u64 n, u64 *out) {
    u64 fill = (u64)((int64_t)a[3] >> 63);
    u64 r[4] = {fill, fill, fill, fill};
    if (n < 256) {
        unsigned w = (unsigned)(n >> 6), s = (unsigned)(n & 63);
        for (unsigned i = 0; i + w < 4; i++) {
            u64 v = (i + w == 3) ? (u64)((int64_t)a[3] >> s) : (a[i + w] >> s);
            if (s && i + w + 1 < 4) v |= a[i + w + 1] << (64 - s);
            r[i] = v;
        }
    }
    for (int i = 0; i < 4; i++) out[i] = r[i];
}

/* 128 by 64 divide with the processor's own instruction on x86-64; the quotient fits by construction in Knuth's algorithm */
static inline u64 div2by1(u64 hi, u64 lo, u64 d, u64 *rem) {
#if defined(__x86_64__)
    u64 q, r;
    __asm__("divq %[d]" : "=a"(q), "=d"(r) : "a"(lo), "d"(hi), [d] "r"(d) : "cc");
    *rem = r; return q;
#else
    /* No 128 by 64 divide instruction: Hacker's Delight divlu, two half digits with 64 bit divides. Requires hi < d. */
    const u64 b = (u64)1 << 32; int s = __builtin_clzll(d);
    u64 v = d << s, vn1 = v >> 32, vn0 = v & 0xffffffffu;
    u64 un32 = s ? (hi << s) | (lo >> (64 - s)) : hi, un10 = lo << s, un1 = un10 >> 32, un0 = un10 & 0xffffffffu;
    u64 q1 = un32 / vn1, rhat = un32 - q1 * vn1;
    while (q1 >= b || q1 * vn0 > b * rhat + un1) { q1--; rhat += vn1; if (rhat >= b) break; }
    u64 un21 = un32 * b + un1 - q1 * v;
    u64 q0 = un21 / vn1; rhat = un21 - q0 * vn1;
    while (q0 >= b || q0 * vn0 > b * rhat + un0) { q0--; rhat += vn1; if (rhat >= b) break; }
    *rem = (un21 * b + un0 - q0 * v) >> s; return q1 * b + q0;
#endif
}
/* Knuth, The Art of Computer Programming vol. 2, 4.3.1 algorithm D, base 2^64.
   u has un limbs (un <= 8), v has vn limbs with v[vn-1] != 0. q gets un limbs, r gets vn limbs. */
static void knuth_divrem(const u64 *u_in, int un, const u64 *v_in, int vn, u64 *q, u64 *r) {
    u64 u[9], v[4];
    for (int i = 0; i < un; i++) q[i] = 0;
    if (vn == 1) {
        u64 rem = 0;
        for (int i = un - 1; i >= 0; i--) q[i] = div2by1(rem, u_in[i], v_in[0], &rem);
        r[0] = rem; return;
    }
    int s = __builtin_clzll(v_in[vn - 1]);
    for (int i = vn - 1; i > 0; i--) v[i] = s ? (v_in[i] << s) | (v_in[i - 1] >> (64 - s)) : v_in[i];
    v[0] = v_in[0] << s;
    u[un] = s ? u_in[un - 1] >> (64 - s) : 0;
    for (int i = un - 1; i > 0; i--) u[i] = s ? (u_in[i] << s) | (u_in[i - 1] >> (64 - s)) : u_in[i];
    u[0] = u_in[0] << s;
    for (int j = un - vn; j >= 0; j--) {
        u64 qhat, rhat; int over = 0;
        if (u[j + vn] >= v[vn - 1]) { qhat = ~(u64)0; u128 t = (((u128)u[j + vn] << 64) | u[j + vn - 1]) - (u128)qhat * v[vn - 1]; over = (t >> 64) != 0; rhat = (u64)t; }
        else qhat = div2by1(u[j + vn], u[j + vn - 1], v[vn - 1], &rhat);
        while (!over && (u128)qhat * v[vn - 2] > (((u128)rhat << 64) | u[j + vn - 2])) {
            qhat--; u64 nr = rhat + v[vn - 1]; if (nr < rhat) over = 1; rhat = nr;
        }
        u64 borrow = 0, carry = 0;
        for (int i = 0; i < vn; i++) {
            u128 p = (u128)qhat * v[i] + carry; carry = (u64)(p >> 64);
            u64 lo = (u64)p; u64 t = u[i + j] - lo; u64 b1 = u[i + j] < lo; u64 t2 = t - borrow; u64 b2 = t < borrow; u[i + j] = t2; borrow = b1 | b2;
        }
        u64 t = u[j + vn] - carry; u64 b1 = u[j + vn] < carry; u64 t2 = t - borrow; u64 b2 = t < borrow; u[j + vn] = t2;
        if (b1 | b2) {
            qhat--; u64 c = 0;
            for (int i = 0; i < vn; i++) { u128 sum = (u128)u[i + j] + v[i] + c; u[i + j] = (u64)sum; c = (u64)(sum >> 64); }
            u[j + vn] += c;
        }
        q[j] = qhat;
    }
    for (int i = 0; i < vn; i++) r[i] = s ? (u[i] >> s) | (u[i + 1] << (64 - s)) : u[i];
}
static int limbs(const u64 *x, int n) { while (n > 0 && x[n - 1] == 0) n--; return n; }
/* n (8 limbs) divided by d (4 limbs, nonzero): q 8 limbs, r 4 limbs. Returns 0 when d is zero and writes zeros, as EVM DIV and MOD do. */
static u64 divrem512_i(const u64 *n, const u64 *d, u64 *q, u64 *r) {
    for (int i = 0; i < 8; i++) q[i] = 0;
    for (int i = 0; i < 4; i++) r[i] = 0;
    int vn = limbs(d, 4); if (vn == 0) return 0;
    int un = limbs(n, 8);
    if (un < vn) { for (int i = 0; i < un; i++) r[i] = n[i]; return 1; }
    u64 qq[8], rr[4] = {0, 0, 0, 0};
    knuth_divrem(n, un, d, vn, qq, rr);
    for (int i = 0; i < un; i++) q[i] = qq[i];
    for (int i = 0; i < vn; i++) r[i] = rr[i];
    return 1;
}
API u64 divrem512(const u64 *n, const u64 *d, u64 *q, u64 *r) { return divrem512_i(n, d, q, r); }
API void mulmod256(const u64 *a, const u64 *b, const u64 *m, u64 *out) {
    u64 p[8], q[8], r[4];
    mul_4x4(a, b, p); divrem512_i(p, m, q, r);
    for (int i = 0; i < 4; i++) out[i] = r[i];
}
API void addmod256(const u64 *a, const u64 *b, const u64 *m, u64 *out) {
    u64 n[8] = {0, 0, 0, 0, 0, 0, 0, 0}, q[8], r[4];
    n[4] = add256_i(a, b, n);
    divrem512_i(n, m, q, r);
    for (int i = 0; i < 4; i++) out[i] = r[i];
}

/* Keccak-f[1600], the same lane-indexed form as build/keccak/keccak_fresh.c, with the round constants generated by the LFSR */
#ifdef NO_ROTATE_IDIOM
/* The model has no rol, ror or rorx. This form keeps the compiler from emitting them: the rotate is two shifts and an add. */
static inline u64 rol64(u64 x, unsigned n) { return (x << n) + ((x >> (63 - n)) >> 1); }
#else
static inline u64 rol64(u64 x, unsigned n) { return n ? (x << n) | (x >> (64 - n)) : x; }
#endif
API void keccak_f(u64 *A) {
    u64 lfsr = 1;
    for (int round = 0; round < 24; round++) {
        u64 C[5], D;
        for (int x = 0; x < 5; x++) C[x] = A[x] ^ A[x + 5] ^ A[x + 10] ^ A[x + 15] ^ A[x + 20];
        for (int x = 0; x < 5; x++) { D = C[(x + 4) % 5] ^ rol64(C[(x + 1) % 5], 1); for (int y = 0; y < 25; y += 5) A[y + x] ^= D; }
        int x = 1, y = 0; u64 cur = A[1];
        for (int t = 0; t < 24; t++) {
            unsigned r = ((t + 1) * (t + 2) / 2) % 64;
            int Y = (2 * x + 3 * y) % 5; x = y; y = Y;
            u64 tmp = A[5 * y + x]; A[5 * y + x] = rol64(cur, r); cur = tmp;
        }
        for (int yy = 0; yy < 25; yy += 5) {
            u64 row[5]; for (int i = 0; i < 5; i++) row[i] = A[yy + i];
            for (int i = 0; i < 5; i++) A[yy + i] = row[i] ^ (~row[(i + 1) % 5] & row[(i + 2) % 5]);
        }
        for (int j = 0; j < 7; j++) {
            unsigned bit = (1u << j) - 1;
            if (lfsr & 1) A[0] ^= (u64)1 << bit;
            lfsr = (lfsr & 0x80) ? ((lfsr << 1) ^ 0x171) : (lfsr << 1);
        }
    }
}

/* Jump destination analysis, scalar: bitmap bit i set when code[i] is 0x5b outside PUSH data. Returns the number of destinations. */
API u64 jumpdest_scalar(const uint8_t *code, u64 n, uint8_t *bitmap) {
    u64 count = 0;
    for (u64 i = 0; i < (n + 7) / 8; i++) bitmap[i] = 0;
    for (u64 i = 0; i < n;) {
        uint8_t op = code[i];
        if (op == 0x5b) { bitmap[i >> 3] |= (uint8_t)(1u << (i & 7)); count++; }
        i += (op >= 0x60 && op <= 0x7f) ? (u64)(op - 0x5e) : 1;
    }
    return count;
}
