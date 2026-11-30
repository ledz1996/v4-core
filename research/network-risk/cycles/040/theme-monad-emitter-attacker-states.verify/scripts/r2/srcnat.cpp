// R2 fallback: the 256 bit helpers of monad at tag v0.16.7 (category/core/runtime/uint256.hpp), compiled here and run on the processor.
// The same record protocol as nat.c. The wrappers repeat category/vm/runtime/math.hpp lines 28-98.
#include <category/core/runtime/uint256.hpp>
#include <cstdio>
#include <cstring>
#include <cstdlib>
extern "C" void monad_assertion_failed(char const *expr, char const *function, char const *file, long line, char const *msg) {
    std::fprintf(stderr, "assertion failed: %s %s:%ld\n", expr, file, line); std::abort();
}
using monad::uint256_t;
int main() {
    static unsigned char rec[129];
    unsigned long n = 0;
    while (std::fread(rec, 1, sizeof rec, stdin) == sizeof rec) {
        uint64_t w[3][4]; std::memcpy(w, rec + 1, 96);
        uint256_t a{w[0][0], w[0][1], w[0][2], w[0][3]}, b{w[1][0], w[1][1], w[1][2], w[1][3]}, c{w[2][0], w[2][1], w[2][2], w[2][3]}, r{0};
        switch (rec[0]) {
        case 0: r = (b == 0) ? uint256_t{0} : a / b; break;
        case 1: r = (b == 0) ? uint256_t{0} : a % b; break;
        case 2: r = (c == 0) ? uint256_t{0} : monad::mulmod(a, b, c); break;
        case 3: r = (c == 0) ? uint256_t{0} : monad::addmod(a, b, c); break;
        case 4: r = (b == 0) ? uint256_t{0} : monad::sdivrem(a, b).quot; break;
        case 5: r = (b == 0) ? uint256_t{0} : monad::sdivrem(a, b).rem; break;
        }
        uint64_t o[4] = {r[0], r[1], r[2], r[3]};
        std::fwrite(o, 1, 32, stdout); n++;
    }
    std::fprintf(stderr, "ran %lu cases\n", n);
}
