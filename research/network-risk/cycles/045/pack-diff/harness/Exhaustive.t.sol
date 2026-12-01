// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {Pool} from "../src/libraries/Pool.sol";
import {TickBitmap} from "../src/libraries/TickBitmap.sol";
import {TickMath} from "../src/libraries/TickMath.sol";
import {ProtocolFeeLibrary} from "../src/libraries/ProtocolFeeLibrary.sol";

contract Exhaustive is Test {
    using ProtocolFeeLibrary for uint16;

    // every legal tick spacing
    function test_exh_maxLiqPerTick() public pure {
        for (int24 ts = 1; ts <= 32767; ts++) {
            int24 minTick = TickMath.MIN_TICK / ts;
            if (TickMath.MIN_TICK % ts != 0) minTick--;
            int24 maxTick = TickMath.MAX_TICK / ts;
            uint24 numTicks = uint24(maxTick - minTick + 1);
            require(Pool.tickSpacingToMaxLiquidityPerTick(ts) == type(uint128).max / numTicks, "maxLiq");
        }
    }

    // every usable tick, several spacings
    function test_exh_compress_position() public pure {
        int24[5] memory sp = [int24(1), 10, 60, 200, 32767];
        for (uint256 k; k < 5; k++) {
            int24 ts = sp[k];
            for (int24 t = TickMath.MIN_TICK; t <= TickMath.MAX_TICK; t += (ts == 1 ? int24(1) : int24(7))) {
                int24 c = TickBitmap.compress(t, ts);
                int24 q = t / ts;
                if (t < 0 && t % ts != 0) q--;
                require(c == q, "compress");
                (int16 w, uint8 b) = TickBitmap.position(c);
                require(int256(w) == int256(c) >> 8 && uint256(b) == uint256(uint24(c)) & 0xff, "position");
            }
        }
    }

    // swap fee formula over every protocol fee (0..1000) and a dense grid of lp fees incl. boundaries
    function test_exh_swapFee() public pure {
        for (uint16 pf = 0; pf <= 1000; pf++) {
            for (uint24 lf = 0; lf <= 1000000; lf += (lf < 2000 || lf > 998000 ? 1 : 997)) {
                uint256 ref = uint256(pf) + lf - (uint256(pf) * lf / 1000000);
                require(pf.calculateSwapFee(lf) == ref, "swapFee");
            }
        }
    }
}
