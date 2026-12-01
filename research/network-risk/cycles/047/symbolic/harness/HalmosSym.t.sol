// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// halmos jobs on the COMPILED library code (default profile) for the three functions cycle 45 could not finish.
// Specs are written from first principles (division characterised by multiplication), not from the code.
// check_NEG_* run the same spec on a private copy of the function with one planted fault and must fail.

import {ProtocolFeeLibrary} from "../src/libraries/ProtocolFeeLibrary.sol";
import {Pool} from "../src/libraries/Pool.sol";
import {TickBitmap} from "../src/libraries/TickBitmap.sol";

library Mut {
    function compressLt(int24 tick, int24 tickSpacing) internal pure returns (int24 compressed) {
        assembly ("memory-safe") {
            tick := signextend(2, tick)
            tickSpacing := signextend(2, tickSpacing)
            compressed := sub(sdiv(tick, tickSpacing), lt(smod(tick, tickSpacing), 0)) // planted: lt for slt
        }
    }

    function mlptNoPlus1(int24 tickSpacing) internal pure returns (uint128 result) {
        int24 MAX_TICK = 887272;
        int24 MIN_TICK = -887272;
        assembly ("memory-safe") {
            tickSpacing := signextend(2, tickSpacing)
            let minTick := sub(sdiv(MIN_TICK, tickSpacing), slt(smod(MIN_TICK, tickSpacing), 0))
            let maxTick := sdiv(MAX_TICK, tickSpacing)
            let numTicks := sub(maxTick, minTick) // planted: missing +1
            result := div(sub(shl(128, 1), 1), numTicks)
        }
    }

    function swapFeeMask(uint16 self, uint24 lpFee) internal pure returns (uint24 swapFee) {
        assembly ("memory-safe") {
            self := and(self, 0xff) // planted: 8-bit mask
            lpFee := and(lpFee, 0xffffff)
            let numerator := mul(self, lpFee)
            swapFee := sub(add(self, lpFee), div(numerator, 1000000))
        }
    }
}

contract HalmosSym {
    uint256 constant E = 1_000_000;

    function _feeSpec(uint256 p, uint256 l, uint256 c) internal pure {
        uint256 X = p * E + l * (E - p);
        assert(c * E >= X);
        assert(c == 0 || (c - 1) * E < X);
        assert(c <= E);
        assert(c >= p);
    }

    function check_swapFee(uint16 p, uint24 l) public pure {
        if (p > 1000 || l > E) return;
        _feeSpec(p, l, ProtocolFeeLibrary.calculateSwapFee(p, l));
    }

    function check_NEG_swapFee(uint16 p, uint24 l) public pure {
        if (p > 1000 || l > E) return;
        _feeSpec(p, l, Mut.swapFeeMask(p, l));
    }

    function _mlptSpec(int24 ts, uint256 r) internal pure {
        uint256 s = uint256(int256(ts));
        uint256 fl = 887272 / s;
        uint256 ce = (887272 + s - 1) / s;
        uint256 usable = 2 * fl + 1; // compressed ticks c with c*ts in [MIN_TICK, MAX_TICK]
        assert(usable * r <= type(uint128).max);
        assert(r == type(uint128).max / (fl + ce + 1)); // the comment's formula: floor(MIN/ts) = -ceil(MAX/ts)
    }

    function check_mlpt(int24 ts) public pure {
        if (ts < 1 || ts > 32767) return;
        _mlptSpec(ts, Pool.tickSpacingToMaxLiquidityPerTick(ts));
    }

    function check_NEG_mlpt(int24 ts) public pure {
        if (ts < 1 || ts > 32767) return;
        _mlptSpec(ts, Mut.mlptNoPlus1(ts));
    }

    function _compressSpec(int24 t, int24 s, int24 c) internal pure {
        int256 q = c;
        assert(q * s <= t);
        assert(int256(t) < (q + 1) * s);
    }

    function check_compress(int24 t, int24 s) public pure {
        if (s < 1 || s > 32767) return;
        _compressSpec(t, s, TickBitmap.compress(t, s));
    }

    function check_NEG_compress(int24 t, int24 s) public pure {
        if (s < 1 || s > 32767) return;
        _compressSpec(t, s, Mut.compressLt(t, s));
    }
}
