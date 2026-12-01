// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {FullMath} from "v4/libraries/FullMath.sol";

/// Calls the repository's own FullMath (src/libraries/FullMath.sol, unmodified) and a copy of its text in which one
/// MULMOD word can be replaced. site 22892: mm (FullMath.sol:24); 22921: remainder (:48); 23678: the rounding test (:112).
/// kind 0 flips bit 0, 1 flips bit 255, 2 adds one, 3 subtracts one, 4 writes zero, 5 writes 2^256-1.
contract Harness {
    function lib(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return FullMath.mulDiv(a, b, d);
    }

    function libUp(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return FullMath.mulDivRoundingUp(a, b, d);
    }

    function wrong(uint256 kind, uint256 x) internal pure returns (uint256) {
        unchecked {
            if (kind == 0) return x ^ 1;
            if (kind == 1) return x ^ (1 << 255);
            if (kind == 2) return x + 1;
            if (kind == 3) return x - 1;
            if (kind == 4) return 0;
            return type(uint256).max;
        }
    }

    function copy(uint256 a, uint256 b, uint256 denominator, uint256 site, uint256 kind) public pure returns (uint256 result) {
        unchecked {
            uint256 prod0 = a * b;
            uint256 prod1;
            uint256 mm;
            assembly ("memory-safe") {
                mm := mulmod(a, b, not(0))
            }
            if (site == 22892) mm = wrong(kind, mm);
            assembly ("memory-safe") {
                prod1 := sub(sub(mm, prod0), lt(mm, prod0))
            }
            require(denominator > prod1);
            if (prod1 == 0) {
                assembly ("memory-safe") {
                    result := div(prod0, denominator)
                }
                return result;
            }
            uint256 remainder;
            assembly ("memory-safe") {
                remainder := mulmod(a, b, denominator)
            }
            if (site == 22921) remainder = wrong(kind, remainder);
            assembly ("memory-safe") {
                prod1 := sub(prod1, gt(remainder, prod0))
                prod0 := sub(prod0, remainder)
            }
            uint256 twos = (0 - denominator) & denominator;
            assembly ("memory-safe") {
                denominator := div(denominator, twos)
            }
            assembly ("memory-safe") {
                prod0 := div(prod0, twos)
            }
            assembly ("memory-safe") {
                twos := add(div(sub(0, twos), twos), 1)
            }
            prod0 |= prod1 * twos;
            uint256 inv = (3 * denominator) ^ 2;
            inv *= 2 - denominator * inv;
            inv *= 2 - denominator * inv;
            inv *= 2 - denominator * inv;
            inv *= 2 - denominator * inv;
            inv *= 2 - denominator * inv;
            inv *= 2 - denominator * inv;
            result = prod0 * inv;
            return result;
        }
    }

    function copyUp(uint256 a, uint256 b, uint256 denominator, uint256 site, uint256 kind) public pure returns (uint256 result) {
        unchecked {
            result = copy(a, b, denominator, site, kind);
            uint256 m = mulmod(a, b, denominator);
            if (site == 23678) m = wrong(kind, m);
            if (m != 0) {
                require(++result > 0);
            }
        }
    }
}
