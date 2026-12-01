// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {TickMath} from "../../src/libraries/TickMath.sol";
import {BitMath} from "../../src/libraries/BitMath.sol";
import {FullMath} from "../../src/libraries/FullMath.sol";
import {SqrtPriceMath} from "../../src/libraries/SqrtPriceMath.sol";
import {SwapMath} from "../../src/libraries/SwapMath.sol";
import {LiquidityMath} from "../../src/libraries/LiquidityMath.sol";
import {UnsafeMath} from "../../src/libraries/UnsafeMath.sol";
import {SafeCast} from "../../src/libraries/SafeCast.sol";
import {TickBitmap} from "../../src/libraries/TickBitmap.sol";
import {ProtocolFeeLibrary} from "../../src/libraries/ProtocolFeeLibrary.sol";
import {LPFeeLibrary} from "../../src/libraries/LPFeeLibrary.sol";
import {FixedPoint96} from "../../src/libraries/FixedPoint96.sol";
import {FixedPoint128} from "../../src/libraries/FixedPoint128.sol";

/// Thin external wrappers around the library code under test. No logic of its own.
contract H {
    using TickBitmap for mapping(int16 => uint256);

    // ---- TickMath
    function tm_price(int24 t) external pure returns (uint160) { return TickMath.getSqrtPriceAtTick(t); }
    function tm_tick(uint160 p) external pure returns (int24) { return TickMath.getTickAtSqrtPrice(p); }
    function tm_maxUsable(int24 s) external pure returns (int24) { return TickMath.maxUsableTick(s); }
    function tm_minUsable(int24 s) external pure returns (int24) { return TickMath.minUsableTick(s); }
    function tm_consts() external pure returns (int24, int24, int24, int24, uint160, uint160, uint160) {
        return (TickMath.MIN_TICK, TickMath.MAX_TICK, TickMath.MIN_TICK_SPACING, TickMath.MAX_TICK_SPACING,
            TickMath.MIN_SQRT_PRICE, TickMath.MAX_SQRT_PRICE, TickMath.MAX_SQRT_PRICE_MINUS_MIN_SQRT_PRICE_MINUS_ONE);
    }
    // TickMath bulk: price(t) and tickAt(price(t)), tickAt(price(t)-1) for t in [a, a+n)
    function tm_bulk(int24 a, uint256 n) external pure returns (bytes memory out) {
        out = new bytes(n * 32);
        for (uint256 i = 0; i < n; i++) {
            int24 t = int24(int256(a) + int256(i));
            uint160 p = TickMath.getSqrtPriceAtTick(t);
            // tickAt(price(MAX_TICK)) and tickAt(price(MIN_TICK)-1) revert; they are tested separately
            int24 t0 = t == TickMath.MAX_TICK ? int24(0) : TickMath.getTickAtSqrtPrice(p);
            int24 t1 = t == TickMath.MIN_TICK ? int24(0) : TickMath.getTickAtSqrtPrice(p - 1);
            uint256 w = (uint256(p) << 96) | (uint256(uint24(t0)) << 24) | uint256(uint24(t1));
            assembly { mstore(add(add(out, 32), mul(i, 32)), w) }
        }
    }

    // ---- BitMath
    function bm_msb(uint256 x) external pure returns (uint8) { return BitMath.mostSignificantBit(x); }
    function bm_lsb(uint256 x) external pure returns (uint8) { return BitMath.leastSignificantBit(x); }

    // ---- FullMath
    function fm_mulDiv(uint256 a, uint256 b, uint256 d) external pure returns (uint256) { return FullMath.mulDiv(a, b, d); }
    function fm_mulDivUp(uint256 a, uint256 b, uint256 d) external pure returns (uint256) { return FullMath.mulDivRoundingUp(a, b, d); }

    // ---- SqrtPriceMath
    function sp_next0(uint160 p, uint128 l, uint256 a, bool add) external pure returns (uint160) {
        return SqrtPriceMath.getNextSqrtPriceFromAmount0RoundingUp(p, l, a, add);
    }
    function sp_next1(uint160 p, uint128 l, uint256 a, bool add) external pure returns (uint160) {
        return SqrtPriceMath.getNextSqrtPriceFromAmount1RoundingDown(p, l, a, add);
    }
    function sp_nextIn(uint160 p, uint128 l, uint256 a, bool z) external pure returns (uint160) {
        return SqrtPriceMath.getNextSqrtPriceFromInput(p, l, a, z);
    }
    function sp_nextOut(uint160 p, uint128 l, uint256 a, bool z) external pure returns (uint160) {
        return SqrtPriceMath.getNextSqrtPriceFromOutput(p, l, a, z);
    }
    function sp_a0(uint160 pa, uint160 pb, uint128 l, bool up) external pure returns (uint256) {
        return SqrtPriceMath.getAmount0Delta(pa, pb, l, up);
    }
    function sp_a1(uint160 pa, uint160 pb, uint128 l, bool up) external pure returns (uint256) {
        return SqrtPriceMath.getAmount1Delta(pa, pb, l, up);
    }
    function sp_a0s(uint160 pa, uint160 pb, int128 l) external pure returns (int256) {
        return SqrtPriceMath.getAmount0Delta(pa, pb, l);
    }
    function sp_a1s(uint160 pa, uint160 pb, int128 l) external pure returns (int256) {
        return SqrtPriceMath.getAmount1Delta(pa, pb, l);
    }
    function sp_absDiff(uint160 a, uint160 b) external pure returns (uint256) { return SqrtPriceMath.absDiff(a, b); }

    // ---- SwapMath
    function sw_target(bool z, uint160 n, uint160 l) external pure returns (uint160) {
        return SwapMath.getSqrtPriceTarget(z, n, l);
    }
    function sw_step(uint160 c, uint160 t, uint128 l, int256 r, uint24 f)
        external pure returns (uint160, uint256, uint256, uint256)
    {
        return SwapMath.computeSwapStep(c, t, l, r, f);
    }

    // ---- LiquidityMath / UnsafeMath
    function lm_addDelta(uint128 x, int128 y) external pure returns (uint128) { return LiquidityMath.addDelta(x, y); }
    function um_divUp(uint256 x, uint256 y) external pure returns (uint256) { return UnsafeMath.divRoundingUp(x, y); }
    function um_simpleMulDiv(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return UnsafeMath.simpleMulDiv(a, b, d);
    }

    // ---- SafeCast
    function sc_u160(uint256 x) external pure returns (uint160) { return SafeCast.toUint160(x); }
    function sc_u128(uint256 x) external pure returns (uint128) { return SafeCast.toUint128(x); }
    function sc_u128i(int128 x) external pure returns (uint128) { return SafeCast.toUint128(x); }
    function sc_i128(int256 x) external pure returns (int128) { return SafeCast.toInt128(x); }
    function sc_i256(uint256 x) external pure returns (int256) { return SafeCast.toInt256(x); }
    function sc_i128u(uint256 x) external pure returns (int128) { return SafeCast.toInt128(x); }

    // ---- ProtocolFeeLibrary
    function pf_z(uint24 x) external pure returns (uint16) { return ProtocolFeeLibrary.getZeroForOneFee(x); }
    function pf_o(uint24 x) external pure returns (uint16) { return ProtocolFeeLibrary.getOneForZeroFee(x); }
    function pf_valid(uint24 x) external pure returns (bool) { return ProtocolFeeLibrary.isValidProtocolFee(x); }
    function pf_swapFee(uint16 p, uint24 l) external pure returns (uint24) { return ProtocolFeeLibrary.calculateSwapFee(p, l); }
    function pf_consts() external pure returns (uint256, uint256, uint256, uint256) {
        return (ProtocolFeeLibrary.MAX_PROTOCOL_FEE, ProtocolFeeLibrary.FEE_0_THRESHOLD,
            ProtocolFeeLibrary.FEE_1_THRESHOLD, ProtocolFeeLibrary.PIPS_DENOMINATOR);
    }

    // ---- LPFeeLibrary
    function lp_isDyn(uint24 x) external pure returns (bool) { return LPFeeLibrary.isDynamicFee(x); }
    function lp_isValid(uint24 x) external pure returns (bool) { return LPFeeLibrary.isValid(x); }
    function lp_validate(uint24 x) external pure returns (bool) { LPFeeLibrary.validate(x); return true; }
    function lp_initial(uint24 x) external pure returns (uint24) { return LPFeeLibrary.getInitialLPFee(x); }
    function lp_isOverride(uint24 x) external pure returns (bool) { return LPFeeLibrary.isOverride(x); }
    function lp_remove(uint24 x) external pure returns (uint24) { return LPFeeLibrary.removeOverrideFlag(x); }
    function lp_removeValidate(uint24 x) external pure returns (uint24) { return LPFeeLibrary.removeOverrideFlagAndValidate(x); }
    function lp_consts() external pure returns (uint256, uint256, uint256, uint256) {
        return (LPFeeLibrary.DYNAMIC_FEE_FLAG, LPFeeLibrary.OVERRIDE_FEE_FLAG, LPFeeLibrary.REMOVE_OVERRIDE_MASK,
            LPFeeLibrary.MAX_LP_FEE);
    }
    function fp_consts() external pure returns (uint256, uint256, uint256) {
        return (FixedPoint96.RESOLUTION, FixedPoint96.Q96, FixedPoint128.Q128);
    }

    // ---- exhaustive loops (spec written from the NatSpec formulas, not from the implementation)
    function ex_swapFee(uint16 p) external pure returns (uint256 bad, uint256 firstL) {
        firstL = type(uint256).max;
        for (uint256 l = 0; l <= 1000000; l++) {
            uint24 got = ProtocolFeeLibrary.calculateSwapFee(p, uint24(l));
            // p + ceil(l * (1e6 - p) / 1e6)
            uint256 t = l * (1000000 - uint256(p));
            uint256 e = uint256(p) + (t + 999999) / 1000000;
            if (uint256(got) != e || e > 1000000) { bad++; if (firstL == type(uint256).max) firstL = l; }
        }
    }
    function ex_fee24(uint256 start, uint256 n) external pure returns (uint256 bad, uint256 first) {
        first = type(uint256).max;
        for (uint256 x = start; x < start + n; x++) {
            uint24 f = uint24(x);
            bool ok = ProtocolFeeLibrary.getZeroForOneFee(f) == x % 4096
                && ProtocolFeeLibrary.getOneForZeroFee(f) == x / 4096
                && ProtocolFeeLibrary.isValidProtocolFee(f) == (x % 4096 <= 1000 && x / 4096 <= 1000)
                && LPFeeLibrary.isDynamicFee(f) == (x == 8388608)
                && LPFeeLibrary.isValid(f) == (x <= 1000000)
                && LPFeeLibrary.isOverride(f) == ((x / 4194304) % 2 == 1)
                && uint256(LPFeeLibrary.removeOverrideFlag(f)) == ((x / 4194304) % 2 == 1 ? x - 4194304 : x)
                && TickBitmap_position_ok(int24(int256(x) - 8388608));
            if (!ok) { bad++; if (first == type(uint256).max) first = x; }
        }
    }
    function TickBitmap_position_ok(int24 t) internal pure returns (bool) {
        (int16 w, uint8 b) = TickBitmap.position(t);
        return int256(w) * 256 + int256(uint256(b)) == int256(t) ;
    }

    // ---- TickBitmap (stateful). epoch separates independent scenarios.
    mapping(uint256 => mapping(int16 => uint256)) internal bm;
    uint256 internal epoch;
    function tb_reset() external returns (bool) { epoch++; return true; }
    function tb_flip(int24 t, int24 s) external returns (bool) { bm[epoch].flipTick(t, s); return true; }
    function tb_next(int24 t, int24 s, bool lte) external view returns (int24, bool) {
        return bm[epoch].nextInitializedTickWithinOneWord(t, s, lte);
    }
    function tb_compress(int24 t, int24 s) external pure returns (int24) { return TickBitmap.compress(t, s); }
    function tb_position(int24 t) external pure returns (int16, uint8) { return TickBitmap.position(t); }
    function tb_op(uint256 op, int24 t, int24 s, bool lte) external returns (int24 next, bool init, uint256 word) {
        if (op == 0) epoch++;
        else if (op == 1) bm[epoch].flipTick(t, s);
        else if (op == 2) (next, init) = bm[epoch].nextInitializedTickWithinOneWord(t, s, lte);
        else word = bm[epoch][int16(t)];
    }
    function tb_word(int16 w) external view returns (uint256) { return bm[epoch][w]; }
}
