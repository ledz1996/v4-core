// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
// Lemma for src/libraries/FullMath.sol:59 and :73. For odd d the multiplier of prod1 at :75 is 0,
// for even nonzero d it is 2^256/twos (nonzero). Expressions copied from those lines.
contract TwosLemma {
    function mult(uint256 denominator) internal pure returns (uint256 twos) {
        unchecked {
            twos = (0 - denominator) & denominator;
            assembly ("memory-safe") { twos := add(div(sub(0, twos), twos), 1) }
        }
    }
    function check_odd_zero(uint256 d) public pure { require(d & 1 == 1); assert(mult(d) == 0); }
    function check_even_nonzero(uint256 d) public pure { require(d != 0 && d & 1 == 0); assert(mult(d) != 0); }
    // prod0 after :67 is prod0 - remainder divided by twos; for odd d twos == 1 so it is prod0 - remainder.
    function check_odd_twos_one(uint256 d) public pure { require(d & 1 == 1); unchecked { assert(((0 - d) & d) == 1); } }
}
