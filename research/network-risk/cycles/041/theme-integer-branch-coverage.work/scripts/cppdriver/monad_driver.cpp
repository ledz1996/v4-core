// Driver for Monad's uint256.hpp (v0.16.7). The opcode wrappers are the bodies of category/vm/runtime/math.hpp
// (udiv, sdiv, umod, smod, addmod, mulmod: a zero check, then the operator or function of uint256.hpp). MUL uses
// operator* of the header; the node's interpreter calls an assembly routine for MUL (monad_vm_runtime_mul), which is
// not in this build. Counters: gcov branch counts from the compiler, and COVHIT(site, n, i, bit) calls placed by hand
// in a patched copy of knuth_div (see patch_monad.py). Input and options as the Go and Rust drivers.
#include <category/core/runtime/uint256.hpp>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>
using monad::uint256_t;
extern "C" [[noreturn]] void monad_assertion_failed(char const *expr, char const *function, char const *file, long line, char const *msg) { fprintf(stderr, "assertion failed: %s in %s (%s:%ld) %s\n", expr, function, file, line, msg ? msg : ""); abort(); }
long cov_fault = -1, cov_fault_n = -1, cov_fault_i = -1; unsigned long cov_force = 0;
std::map<std::tuple<int, int, int>, std::array<unsigned long, 2>> cov_hits;
extern "C" bool cov_hit(int site, int n, int i, bool v)
{
    cov_hits[{site, n, i}][v]++;
    if (cov_fault == site && (cov_fault_n < 0 || cov_fault_n == n) && (cov_fault_i < 0 || cov_fault_i == i)) return cov_force != 0;
    return v;
}
static uint256_t parse(std::string s)
{
    if (s.rfind("0x", 0) == 0) s = s.substr(2);
    while (s.size() < 64) s = "0" + s;
    uint64_t w[4];
    for (int k = 0; k < 4; k++) w[3 - k] = strtoull(s.substr(16 * k, 16).c_str(), nullptr, 16);
    return uint256_t{w[0], w[1], w[2], w[3]};
}
static std::string hex(uint256_t const &x)
{
    char buf[80]; snprintf(buf, sizeof buf, "%016lx%016lx%016lx%016lx", x[3], x[2], x[1], x[0]);
    std::string s(buf); size_t p = s.find_first_not_of('0'); return "0x" + (p == std::string::npos ? std::string("0") : s.substr(p));
}
static int opid(std::string const &o)
{
    static std::map<std::string, int> m{{"MULMOD", 1}, {"ADDMOD", 2}, {"DIV", 3}, {"SDIV", 4}, {"MOD", 5}, {"SMOD", 6}, {"MUL", 7}};
    auto it = m.find(o); return it == m.end() ? 0 : it->second;
}
std::map<std::tuple<int, int, int, int>, std::array<unsigned long, 2>> total;
std::set<std::tuple<int, int, int, int, int>> seen;
FILE *newf = nullptr; long lineno = 0;
[[gnu::noinline]] static uint256_t run(std::string const &op, uint256_t a, uint256_t b, uint256_t c)
{
    uint256_t r;
    int o = opid(op);
    switch (o) {
    case 1: r = (c == 0) ? uint256_t{0} : mulmod(a, b, c); break;
    case 2: r = (c == 0) ? uint256_t{0} : addmod(a, b, c); break;
    case 3: r = (b == 0) ? uint256_t{0} : a / b; break;
    case 4: r = (b == 0) ? uint256_t{0} : sdivrem(a, b).quot; break;
    case 5: r = (b == 0) ? uint256_t{0} : a % b; break;
    case 6: r = (b == 0) ? uint256_t{0} : sdivrem(a, b).rem; break;
    case 7: r = a * b; break;
    }
    for (auto &[k, v] : cov_hits) {
        auto &t = total[{std::get<0>(k), o, std::get<1>(k), std::get<2>(k)}];
        for (int p = 0; p < 2; p++) if (v[p]) {
            t[p] += v[p];
            if (newf && seen.insert({std::get<0>(k), o, std::get<1>(k), std::get<2>(k), p}).second)
                fprintf(newf, "%ld %d %d %d %d %d\n", lineno, std::get<0>(k), o, std::get<1>(k), std::get<2>(k), p);
        }
    }
    cov_hits.clear();
    return r;
}
int main(int argc, char **argv)
{
    std::map<std::string, std::string> opt;
    for (int i = 1; i + 1 < argc; i += 2) opt[argv[i]] = argv[i + 1];
    if (opt.count("-fault")) { long f[4] = {-1, 0, -1, -1}; sscanf(opt["-fault"].c_str(), "%ld:%ld:%ld:%ld", &f[0], &f[1], &f[2], &f[3]); cov_fault = f[0]; cov_force = f[1]; cov_fault_n = f[2]; cov_fault_i = f[3]; }
    if (opt.count("-base")) {
        std::ifstream b(opt["-base"]); std::stringstream ss; ss << b.rdbuf(); std::string t = ss.str();
        for (auto &ch : t) if (ch == '[' || ch == ']' || ch == ',') ch = ' ';
        std::stringstream in(t); unsigned long v[6];
        while (in >> v[0] >> v[1] >> v[2] >> v[3] >> v[4] >> v[5]) { if (v[4]) seen.insert({(int)v[0], (int)v[1], (int)v[2], (int)v[3], 0}); if (v[5]) seen.insert({(int)v[0], (int)v[1], (int)v[2], (int)v[3], 1}); }
    }
    if (opt.count("-new")) newf = fopen(opt["-new"].c_str(), "w");
    FILE *res = opt.count("-res") ? fopen(opt["-res"].c_str(), "w") : nullptr;
    std::ifstream in(opt["-in"]); std::string line;
    while (std::getline(in, line)) {
        std::stringstream ss(line); std::string op, sa, sb, sc;
        if (!(ss >> op >> sa >> sb >> sc)) { lineno++; continue; }
        uint256_t a = parse(sa), b = parse(sb), c = parse(sc), out; bool have = true;
        if (op == "MULDIV512") {
            uint256_t prod0 = run("MUL", a, b, c), mm = run("MULMOD", a, b, ~uint256_t{0}), r = run("MULMOD", a, b, c);
            uint256_t prod1 = mm - prod0; if (mm < prod0) prod1 = prod1 - uint256_t{1};
            out = (prod1 ^ r) + prod0;
        } else if (op == "DIVUP") {
            uint256_t m = run("MOD", a, b, c); out = run("DIV", a, b, c); if (!(m == 0)) out = out + uint256_t{1};
        } else if (opid(op)) out = run(op, a, b, c);
        else have = false;
        if (res) fprintf(res, "%s\n", have ? hex(out).c_str() : "-");
        lineno++;
    }
    if (res) fclose(res);
    if (newf) fclose(newf);
    if (opt.count("-cov")) {
        FILE *f = fopen(opt["-cov"].c_str(), "w"); fprintf(f, "["); bool first = true;
        for (auto &[k, v] : total) { fprintf(f, "%s[%d,%d,%d,%d,%lu,%lu]", first ? "" : ",", std::get<0>(k), std::get<1>(k), std::get<2>(k), std::get<3>(k), v[0], v[1]); first = false; }
        fprintf(f, "]"); fclose(f);
    }
    return 0;
}
