// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Probe over the internal arithmetic / packing libraries of src/, imported unchanged.
// Every function is external and takes/returns plain ABI types so it can be driven by a raw eth_call
// with a state override (code placed at a scratch address). No constructor, no immutables, storage only
// for the TickBitmap mapping at slot 0.

import {FullMath} from "src/libraries/FullMath.sol";
import {SqrtPriceMath} from "src/libraries/SqrtPriceMath.sol";
import {SwapMath} from "src/libraries/SwapMath.sol";
import {TickMath} from "src/libraries/TickMath.sol";
import {BitMath} from "src/libraries/BitMath.sol";
import {TickBitmap} from "src/libraries/TickBitmap.sol";
import {LiquidityMath} from "src/libraries/LiquidityMath.sol";
import {UnsafeMath} from "src/libraries/UnsafeMath.sol";
import {SafeCast} from "src/libraries/SafeCast.sol";
import {ProtocolFeeLibrary} from "src/libraries/ProtocolFeeLibrary.sol";
import {LPFeeLibrary} from "src/libraries/LPFeeLibrary.sol";
import {Pool} from "src/libraries/Pool.sol";
import {Position} from "src/libraries/Position.sol";
import {CurrencyDelta} from "src/libraries/CurrencyDelta.sol";
import {CurrencyReserves} from "src/libraries/CurrencyReserves.sol";
import {Lock} from "src/libraries/Lock.sol";
import {NonzeroDeltaCount} from "src/libraries/NonzeroDeltaCount.sol";
import {ParseBytes} from "src/libraries/ParseBytes.sol";
import {Hooks} from "src/libraries/Hooks.sol";
import {IHooks} from "src/interfaces/IHooks.sol";
import {BalanceDelta, toBalanceDelta, BalanceDeltaLibrary} from "src/types/BalanceDelta.sol";
import {BeforeSwapDelta, toBeforeSwapDelta, BeforeSwapDeltaLibrary} from "src/types/BeforeSwapDelta.sol";
import {Slot0, Slot0Library} from "src/types/Slot0.sol";
import {Currency, CurrencyLibrary} from "src/types/Currency.sol";

