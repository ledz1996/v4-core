// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Exhaustive check of the COMPILED Pool.tickSpacingToMaxLiquidityPerTick over its whole domain (tickSpacing in
// [1, 32767], PoolManager.sol:119-120) against the spec in HalmosSym._mlptSpec. MLPT_FAULT=1 runs the planted
// missing-+1 copy instead (negative control).
import {Test} from "forge-std/Test.sol";
import {Pool} from "../src/libraries/Pool.sol";
import {Mut} from "./HalmosSym.t.sol";

contract MlptExhaustiveTest is Test {
    function test_mlpt_all() public {
        bool f = vm.envOr("MLPT_FAULT", uint256(0)) == 1;
        uint256 bad;
        for (int24 ts = 1; ts <= 32767; ts++) {
            uint256 r = f ? Mut.mlptNoPlus1(ts) : Pool.tickSpacingToMaxLiquidityPerTick(ts);
            uint256 s = uint256(int256(ts));
            uint256 fl = 887272 / s;
            uint256 ce = (887272 + s - 1) / s;
            if ((2 * fl + 1) * r > type(uint128).max || r != type(uint128).max / (fl + ce + 1)) bad++;
        }
        emit log_named_uint("cases", 32767);
        emit log_named_uint("bad", bad);
        assertEq(bad, 0);
    }
}
