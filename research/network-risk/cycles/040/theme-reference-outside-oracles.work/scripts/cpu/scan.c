/* Jump destination analysis with byte compares on vectors, written fresh for this unit in the shape client kernels use:
   a block without PUSH opcodes is handled with one compare and one mask move, a block with a PUSH falls back to bytes.
   Compiled once for SSE2 (16 byte blocks) and once with -mavx2 (32 byte blocks). */
#include <stdint.h>
#include <stddef.h>
#include <immintrin.h>
typedef uint64_t u64;
#define API __attribute__((visibility("default"), noinline))
#ifdef __AVX2__
#define W 32
typedef __m256i V;
static inline V loadu(const uint8_t *p) { return _mm256_loadu_si256((const __m256i *)p); }
static inline unsigned eqmask(V a, uint8_t c) { return (unsigned)_mm256_movemask_epi8(_mm256_cmpeq_epi8(a, _mm256_set1_epi8((char)c))); }
static inline unsigned rangemask(V a) { /* 0x60 <= byte <= 0x7f, unsigned, by max and min */
    V lo = _mm256_set1_epi8(0x60), hi = _mm256_set1_epi8(0x7f);
    V in = _mm256_and_si256(_mm256_cmpeq_epi8(_mm256_max_epu8(a, lo), a), _mm256_cmpeq_epi8(_mm256_min_epu8(a, hi), a));
    return (unsigned)_mm256_movemask_epi8(in);
}
#else
#define W 16
typedef __m128i V;
static inline V loadu(const uint8_t *p) { return _mm_loadu_si128((const __m128i *)p); }
static inline unsigned eqmask(V a, uint8_t c) { return (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(a, _mm_set1_epi8((char)c))); }
static inline unsigned rangemask(V a) {
    V lo = _mm_set1_epi8(0x60), hi = _mm_set1_epi8(0x7f);
    V in = _mm_and_si128(_mm_cmpeq_epi8(_mm_max_epu8(a, lo), a), _mm_cmpeq_epi8(_mm_min_epu8(a, hi), a));
    return (unsigned)_mm_movemask_epi8(in);
}
#endif
API u64 jumpdest_vector(const uint8_t *code, u64 n, uint8_t *bitmap) {
    u64 count = 0, i = 0;
    for (u64 k = 0; k < (n + 7) / 8; k++) bitmap[k] = 0;
    while (i < n) {
        if ((i & 7) == 0 && i + W <= n) {
            V blk = loadu(code + i);
            if (rangemask(blk) == 0) {
                unsigned m = eqmask(blk, 0x5b);
                for (unsigned b = 0; b < W / 8; b++) bitmap[(i >> 3) + b] = (uint8_t)(m >> (8 * b));
                count += (u64)__builtin_popcount(m);
                i += W; continue;
            }
        }
        uint8_t op = code[i];
        if (op == 0x5b) { bitmap[i >> 3] |= (uint8_t)(1u << (i & 7)); count++; }
        i += (op >= 0x60 && op <= 0x7f) ? (u64)(op - 0x5e) : 1;
    }
    return count;
}