contract SrcProbe {
    using SafeCast for *;
    using Slot0Library for Slot0;
    using BeforeSwapDeltaLibrary for BeforeSwapDelta;
    using ParseBytes for bytes;

    // slot 0 of the probe: the TickBitmap storage mapping used by flip/next below
    mapping(int16 => uint256) internal bitmap;

    // ---------------------------------------------------------------- FullMath
    function mulDiv(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return FullMath.mulDiv(a, b, d);
    }

    function mulDivRoundingUp(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return FullMath.mulDivRoundingUp(a, b, d);
    }

    // ------------------------------------------------------------ SqrtPriceMath
    function getNextSqrtPriceFromAmount0RoundingUp(uint160 sqrtPX96, uint128 liquidity, uint256 amount, bool add)
        external
        pure
        returns (uint160)
    {
        return SqrtPriceMath.getNextSqrtPriceFromAmount0RoundingUp(sqrtPX96, liquidity, amount, add);
    }

    function getNextSqrtPriceFromAmount1RoundingDown(uint160 sqrtPX96, uint128 liquidity, uint256 amount, bool add)
        external
        pure
        returns (uint160)
    {
        return SqrtPriceMath.getNextSqrtPriceFromAmount1RoundingDown(sqrtPX96, liquidity, amount, add);
    }

    function getNextSqrtPriceFromInput(uint160 sqrtPX96, uint128 liquidity, uint256 amountIn, bool zeroForOne)
        external
        pure
        returns (uint160)
    {
        return SqrtPriceMath.getNextSqrtPriceFromInput(sqrtPX96, liquidity, amountIn, zeroForOne);
    }

    function getNextSqrtPriceFromOutput(uint160 sqrtPX96, uint128 liquidity, uint256 amountOut, bool zeroForOne)
        external
        pure
        returns (uint160)
    {
        return SqrtPriceMath.getNextSqrtPriceFromOutput(sqrtPX96, liquidity, amountOut, zeroForOne);
    }

    function getAmount0Delta(uint160 a, uint160 b, uint128 liquidity, bool roundUp) external pure returns (uint256) {
        return SqrtPriceMath.getAmount0Delta(a, b, liquidity, roundUp);
    }

    function absDiff(uint160 a, uint160 b) external pure returns (uint256) {
        return SqrtPriceMath.absDiff(a, b);
    }

    function getAmount1Delta(uint160 a, uint160 b, uint128 liquidity, bool roundUp) external pure returns (uint256) {
        return SqrtPriceMath.getAmount1Delta(a, b, liquidity, roundUp);
    }

    function getAmount0DeltaSigned(uint160 a, uint160 b, int128 liquidity) external pure returns (int256) {
        return SqrtPriceMath.getAmount0Delta(a, b, liquidity);
    }

    function getAmount1DeltaSigned(uint160 a, uint160 b, int128 liquidity) external pure returns (int256) {
        return SqrtPriceMath.getAmount1Delta(a, b, liquidity);
    }

    // ----------------------------------------------------------------- SwapMath
    function computeSwapStep(
        uint160 sqrtPriceCurrentX96,
        uint160 sqrtPriceTargetX96,
        uint128 liquidity,
        int256 amountRemaining,
        uint24 feePips
    ) external pure returns (uint160 sqrtPriceNextX96, uint256 amountIn, uint256 amountOut, uint256 feeAmount) {
        return SwapMath.computeSwapStep(sqrtPriceCurrentX96, sqrtPriceTargetX96, liquidity, amountRemaining, feePips);
    }

    function getSqrtPriceTarget(bool zeroForOne, uint160 sqrtPriceNextX96, uint160 sqrtPriceLimitX96)
        external
        pure
        returns (uint160)
    {
        return SwapMath.getSqrtPriceTarget(zeroForOne, sqrtPriceNextX96, sqrtPriceLimitX96);
    }

    // ----------------------------------------------------------------- TickMath
    function getSqrtPriceAtTick(int24 tick) external pure returns (uint160) {
        return TickMath.getSqrtPriceAtTick(tick);
    }

    function getTickAtSqrtPrice(uint160 sqrtPriceX96) external pure returns (int24) {
        return TickMath.getTickAtSqrtPrice(sqrtPriceX96);
    }

    function maxUsableTick(int24 tickSpacing) external pure returns (int24) {
        return TickMath.maxUsableTick(tickSpacing);
    }

    function minUsableTick(int24 tickSpacing) external pure returns (int24) {
        return TickMath.minUsableTick(tickSpacing);
    }

    // ------------------------------------------------------------------ BitMath
    function mostSignificantBit(uint256 x) external pure returns (uint8) {
        return BitMath.mostSignificantBit(x);
    }

    function leastSignificantBit(uint256 x) external pure returns (uint8) {
        return BitMath.leastSignificantBit(x);
    }

    // --------------------------------------------------------------- TickBitmap
    function compress(int24 tick, int24 tickSpacing) external pure returns (int24) {
        return TickBitmap.compress(tick, tickSpacing);
    }

    function position(int24 tick) external pure returns (int16 wordPos, uint8 bitPos) {
        return TickBitmap.position(tick);
    }

    // flips one tick in the probe's own bitmap (state change; visible only inside one call under eth_call)
    function flipTick(int24 tick, int24 tickSpacing) external {
        TickBitmap.flipTick(bitmap, tick, tickSpacing);
    }

    function nextInitializedTickWithinOneWord(int24 tick, int24 tickSpacing, bool lte)
        external
        view
        returns (int24 next, bool initialized)
    {
        return TickBitmap.nextInitializedTickWithinOneWord(bitmap, tick, tickSpacing, lte);
    }

    // flips a list of ticks, then queries once: one-shot usable from a stateless eth_call
    function flipThenNext(int24[] calldata ticks, int24 tickSpacing, int24 tick, bool lte)
        external
        returns (int24 next, bool initialized, uint256 word0, uint256 wordM1)
    {
        for (uint256 i; i < ticks.length; ++i) {
            TickBitmap.flipTick(bitmap, ticks[i], tickSpacing);
        }
        (next, initialized) = TickBitmap.nextInitializedTickWithinOneWord(bitmap, tick, tickSpacing, lte);
        word0 = bitmap[0];
        wordM1 = bitmap[-1];
    }

    function bitmapWord(int16 wordPos) external view returns (uint256) {
        return bitmap[wordPos];
    }

    // ------------------------------------------------------------ LiquidityMath
    function addDelta(uint128 x, int128 y) external pure returns (uint128) {
        return LiquidityMath.addDelta(x, y);
    }

    // --------------------------------------------------------------- UnsafeMath
    function divRoundingUp(uint256 x, uint256 y) external pure returns (uint256) {
        return UnsafeMath.divRoundingUp(x, y);
    }

    function simpleMulDiv(uint256 a, uint256 b, uint256 d) external pure returns (uint256) {
        return UnsafeMath.simpleMulDiv(a, b, d);
    }

    // ----------------------------------------------------------------- SafeCast
    function toUint160(uint256 x) external pure returns (uint160) {
        return SafeCast.toUint160(x);
    }

    function toUint128FromUint256(uint256 x) external pure returns (uint128) {
        return SafeCast.toUint128(x);
    }

    function toUint128FromInt128(int128 x) external pure returns (uint128) {
        return SafeCast.toUint128(x);
    }

    function toInt128FromInt256(int256 x) external pure returns (int128) {
        return SafeCast.toInt128(x);
    }

    function toInt256(uint256 x) external pure returns (int256) {
        return SafeCast.toInt256(x);
    }

    function toInt128FromUint256(uint256 x) external pure returns (int128) {
        return SafeCast.toInt128(x);
    }

    // ---------------------------------------------- ProtocolFeeLibrary / LPFeeLibrary
    function getZeroForOneFee(uint24 self) external pure returns (uint16) {
        return ProtocolFeeLibrary.getZeroForOneFee(self);
    }

    function getOneForZeroFee(uint24 self) external pure returns (uint16) {
        return ProtocolFeeLibrary.getOneForZeroFee(self);
    }

    function isValidProtocolFee(uint24 self) external pure returns (bool) {
        return ProtocolFeeLibrary.isValidProtocolFee(self);
    }

    function calculateSwapFee(uint16 self, uint24 lpFee) external pure returns (uint24) {
        return ProtocolFeeLibrary.calculateSwapFee(self, lpFee);
    }

    function isDynamicFee(uint24 self) external pure returns (bool) {
        return LPFeeLibrary.isDynamicFee(self);
    }

    function isValidLPFee(uint24 self) external pure returns (bool) {
        return LPFeeLibrary.isValid(self);
    }

    function validateLPFee(uint24 self) external pure {
        LPFeeLibrary.validate(self);
    }

    function getInitialLPFee(uint24 self) external pure returns (uint24) {
        return LPFeeLibrary.getInitialLPFee(self);
    }

    function isOverride(uint24 self) external pure returns (bool) {
        return LPFeeLibrary.isOverride(self);
    }

    function removeOverrideFlag(uint24 self) external pure returns (uint24) {
        return LPFeeLibrary.removeOverrideFlag(self);
    }

    function removeOverrideFlagAndValidate(uint24 self) external pure returns (uint24) {
        return LPFeeLibrary.removeOverrideFlagAndValidate(self);
    }

    // --------------------------------------------------------------------- Pool
    function tickSpacingToMaxLiquidityPerTick(int24 tickSpacing) external pure returns (uint128) {
        return Pool.tickSpacingToMaxLiquidityPerTick(tickSpacing);
    }

    // ------------------------------------------------------------- BalanceDelta
    function toBalanceDeltaRaw(int128 a0, int128 a1) external pure returns (int256) {
        return BalanceDelta.unwrap(toBalanceDelta(a0, a1));
    }

    function balanceDeltaAdd(int256 a, int256 b) external pure returns (int256) {
        return BalanceDelta.unwrap(BalanceDelta.wrap(a) + BalanceDelta.wrap(b));
    }

    function balanceDeltaSub(int256 a, int256 b) external pure returns (int256) {
        return BalanceDelta.unwrap(BalanceDelta.wrap(a) - BalanceDelta.wrap(b));
    }

    function balanceDeltaAmount0(int256 d) external pure returns (int128) {
        return BalanceDelta.wrap(d).amount0();
    }

    function balanceDeltaAmount1(int256 d) external pure returns (int128) {
        return BalanceDelta.wrap(d).amount1();
    }

    function toBeforeSwapDeltaRaw(int128 s, int128 u) external pure returns (int256) {
        return BeforeSwapDelta.unwrap(toBeforeSwapDelta(s, u));
    }

    function beforeSwapSpecified(int256 d) external pure returns (int128) {
        return BeforeSwapDelta.wrap(d).getSpecifiedDelta();
    }

    function beforeSwapUnspecified(int256 d) external pure returns (int128) {
        return BeforeSwapDelta.wrap(d).getUnspecifiedDelta();
    }

    // -------------------------------------------------------------------- Slot0
    function slot0SqrtPriceX96(bytes32 p) external pure returns (uint160) {
        return Slot0.wrap(p).sqrtPriceX96();
    }

    function slot0Tick(bytes32 p) external pure returns (int24) {
        return Slot0.wrap(p).tick();
    }

    function slot0ProtocolFee(bytes32 p) external pure returns (uint24) {
        return Slot0.wrap(p).protocolFee();
    }

    function slot0LpFee(bytes32 p) external pure returns (uint24) {
        return Slot0.wrap(p).lpFee();
    }

    function slot0SetSqrtPriceX96(bytes32 p, uint160 v) external pure returns (bytes32) {
        return Slot0.unwrap(Slot0.wrap(p).setSqrtPriceX96(v));
    }

    function slot0SetTick(bytes32 p, int24 v) external pure returns (bytes32) {
        return Slot0.unwrap(Slot0.wrap(p).setTick(v));
    }

    function slot0SetProtocolFee(bytes32 p, uint24 v) external pure returns (bytes32) {
        return Slot0.unwrap(Slot0.wrap(p).setProtocolFee(v));
    }

    function slot0SetLpFee(bytes32 p, uint24 v) external pure returns (bytes32) {
        return Slot0.unwrap(Slot0.wrap(p).setLpFee(v));
    }

    // ----------------------------------------------------------------- Position
    function calculatePositionKey(address owner, int24 tickLower, int24 tickUpper, bytes32 salt)
        external
        pure
        returns (bytes32)
    {
        return Position.calculatePositionKey(owner, tickLower, tickUpper, salt);
    }

    // ------------------------------------------------------------ CurrencyDelta
    function computeDeltaSlot(address target, address currency) external pure returns (bytes32) {
        return CurrencyDelta._computeSlot(target, Currency.wrap(currency));
    }

    // ---------------------------------------------------- misc helpers (cheap)
    function currencyToId(address c) external pure returns (uint256) {
        return CurrencyLibrary.toId(Currency.wrap(c));
    }

    function currencyFromId(uint256 id) external pure returns (address) {
        return Currency.unwrap(CurrencyLibrary.fromId(id));
    }

    function hasPermission(address hook, uint160 flag) external pure returns (bool) {
        return Hooks.hasPermission(IHooks(hook), flag);
    }

    function isValidHookAddress(address hook, uint24 fee) external pure returns (bool) {
        return Hooks.isValidHookAddress(IHooks(hook), fee);
    }

    function parseSelector(bytes memory b) external pure returns (bytes4) {
        return b.parseSelector();
    }

    function parseFee(bytes memory b) external pure returns (uint24) {
        return b.parseFee();
    }

    function parseReturnDelta(bytes memory b) external pure returns (int256) {
        return b.parseReturnDelta();
    }

    function transientSlots() external pure returns (bytes32 isUnlocked, bytes32 nonzeroCount, bytes32 reservesOf, bytes32 syncedCurrency) {
        return (Lock.IS_UNLOCKED_SLOT, NonzeroDeltaCount.NONZERO_DELTA_COUNT_SLOT, CurrencyReserves.RESERVES_OF_SLOT, CurrencyReserves.CURRENCY_SLOT);
    }
}
