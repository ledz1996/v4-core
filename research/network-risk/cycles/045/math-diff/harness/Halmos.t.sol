// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {H} from "./H.sol";

/// Full-domain symbolic checks (halmos). Each property is the mathematical statement of the NatSpec,
/// evaluated against the compiled library code through the external wrapper H.
contract HalmosMD {
    H h;

    constructor() {
        h = new H();
    }

    // ---------------- SafeCast
    function check_toUint160(uint256 x) public view {
        try h.sc_u160(x) returns (uint160 y) { assert(x < 2 ** 160 && uint256(y) == x); }
        catch { assert(x >= 2 ** 160); }
    }
    function check_toUint128(uint256 x) public view {
        try h.sc_u128(x) returns (uint128 y) { assert(x < 2 ** 128 && uint256(y) == x); }
        catch { assert(x >= 2 ** 128); }
    }
    function check_toUint128i(int128 x) public view {
        try h.sc_u128i(x) returns (uint128 y) { assert(x >= 0 && int256(uint256(y)) == int256(x)); }
        catch { assert(x < 0); }
    }
    function check_toInt128(int256 x) public view {
        try h.sc_i128(x) returns (int128 y) { assert(x >= -(2 ** 127) && x < 2 ** 127 && int256(y) == x); }
        catch { assert(x < -(2 ** 127) || x >= 2 ** 127); }
    }
    function check_toInt256(uint256 x) public view {
        try h.sc_i256(x) returns (int256 y) { assert(x < 2 ** 255 && y >= 0 && uint256(y) == x); }
        catch { assert(x >= 2 ** 255); }
    }
    function check_toInt128u(uint256 x) public view {
        try h.sc_i128u(x) returns (int128 y) { assert(x < 2 ** 127 && y >= 0 && uint256(int256(y)) == x); }
        catch { assert(x >= 2 ** 127); }
    }

    // ---------------- LiquidityMath: z = x + y exactly, revert iff out of [0, 2^128)
    function check_addDelta(uint128 x, int128 y) public view {
        int256 z = int256(uint256(x)) + int256(y);
        try h.lm_addDelta(x, y) returns (uint128 r) { assert(z >= 0 && z < 2 ** 128 && int256(uint256(r)) == z); }
        catch { assert(z < 0 || z >= 2 ** 128); }
    }

    // ---------------- UnsafeMath.divRoundingUp: ceil(x/y), y == 0 -> 0
    function check_divRoundingUp(uint256 x, uint256 y) public view {
        uint256 r = h.um_divUp(x, y);
        if (y == 0) { assert(r == 0); return; }
        // r = ceil(x/y)  <=>  (r-1)*y < x <= r*y  (expressed without overflow)
        assert(r == x / y + (x % y == 0 ? 0 : 1));
    }

    // ---------------- BitMath: msb/lsb by definition
    function check_msb(uint256 x) public view {
        try h.bm_msb(x) returns (uint8 r) {
            assert(x != 0);
            assert((x >> r) == 1); // bit r set and nothing above it
        } catch { assert(x == 0); }
    }
    function check_lsb(uint256 x) public view {
        try h.bm_lsb(x) returns (uint8 r) {
            assert(x != 0);
            assert((x >> r) & 1 == 1);
            assert(r == 0 || (x << (256 - uint256(r))) == 0); // no set bit below r
        } catch { assert(x == 0); }
    }

    // ---------------- Fee libraries (24-bit domains)
    function check_protocolFeeGetters(uint24 x) public view {
        uint16 z = h.pf_z(x);
        uint16 o = h.pf_o(x);
        assert(uint256(z) == uint256(x) % 4096 && uint256(o) == uint256(x) / 4096);
        bool v = h.pf_valid(x);
        assert(v == (uint256(x) % 4096 <= 1000 && uint256(x) / 4096 <= 1000));
    }
    function check_calculateSwapFee(uint16 p, uint24 l) public view {
        if (p > 1000 || l > 1000000) return; // domain where the fee is defined
        uint24 s = h.pf_swapFee(p, l);
        // s = p + ceil(l * (1e6 - p) / 1e6)
        uint256 t = uint256(l) * (1000000 - uint256(p));
        uint256 e = uint256(p) + t / 1000000 + (t % 1000000 == 0 ? 0 : 1);
        assert(uint256(s) == e && e <= 1000000);
    }
    function check_lpFee(uint24 x) public view {
        assert(h.lp_isDyn(x) == (x == 8388608));
        assert(h.lp_isValid(x) == (x <= 1000000));
        assert(h.lp_isOverride(x) == ((x / 4194304) % 2 == 1));
        uint24 rm = h.lp_remove(x);
        assert(uint256(rm) == ((x / 4194304) % 2 == 1 ? uint256(x) - 4194304 : uint256(x)));
        try h.lp_removeValidate(x) returns (uint24 r2) { assert(r2 == rm && rm <= 1000000); }
        catch { assert(rm > 1000000); }
        try h.lp_initial(x) returns (uint24 r3) {
            assert(x == 8388608 ? r3 == 0 : (x <= 1000000 && r3 == x));
        } catch { assert(x != 8388608 && x > 1000000); }
    }

    // ---------------- TickBitmap pure helpers, full int24 domain
    function check_position(int24 t) public view {
        (int16 w, uint8 b) = h.tb_position(t);
        assert(int256(w) * 256 + int256(uint256(b)) == int256(t));
    }
    function check_compress(int24 t, int24 s) public view {
        if (s < 1 || s > 32767) return;
        int24 c = h.tb_compress(t, s);
        // floor(t / s): c*s <= t < (c+1)*s
        assert(int256(c) * s <= int256(t) && int256(t) < (int256(c) + 1) * s);
    }

    // ---------------- SwapMath.getSqrtPriceTarget / SqrtPriceMath.absDiff
    function check_target(bool z, uint160 n, uint160 l) public view {
        uint160 t = h.sw_target(z, n, l);
        assert(z ? t == (n > l ? n : l) : t == (n < l ? n : l));
    }
    function check_absDiff(uint160 a, uint160 b) public view {
        uint256 d = h.sp_absDiff(a, b);
        assert(a >= b ? d == uint256(a) - b : d == uint256(b) - a);
    }

    // ---------------- TickMath usable ticks, all spacings
    function check_usableTicks(int24 s) public view {
        if (s < 1 || s > 32767) return;
        int24 mx = h.tm_maxUsable(s);
        int24 mn = h.tm_minUsable(s);
        assert(mx % s == 0 && mx <= 887272 && int256(mx) + s > 887272);
        assert(mn % s == 0 && mn >= -887272 && int256(mn) - s < -887272);
    }
}
