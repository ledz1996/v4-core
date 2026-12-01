// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// H2, method 2 (halmos): src/libraries/SwapMath.sol compiled from the repository against SwapMathFree, a copy that differs
// only in that the word getAmount1Delta returns at SwapMath.sol:68 (w69) and :89 (w89) is a parameter
// (out/swapmathfree.diff). Concrete step inputs are those the four routes of H1 agree on.
import {SwapMath} from "v4/libraries/SwapMath.sol";
import {FullMath} from "v4/libraries/FullMath.sol";
import {SwapMathFreePlant as SwapMathFree} from "./SwapMathFreePlant.sol";

contract BoundsPlantTest {
    uint160 constant P851942 = 249827439116968746553502782595956059949443473610;
    uint160 constant P884709 = 1285674193525225960931428818329612294805955579966;
    uint128 constant L = 111784961187105461123044393390;
    int256 constant R = int256((uint256(1) << 127) - 1);
    uint160 constant CUR5_CURRENT = 249827439116968746553502782595956059949443475023;
    uint160 constant CUR5_TIGHT = 249827439237557179831325954916792054940013940515;

    function _same(uint160 a, uint256 b, uint256 c, uint256 d, uint160 e, uint256 f, uint256 g, uint256 h)
        internal pure returns (bool)
    {
        return a == e && b == f && c == g && d == h;
    }

    // tight s3, step 2: exact input 2^127-1, fee 0, oneForZero from tick 851942 to 884709 at liquidity L
    function check_tight_w69(uint256 w) public pure {
        (uint160 n0, uint256 i0, uint256 o0, uint256 f0) = SwapMath.computeSwapStep(P851942, P884709, L, -R, 0);
        (uint160 n, uint256 i, uint256 o, uint256 f) = SwapMathFree.computeSwapStep(P851942, P884709, L, -R, 0, w, 0);
        bool same = _same(n, i, o, f, n0, i0, o0, f0);
        assert(same == (w > uint256(R)));
        if (!same) assert(n == P884709 && n0 != P884709);
    }

    function _exactOut(uint160 cur, uint24 fee, uint256 w) internal pure {
        (uint160 n0, uint256 i0, uint256 o0, uint256 f0) = SwapMath.computeSwapStep(cur, P851942, L, 1000, fee);
        (uint160 n, uint256 i, uint256 o, uint256 f) = SwapMathFree.computeSwapStep(cur, P851942, L, 1000, fee, 0, w);
        bool same = _same(n, i, o, f, n0, i0, o0, f0);
        assert(same == (w > 1000));
        if (!same) assert(n == P851942 && n0 != P851942);
    }

    function check_current_s5_w89(uint256 w) public pure {
        _exactOut(CUR5_CURRENT, 3000, w);
    }

    function check_tight_s5_w89(uint256 w) public pure {
        _exactOut(CUR5_TIGHT, 0, w);
    }

    // Pool.sol:375 adds amountIn and feeAmount; with fee 3000 the sum is strictly increasing in amountIn, so a wrong amountIn
    // (the word at SwapMath.sol:101) always changes amount0 of the Swap log unless the add overflows (a revert).
    function check_fee_injective(uint256 a, uint256 b) public pure {
        if (a >= b || b > type(uint128).max) return;
        uint256 fa = FullMath.mulDivRoundingUp(a, 3000, 997000);
        uint256 fb = FullMath.mulDivRoundingUp(b, 3000, 997000);
        assert(a + fa < b + fb);
    }
}
