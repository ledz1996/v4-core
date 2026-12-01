// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
// Verifier harness: text of src/libraries/FullMath.sol lines 21-75 copied by script, error e added to mm (line 24).
// Lines 82-99 read only prod0 and denominator, so equal (prod0, denominator) after line 75 gives an equal result.
contract FullMathCut {
    function cut(uint256 a, uint256 b, uint256 denominator, uint256 e) internal pure returns (uint256, uint256, bool narrow) {
        uint256 result;
        unchecked {
            uint256 prod0 = a * b; // Least significant 256 bits of the product
            uint256 prod1; // Most significant 256 bits of the product
            assembly ("memory-safe") {
                let mm := add(mulmod(a, b, not(0)), e)
                prod1 := sub(sub(mm, prod0), lt(mm, prod0))
            }

            // Make sure the result is less than 2**256.
            // Also prevents denominator == 0
            require(denominator > prod1);

            // Handle non-overflow cases, 256 by 256 division
            if (prod1 == 0) {
                assembly ("memory-safe") {
                    result := div(prod0, denominator)
                }
                return (prod0, denominator, false);
            }

            ///////////////////////////////////////////////
            // 512 by 256 division.
            ///////////////////////////////////////////////

            // Make division exact by subtracting the remainder from [prod1 prod0]
            // Compute remainder using mulmod
            uint256 remainder;
            assembly ("memory-safe") {
                remainder := mulmod(a, b, denominator)
            }
            // Subtract 256 bit number from 512 bit number
            assembly ("memory-safe") {
                prod1 := sub(prod1, gt(remainder, prod0))
                prod0 := sub(prod0, remainder)
            }

            // Factor powers of two out of denominator
            // Compute largest power of two divisor of denominator.
            // Always >= 1.
            uint256 twos = (0 - denominator) & denominator;
            // Divide denominator by power of two
            assembly ("memory-safe") {
                denominator := div(denominator, twos)
            }

            // Divide [prod1 prod0] by the factors of two
            assembly ("memory-safe") {
                prod0 := div(prod0, twos)
            }
            // Shift in bits from prod1 into prod0. For this we need
            // to flip `twos` such that it is 2**256 / twos.
            // If twos is zero, then it becomes one
            assembly ("memory-safe") {
                twos := add(div(sub(0, twos), twos), 1)
            }
            prod0 |= prod1 * twos;
            return (prod0, denominator, false);
        }
    }
    function wide(uint256 a, uint256 b, uint256 e) internal pure returns (uint256 p1) {
        unchecked { uint256 p0 = a * b; uint256 mm; assembly { mm := add(mulmod(a, b, not(0)), e) p1 := sub(sub(mm, p0), lt(mm, p0)) } }
    }
    function check_odd(uint256 a, uint256 b, uint256 d, uint256 e) public pure {
        require(d & 1 == 1);
        uint256 t1 = wide(a, b, 0); uint256 t2 = wide(a, b, e);
        require(t1 != 0 && t2 != 0 && d > t1 && d > t2);
        (uint256 x0, uint256 dx,) = cut(a, b, d, 0); (uint256 y0, uint256 dy,) = cut(a, b, d, e);
        assert(x0 == y0 && dx == dy);
    }
    function check_even(uint256 a, uint256 b, uint256 d, uint256 e) public pure {
        require(d & 1 == 0);
        uint256 t1 = wide(a, b, 0); uint256 t2 = wide(a, b, e);
        require(t1 != 0 && t2 != 0 && d > t1 && d > t2);
        (uint256 x0, uint256 dx,) = cut(a, b, d, 0); (uint256 y0, uint256 dy,) = cut(a, b, d, e);
        assert(x0 == y0 && dx == dy);
    }
}
