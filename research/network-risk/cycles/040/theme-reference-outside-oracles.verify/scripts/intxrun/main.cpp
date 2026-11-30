// Recomputes opcode results from operands with intx, in the way evmone
// lib/evmone/instructions.hpp (tag v0.15.0) does. Input lines: OP a b c (hex, a is
// the top of the stack). Output: one hex word per line.
#include INTX_HEADER
#include <iostream>
#include <sstream>
#include <string>
using intx::uint256;
static uint256 signextend(const uint256& ext, uint256 x)
{
    if (ext < 31)
    {
        const auto e = ext[0];
        const auto sign_word_index = static_cast<size_t>(e / sizeof(e));
        const auto sign_byte_index = e % sizeof(e);
        auto& sign_word = x[sign_word_index];
        const auto sign_byte_offset = sign_byte_index * 8;
        const auto sign_byte = sign_word >> sign_byte_offset;
        const auto sext_byte = static_cast<uint64_t>(int64_t{static_cast<int8_t>(sign_byte)});
        const auto sext = sext_byte << sign_byte_offset;
        const auto sign_mask = ~uint64_t{0} << sign_byte_offset;
        const auto value = sign_word & ~sign_mask;
        sign_word = sext | value;
        const auto sign_ex = static_cast<uint64_t>(static_cast<int64_t>(sext_byte) >> 8);
        for (size_t i = 3; i > sign_word_index; --i)
            x[i] = sign_ex;
    }
    return x;
}
static uint256 byte(const uint256& n, const uint256& x)
{
    const bool n_valid = n < 32;
    const uint64_t byte_mask = (n_valid ? 0xff : 0);
    const auto index = 31 - static_cast<unsigned>(n[0] % 32);
    const auto word = x[index / 8];
    const auto byte_index = index % 8;
    return (word >> (byte_index * 8)) & byte_mask;
}
static uint256 sar(const uint256& y, const uint256& x)
{
    const bool is_neg = static_cast<int64_t>(x[3]) < 0;
    const auto sign_mask = is_neg ? ~uint256{} : uint256{};
    const auto mask_shift = (y < 256) ? (256 - y[0]) : 0;
    return (x >> y) | (sign_mask << mask_shift);
}
static uint256 evm_mulmod(const uint256& x, const uint256& y, const uint256& m) { return m != 0 ? intx::mulmod(x, y, m) : 0; }
static uint256 evm_div(const uint256& x, const uint256& v) { return v != 0 ? x / v : 0; }
static uint256 evm_mod(const uint256& x, const uint256& v) { return v != 0 ? x % v : 0; }
int main()
{
    std::string line;
    while (std::getline(std::cin, line))
    {
        std::istringstream is(line);
        std::string op, sa, sb, sc;
        if (!(is >> op >> sa >> sb >> sc)) continue;
        const auto a = intx::from_string<uint256>(sa), b = intx::from_string<uint256>(sb), c = intx::from_string<uint256>(sc);
        uint256 r; bool ok = true;
        if (op == "ADD") r = b + a;
        else if (op == "MUL") r = b * a;
        else if (op == "SUB") r = a - b;
        else if (op == "DIV") r = evm_div(a, b);
        else if (op == "SDIV") r = b != 0 ? intx::sdivrem(a, b).quot : 0;
        else if (op == "MOD") r = evm_mod(a, b);
        else if (op == "SMOD") r = b != 0 ? intx::sdivrem(a, b).rem : 0;
        else if (op == "EXP") r = intx::exp(a, b);
        else if (op == "SIGNEXTEND") r = signextend(a, b);
        else if (op == "LT") r = a < b;
        else if (op == "GT") r = b < a;
        else if (op == "SLT") r = intx::slt(a, b);
        else if (op == "SGT") r = intx::slt(b, a);
        else if (op == "EQ") r = a == b;
        else if (op == "AND") r = b & a;
        else if (op == "OR") r = b | a;
        else if (op == "XOR") r = b ^ a;
        else if (op == "BYTE") r = byte(a, b);
        else if (op == "SHL") r = b << a;
        else if (op == "SHR") r = b >> a;
        else if (op == "SAR") r = sar(a, b);
        else if (op == "ISZERO") r = a == 0;
        else if (op == "NOT") r = ~a;
        else if (op == "ADDMOD") r = c != 0 ? intx::addmod(a, b, c) : 0;
        else if (op == "MULMOD") r = evm_mulmod(a, b, c);
        else if (op == "SIGNEXT_CHAIN") r = sar(128, signextend(15, a)) + signextend(2, a >> (b & 0xff));
        else if (op == "DIVUP") r = evm_div(a, b) + uint256{uint256{0} < evm_mod(a, b)};
        else if (op == "MULDIV512")
        {
            const auto prod0 = a * b;
            const auto mm = evm_mulmod(a, b, ~uint256{});
            const auto prod1 = (mm - prod0) - uint256{mm < prod0};
            r = (prod1 ^ evm_mulmod(a, b, c)) + prod0;
        }
        else ok = false;
        if (ok) std::cout << "0x" << intx::hex(r) << "\n"; else std::cout << "SKIP\n";
    }
}
