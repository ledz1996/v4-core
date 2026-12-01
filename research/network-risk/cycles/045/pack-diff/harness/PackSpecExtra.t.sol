// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {LiquidityMath} from "../src/libraries/LiquidityMath.sol";
import {UnsafeMath} from "../src/libraries/UnsafeMath.sol";
import {BitMath} from "../src/libraries/BitMath.sol";
import {SwapMath} from "../src/libraries/SwapMath.sol";

contract PackSpecExtra is Test {
    function addDeltaExt(uint128 x, int128 y) external pure returns (uint128) {
        return LiquidityMath.addDelta(x, y);
    }

    function check_addDelta(uint128 x, int128 y) public view {
        int256 s = int256(uint256(x)) + int256(y);
        bool ok = s >= 0 && s <= int256(uint256(type(uint128).max));
        try this.addDeltaExt(x, y) returns (uint128 z) {
            assert(ok && int256(uint256(z)) == s);
        } catch (bytes memory rd) {
            assert(!ok);
            assert(keccak256(rd) == keccak256(abi.encodeWithSignature("SafeCastOverflow()")));
        }
    }

    function check_divRoundingUp(uint256 x, uint256 y) public pure {
        vm.assume(y != 0);
        uint256 z = UnsafeMath.divRoundingUp(x, y);
        assert(z == x / y + (x % y == 0 ? 0 : 1));
    }

    function check_sqrtPriceTarget(bool z, uint160 next, uint160 lim) public pure {
        uint160 t = SwapMath.getSqrtPriceTarget(z, next, lim);
        // comment: zeroForOne -> max(next, limit); otherwise min(next, limit)
        assert(t == (z ? (next > lim ? next : lim) : (next < lim ? next : lim)));
    }

    function check_msb(uint256 x) public pure {
        vm.assume(x > 0);
        uint8 r = BitMath.mostSignificantBit(x);
        assert(x >> r == 1);
    }

    function check_lsb(uint256 x) public pure {
        vm.assume(x > 0);
        uint8 r = BitMath.leastSignificantBit(x);
        assert((x >> r) & 1 == 1);
        assert(r == 0 || x & ((uint256(1) << r) - 1) == 0);
    }
}

contract PackSpecExtraFuzz is PackSpecExtra {
    function testFuzz_addDelta(uint128 x, int128 y) public view { check_addDelta(x, y); }
    function testFuzz_divRoundingUp(uint256 x, uint256 y) public pure { y = bound(y, 1, type(uint256).max); check_divRoundingUp(x, y); }
    function testFuzz_target(bool z, uint160 a, uint160 b) public pure { check_sqrtPriceTarget(z, a, b); }
    function testFuzz_msb(uint256 x) public pure { x = bound(x, 1, type(uint256).max); check_msb(x); }
    function testFuzz_lsb(uint256 x) public pure { x = bound(x, 1, type(uint256).max); check_lsb(x); }
    function test_bits_exhaustive_pow2() public pure {
        for (uint256 i; i < 256; i++) {
            uint256 p = uint256(1) << i;
            require(BitMath.mostSignificantBit(p) == i && BitMath.leastSignificantBit(p) == i);
            uint256 full = i == 255 ? type(uint256).max : (uint256(1) << (i + 1)) - 1;
            require(BitMath.mostSignificantBit(full) == i && BitMath.leastSignificantBit(full) == 0);
            require(BitMath.leastSignificantBit(type(uint256).max << i) == i);
        }
    }
}
