// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;
// Cycle 47 coverage-map: tests that close money-path gaps in the repository's own suite.
// Copy to tree*/test/GapTests.t.sol and run: forge test --match-path test/GapTests.t.sol [--isolate]
import {Test} from "forge-std/Test.sol";
import {Deployers} from "./utils/Deployers.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {ActionsRouter, Actions} from "../src/test/ActionsRouter.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {ModifyLiquidityParams} from "../src/types/PoolOperation.sol";
import {BalanceDelta} from "../src/types/BalanceDelta.sol";
import {SqrtPriceMath} from "../src/libraries/SqrtPriceMath.sol";
import {TickMath} from "../src/libraries/TickMath.sol";
import {Position} from "../src/libraries/Position.sol";
import {FullMath} from "../src/libraries/FullMath.sol";

contract GapTests is Test, Deployers {
    using TransientStateLibrary for IPoolManager;

    function setUp() public {
        initializeManagerRoutersAndPoolsWithLiq(IHooks(address(0)));
    }

    // G1: take without paying must revert CurrencyNotSettled (kills deletion of PoolManager.sol:112)
    function test_gap_takeWithoutSettle_reverts() public {
        Actions[] memory a = new Actions[](1);
        bytes[] memory p = new bytes[](1);
        a[0] = Actions.TAKE;
        uint256 amt = currency0.balanceOf(address(manager)) / 2;
        assertGt(amt, 0);
        p[0] = abi.encode(currency0, address(this), int128(int256(amt)));
        uint256 before = currency0.balanceOf(address(this));
        vm.expectRevert(IPoolManager.CurrencyNotSettled.selector);
        actionsRouter.executeActions(a, p);
        assertEq(currency0.balanceOf(address(this)), before);
    }

    // G2: a second settle() after one sync+transfer must not credit twice (kills deletion of PoolManager.sol:361)
    function test_gap_doubleSettle_creditsOnce() public {
        uint256 amt = 1e18;
        Actions[] memory a = new Actions[](5);
        bytes[] memory p = new bytes[](5);
        a[0] = Actions.SYNC; p[0] = abi.encode(currency0);
        a[1] = Actions.TRANSFER_FROM; p[1] = abi.encode(currency0, address(this), address(manager), amt);
        a[2] = Actions.SETTLE; p[2] = "";
        a[3] = Actions.SETTLE; p[3] = "";
        a[4] = Actions.ASSERT_DELTA_EQUALS; p[4] = abi.encode(currency0, address(actionsRouter), int256(amt));
        MockERC20(Currency.unwrap(currency0)).approve(address(actionsRouter), type(uint256).max);
        // the router must end with zero deltas, so expect the CurrencyNotSettled revert after the assertion passes
        vm.expectRevert(IPoolManager.CurrencyNotSettled.selector);
        actionsRouter.executeActions(a, p);
    }


    // G4: liquidity removal must round payouts down (kills SqrtPriceMath.sol:268 and :285 rounding inversions)
    function test_gap_removeRoundsDown(int24 tA, int24 tB, uint128 liq) public pure {
        tA = int24(bound(tA, -800000, 800000)); tB = int24(bound(tB, -800000, 800000));
        vm.assume(tA != tB); liq = uint128(bound(liq, 1, type(uint64).max));
        uint160 a = TickMath.getSqrtPriceAtTick(tA); uint160 b = TickMath.getSqrtPriceAtTick(tB);
        assertEq(SqrtPriceMath.getAmount0Delta(a, b, -int128(liq)), int256(SqrtPriceMath.getAmount0Delta(a, b, liq, false)));
        assertEq(SqrtPriceMath.getAmount1Delta(a, b, -int128(liq)), int256(SqrtPriceMath.getAmount1Delta(a, b, liq, false)));
    }

    // G5: fees owed must round down (kills Position.sol:94 rounding inversion)
    function test_gap_feesRoundDown(uint256 growth, uint128 liq) public {
        uint128 L = uint128(bound(liq, 1, 1 << 126)); growth = bound(growth, 1, type(uint160).max);
        PositionHolder h = new PositionHolder();
        h.update(int128(L), 0, 0);
        (uint256 f0,) = h.update(0, growth, growth);
        assertEq(f0, FullMath.mulDiv(growth, L, 1 << 128));
    }

    // G6: an out-of-range position whose upper tick equals the current tick earns nothing from a donation (kills Pool.sol:501 >= -> >)
    function test_gap_outOfRangeAtUpperEarnsNothing() public {
        ModifyLiquidityParams memory p = ModifyLiquidityParams({tickLower: -60, tickUpper: 0, liquidityDelta: 1e18, salt: bytes32(uint256(7))});
        modifyLiquidityRouter.modifyLiquidity(key, p, ZERO_BYTES);
        donateRouter.donate(key, 1e18, 1e18, ZERO_BYTES);
        p.liquidityDelta = 0;
        BalanceDelta fees = modifyLiquidityRouter.modifyLiquidity(key, p, ZERO_BYTES);
        assertEq(fees.amount0(), 0, "fees0 to out-of-range LP");
        assertEq(fees.amount1(), 0, "fees1 to out-of-range LP");
    }

    // G3: manager must be locked again after unlock returns, inside the same transaction (kills deletion of PoolManager.sol:113 under --isolate)
    function test_gap_lockedAfterUnlock_sameTx() public {
        SameTxProbe probe = new SameTxProbe(manager, actionsRouter);
        assertFalse(probe.run(), "still unlocked after unlock() returned");
    }
}

contract SameTxProbe {
    using TransientStateLibrary for IPoolManager;
    IPoolManager m; ActionsRouter r;
    constructor(IPoolManager _m, ActionsRouter _r) { m = _m; r = _r; }
    function run() external returns (bool unlockedAfter) {
        Actions[] memory a = new Actions[](1);
        bytes[] memory p = new bytes[](1);
        a[0] = Actions.ASSERT_NONZERO_DELTA_COUNT_EQUALS; p[0] = abi.encode(uint256(0));
        r.executeActions(a, p);
        unlockedAfter = m.isUnlocked();
    }
}

contract PositionHolder {
    using Position for Position.State;
    Position.State st;
    function update(int128 d, uint256 g0, uint256 g1) external returns (uint256, uint256) { return st.update(d, g0, g1); }
}
