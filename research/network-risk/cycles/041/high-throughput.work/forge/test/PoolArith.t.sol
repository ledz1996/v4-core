// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import {TickMath} from "v4/libraries/TickMath.sol";
import {SwapMath} from "v4/libraries/SwapMath.sol";
import {SqrtPriceMath} from "v4/libraries/SqrtPriceMath.sol";
/// The amounts quoted for the Monad pool, computed by the repository's own libraries (pure calls, no pool, no state).
contract PoolArith {
    uint128 constant L = 3340265053676744585543341880047909;
    function test_values() external pure {
        uint160 pa = TickMath.getSqrtPriceAtTick(760950);
        uint160 pt = TickMath.getSqrtPriceAtTick(783270);
        require(pa == 2641634622765305572895069852500936164017434120 && pt == 8063454837426325577957534519804338212921369793 && TickMath.getSqrtPriceAtTick(887220) == 1457652066949847389969617340386294118487833376468, "prices");
        require(SqrtPriceMath.getAmount1Delta(pa, pt, L, true) == 228584331828846172729349658593674025944730919948065, "amount1 to the word end");
        require(SqrtPriceMath.getAmount0Delta(pa, pt, L, false) == 67361495465799570, "amount0 to the word end");
        (uint160 n, uint256 ain, uint256 aout, uint256 fee) = SwapMath.computeSwapStep(pa, pt, L, -1000000, 9000);
        require(n == 2641634622765305572895069852500936164017434143 && ain == 991000 && aout == 0 && fee == 9000, "exact input of 1 USDT0 at tick 760950");
        (n, ain, aout, fee) = SwapMath.computeSwapStep(pt, pa, L, 57118198608, 9000);
        require(n == 8063454837426325577957534519804338212920014999 && ain == 1 && aout == 57118198608 && fee == 1, "exact output of the balance from tick 783270");
        (n, ain, aout, fee) = SwapMath.computeSwapStep(TickMath.getSqrtPriceAtTick(-322901), TickMath.getSqrtPriceAtTick(-322560), 0, -1000000, 9000);
        require(n == 7851061355080122170731 && ain == 0 && aout == 0 && fee == 0, "a step with zero liquidity is free");
    }
}
