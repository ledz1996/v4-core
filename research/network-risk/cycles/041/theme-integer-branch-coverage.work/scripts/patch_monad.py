"""Make a counting copy of Monad's uint256.hpp (v0.16.7). Hand placed counters, listed in sites.json:
  addc / subb wrappers report their carry or borrow out, keyed by the source line of the caller (__builtin_LINE);
  knuth_div reports the overflow test, the zero digit skip, the digit pre-adjustment, the borrow out of every limb of
  the multiply-subtract, the add-back test and the carry out of every limb of the add-back, keyed by divisor limbs n
  and limb index j; udivrem reports its three length tests.
Not counted: the carries inside the mulx/adc assembly of truncating_mul (intrinsics.hpp), which have no C++ site.
usage: patch_monad.py <inc dir> <out inc dir>"""
import sys, os, shutil, json, re
src, dst = sys.argv[1], sys.argv[2]
if os.path.exists(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = os.path.join(dst, 'category/core/runtime/uint256.hpp'); t = open(p).read(); sites = []
def rep(old, new, count=1):
    global t
    assert t.count(old) >= 1, old
    t = t.replace(old, new, count)
t = t.replace('struct uint256_t;\n', 'struct uint256_t;\nextern "C" bool cov_hit(int site, int n, int i, bool v);\n[[gnu::always_inline]] constexpr bool covh(int site, int n, int i, bool v) noexcept { if consteval { return v; } else { return cov_hit(site, n, i, v); } }\n', 1)
rep('''addc(uint64_t const lhs, uint64_t const rhs, bool const carry_in) noexcept
{
    if consteval {
        return monad::uint256::portable::addc(lhs, rhs, carry_in);
    }
    else {
        return monad::uint256::intrinsics::addc(lhs, rhs, carry_in);
    }''', '''addc(uint64_t const lhs, uint64_t const rhs, bool const carry_in, int const site = __builtin_LINE()) noexcept
{
    if consteval {
        return monad::uint256::portable::addc(lhs, rhs, carry_in);
    }
    else {
        auto r = monad::uint256::intrinsics::addc(lhs, rhs, carry_in);
        r.carry = cov_hit(site, 0, 0, r.carry);
        return r;
    }''')
rep('''subb(uint64_t const lhs, uint64_t const rhs, bool const borrow_in) noexcept
{
    if consteval {
        return monad::uint256::portable::subb(lhs, rhs, borrow_in);
    }
    else {
        return monad::uint256::intrinsics::subb(lhs, rhs, borrow_in);
    }''', '''subb(uint64_t const lhs, uint64_t const rhs, bool const borrow_in, int const site = __builtin_LINE()) noexcept
{
    if consteval {
        return monad::uint256::portable::subb(lhs, rhs, borrow_in);
    }
    else {
        auto r = monad::uint256::intrinsics::subb(lhs, rhs, borrow_in);
        r.carry = cov_hit(site, 0, 0, r.carry);
        return r;
    }''')
def S(id, name): sites.append({'id': id, 'kind': 'count' if id == 10011 else 'hand', 'func': name.split(':')[0], 'text': name}); return id
rep('if (MONAD_UNLIKELY(u[ix + n] == v[n - 1])) {', f'if (covh({S(10000, "knuth_div: u[ix+n] == v[n-1] (digit overflow)")}, (int)n, (int)(10 * ix), MONAD_UNLIKELY(u[ix + n] == v[n - 1]))) {{')
rep('if (q_hat0 == 0) {', f'if (covh({S(10001, "knuth_div: q_hat0 == 0 (skip digit)")}, (int)n, (int)(10 * ix), q_hat0 == 0)) {{')
rep('if (q_hat * v[n - 2] > (r_hat << BASE_SHIFT) + u[ix + n - 2]) {', f'if (covh({S(10002, "knuth_div: q_hat * v[n-2] > r_hat:u[ix+n-2] (pre-adjust)")}, (int)n, (int)(10 * ix), q_hat * v[n - 2] > (r_hat << BASE_SHIFT) + u[ix + n - 2])) {{')
rep('''            k = (prod >> 64) - static_cast<u128>(static_cast<i128>(t) >> 64);''', f'''            {{
                bool const b_ = (static_cast<i128>(t) >> 64) != 0;
                bool const f_ = covh({S(10003, "knuth_div: borrow out of limb j of u -= q_hat * v is nonzero")}, (int)n, (int)(10 * ix + j), b_);
                covh({S(10011, "knuth_div: borrow out of limb j of u -= q_hat * v is 2")}, (int)n, (int)(10 * ix + j), (static_cast<i128>(t) >> 64) == -2);
                k = (prod >> 64) - static_cast<u128>(static_cast<i128>(t) >> 64);
                if (f_ != b_) {{ k = (prod >> 64) + (f_ ? 1 : 0); }}
            }}''')
rep('if (t >> 127) {', f'if (covh({S(10004, "knuth_div: t >> 127 (add back)")}, (int)n, (int)(10 * ix), (t >> 127) != 0)) {{')
rep('''                k = t >> 64;
            }
            u[ix + n] += static_cast<uint64_t>(k);''', f'''                k = covh({S(10005, "knuth_div: carry out of limb j of the add back")}, (int)n, (int)(10 * ix + j), (t >> 64) != 0) ? 1 : 0;
            }}
            u[ix + n] += static_cast<uint64_t>(k);''')
rep('    if (m < n) {\n        div_result<words_t<M>, words_t<N>> result;', f'    if (covh({S(10006, "udivrem: m < n")}, (int)n, 0, m < n)) {{\n        div_result<words_t<M>, words_t<N>> result;')
rep('    if (m == 1) {\n        // 1 = m >= n > 0', f'    if (covh({S(10007, "udivrem: m == 1")}, (int)n, 0, m == 1)) {{\n        // 1 = m >= n > 0')
rep('    if (n == 1) {\n        result.rem[0] = long_div', f'    if (covh({S(10008, "udivrem: n == 1")}, (int)n, 0, n == 1)) {{\n        result.rem[0] = long_div')
rep('    if (mod[3] && (x[3] <= mod[3]) && (y[3] <= mod[3])) {', f'    if (covh({S(10009, "addmod: fast path test")}, 0, 0, mod[3] && (x[3] <= mod[3]) && (y[3] <= mod[3]))) {{')
rep('        if (xy_carry || !rem_borrow) {', f'        if (covh({S(10010, "addmod: xy_carry || !rem_borrow")}, 0, 0, xy_carry || !rem_borrow)) {{')
open(p, 'w').write(t)
# addc/subb call sites by line, in the patched file
for n, l in enumerate(t.split('\n'), 1):
    if re.search(r'\b(addc|subb)\(', l) and not re.search(r'^\s*(friend |constexpr|inline|\[\[)', l) and 'portable::' not in l and 'intrinsics::' not in l and not re.match(r'^(addc|subb)\(', l.strip()):
        sites.append({'id': n, 'kind': 'carry', 'func': 'line', 'text': l.strip()[:120]})
json.dump(sites, open(os.path.join(dst, 'sites.json'), 'w'), indent=1); print(len(sites), 'sites')
