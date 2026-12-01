// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

// Specification checks for the custom types and bit-packing routines.
// Each check_* is a halmos symbolic property; each testFuzz_* runs the same property under forge fuzz.
// References are written in plain high-level Solidity from the NatSpec/comments of the target file.

import {Test} from "forge-std/Test.sol";
import {BalanceDelta, toBalanceDelta, BalanceDeltaLibrary} from "../src/types/BalanceDelta.sol";
import {BeforeSwapDelta, toBeforeSwapDelta, BeforeSwapDeltaLibrary} from "../src/types/BeforeSwapDelta.sol";
import {Slot0, Slot0Library} from "../src/types/Slot0.sol";
import {Currency, CurrencyLibrary} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {PoolId, PoolIdLibrary} from "../src/types/PoolId.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {CurrencyDelta} from "../src/libraries/CurrencyDelta.sol";
import {Position} from "../src/libraries/Position.sol";
import {ParseBytes} from "../src/libraries/ParseBytes.sol";
import {ProtocolFeeLibrary} from "../src/libraries/ProtocolFeeLibrary.sol";
import {LPFeeLibrary} from "../src/libraries/LPFeeLibrary.sol";
import {TickBitmap} from "../src/libraries/TickBitmap.sol";
import {Pool} from "../src/libraries/Pool.sol";
import {Hooks} from "../src/libraries/Hooks.sol";
import {SafeCast} from "../src/libraries/SafeCast.sol";
import {TickMath} from "../src/libraries/TickMath.sol";
import {StateLibrary} from "../src/libraries/StateLibrary.sol";

contract PackSpec is Test {
    using BalanceDeltaLibrary for BalanceDelta;
    using BeforeSwapDeltaLibrary for BeforeSwapDelta;
    using ParseBytes for bytes;
    using ProtocolFeeLibrary for uint24;
    using ProtocolFeeLibrary for uint16;
    using LPFeeLibrary for uint24;
    using Hooks for IHooks;

    // ---------- reference decoders (plain Solidity) ----------
    function refHi(int256 x) internal pure returns (int128) {
        return int128(x >> 128); // arithmetic shift: upper 128 bits as signed
    }

    function refLo(int256 x) internal pure returns (int128) {
        return int128(uint128(uint256(x))); // lower 128 bits reinterpreted as signed
    }

    function refPack(int128 hi, int128 lo) internal pure returns (int256) {
        return int256((uint256(uint128(hi)) << 128) | uint256(uint128(lo)));
    }

    // ========== BalanceDelta ==========
    function check_bd_pack(int128 a0, int128 a1) public pure {
        BalanceDelta d = toBalanceDelta(a0, a1);
        assert(BalanceDelta.unwrap(d) == refPack(a0, a1));
        assert(d.amount0() == a0);
        assert(d.amount1() == a1);
    }

    // dirty high bits on int128 arguments (what a caller of the free function could pass via assembly)
    function check_bd_pack_dirty(uint256 r0, uint256 r1) public pure {
        int128 a0;
        int128 a1;
        assembly {
            a0 := r0
            a1 := r1
        }
        int256 d = BalanceDelta.unwrap(toBalanceDelta(a0, a1));
        // spec: the packed result is determined by the int128 values only
        assert(d == refPack(int128(int256(uint256(uint128(r0)) << 128) >> 128), int128(uint128(r1))));
    }

    function check_bd_getters(int256 x) public pure {
        BalanceDelta d = BalanceDelta.wrap(x);
        assert(d.amount0() == refHi(x));
        assert(d.amount1() == refLo(x));
        // returned values must be clean int128 when widened
        int256 w0 = d.amount0();
        int256 w1 = d.amount1();
        assert(w0 == int256(refHi(x)));
        assert(w1 == int256(refLo(x)));
    }

    function bdAdd(int256 a, int256 b) external pure returns (int256) {
        return BalanceDelta.unwrap(BalanceDelta.wrap(a) + BalanceDelta.wrap(b));
    }

    function bdSub(int256 a, int256 b) external pure returns (int256) {
        return BalanceDelta.unwrap(BalanceDelta.wrap(a) - BalanceDelta.wrap(b));
    }

    function inI128(int256 v) internal pure returns (bool) {
        return v >= type(int128).min && v <= type(int128).max;
    }

    function check_bd_add(int256 a, int256 b) public view {
        int256 s0 = int256(refHi(a)) + int256(refHi(b));
        int256 s1 = int256(refLo(a)) + int256(refLo(b));
        bool ok = inI128(s0) && inI128(s1);
        try this.bdAdd(a, b) returns (int256 r) {
            assert(ok);
            assert(r == refPack(int128(s0), int128(s1)));
        } catch {
            assert(!ok);
        }
    }

    function check_bd_sub(int256 a, int256 b) public view {
        int256 s0 = int256(refHi(a)) - int256(refHi(b));
        int256 s1 = int256(refLo(a)) - int256(refLo(b));
        bool ok = inI128(s0) && inI128(s1);
        try this.bdSub(a, b) returns (int256 r) {
            assert(ok);
            assert(r == refPack(int128(s0), int128(s1)));
        } catch {
            assert(!ok);
        }
    }

    function check_bd_eq(int256 a, int256 b) public pure {
        assert((BalanceDelta.wrap(a) == BalanceDelta.wrap(b)) == (a == b));
        assert((BalanceDelta.wrap(a) != BalanceDelta.wrap(b)) == (a != b));
    }

    // ========== BeforeSwapDelta ==========
    function check_bsd(int128 s, int128 u, int256 x) public pure {
        BeforeSwapDelta d = toBeforeSwapDelta(s, u);
        assert(BeforeSwapDelta.unwrap(d) == refPack(s, u));
        assert(d.getSpecifiedDelta() == s);
        assert(d.getUnspecifiedDelta() == u);
        BeforeSwapDelta e = BeforeSwapDelta.wrap(x);
        assert(e.getSpecifiedDelta() == refHi(x));
        assert(e.getUnspecifiedDelta() == refLo(x));
    }

    // ========== Slot0 ==========
    // Layout (comment): 24 bits empty | 24 lpFee | 12 protocolFee 1->0 | 12 protocolFee 0->1 | 24 tick | 160 sqrtPriceX96
    function f(bytes32 p, uint256 off, uint256 width) internal pure returns (uint256) {
        return (uint256(p) >> off) & ((uint256(1) << width) - 1);
    }

    function check_slot0_getters(bytes32 p) public pure {
        Slot0 s = Slot0.wrap(p);
        assert(uint256(s.sqrtPriceX96()) == f(p, 0, 160));
        assert(int256(s.tick()) == int256(int24(uint24(f(p, 160, 24)))));
        assert(uint256(s.protocolFee()) == f(p, 184, 24));
        assert(uint256(s.lpFee()) == f(p, 208, 24));
        assert(uint256(uint24(s.protocolFee()).getZeroForOneFee()) == f(p, 184, 12));
        assert(uint256(uint24(s.protocolFee()).getOneForZeroFee()) == f(p, 196, 12));
    }

    function others(bytes32 a, bytes32 b, uint256 off, uint256 width) internal pure returns (bool) {
        uint256 m = ((uint256(1) << width) - 1) << off;
        return (uint256(a) & ~m) == (uint256(b) & ~m);
    }

    function check_slot0_setters(bytes32 p, uint160 sp, int24 t, uint24 pf, uint24 lf) public pure {
        Slot0 s = Slot0.wrap(p);
        Slot0 r;
        r = s.setSqrtPriceX96(sp);
        assert(r.sqrtPriceX96() == sp && others(Slot0.unwrap(r), p, 0, 160));
        r = s.setTick(t);
        assert(r.tick() == t && others(Slot0.unwrap(r), p, 160, 24));
        r = s.setProtocolFee(pf);
        assert(r.protocolFee() == pf && others(Slot0.unwrap(r), p, 184, 24));
        r = s.setLpFee(lf);
        assert(r.lpFee() == lf && others(Slot0.unwrap(r), p, 208, 24));
    }

    // dirty high bits in the typed setter argument must not leak into neighbouring fields
    function check_slot0_setters_dirty(bytes32 p, uint256 x) public pure {
        Slot0 s = Slot0.wrap(p);
        uint160 sp;
        int24 t;
        uint24 pf;
        uint24 lf;
        assembly {
            sp := x
            t := x
            pf := x
            lf := x
        }
        assert(others(Slot0.unwrap(s.setSqrtPriceX96(sp)), p, 0, 160));
        assert(f(Slot0.unwrap(s.setSqrtPriceX96(sp)), 0, 160) == x & ((1 << 160) - 1));
        assert(others(Slot0.unwrap(s.setTick(t)), p, 160, 24));
        assert(f(Slot0.unwrap(s.setTick(t)), 160, 24) == x & 0xffffff);
        assert(others(Slot0.unwrap(s.setProtocolFee(pf)), p, 184, 24));
        assert(f(Slot0.unwrap(s.setProtocolFee(pf)), 184, 24) == x & 0xffffff);
        assert(others(Slot0.unwrap(s.setLpFee(lf)), p, 208, 24));
        assert(f(Slot0.unwrap(s.setLpFee(lf)), 208, 24) == x & 0xffffff);
    }

    // StateLibrary.getSlot0 decoding must agree with Slot0Library (same word)
    function check_statelib_slot0_decode(bytes32 data) public pure {
        uint160 sqrtPriceX96;
        int24 tick;
        uint24 protocolFee;
        uint24 lpFee;
        assembly ("memory-safe") {
            sqrtPriceX96 := and(data, 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF)
            tick := signextend(2, shr(160, data))
            protocolFee := and(shr(184, data), 0xFFFFFF)
            lpFee := and(shr(208, data), 0xFFFFFF)
        }
        Slot0 s = Slot0.wrap(data);
        assert(sqrtPriceX96 == s.sqrtPriceX96() && tick == s.tick() && protocolFee == s.protocolFee() && lpFee == s.lpFee());
    }

    // ========== CurrencyDelta slot ==========
    function check_currencyDelta_slot(uint256 t, uint256 c) public pure {
        address target;
        Currency cur;
        assembly {
            target := t
            cur := c
        }
        bytes32 got = CurrencyDelta._computeSlot(target, cur);
        assert(got == keccak256(abi.encode(address(uint160(t)), address(uint160(c)))));
    }

    function check_currencyDelta_distinct(address t1, address c1, address t2, address c2) public pure {
        bytes32 a = CurrencyDelta._computeSlot(t1, Currency.wrap(c1));
        bytes32 b = CurrencyDelta._computeSlot(t2, Currency.wrap(c2));
        if (t1 != t2 || c1 != c2) assert(a != b);
    }

    // TransientStateLibrary.currencyDelta key computation (copied assembly) equals CurrencyDelta slot
    function check_transientlib_key(uint256 t, uint256 c) public pure {
        address target;
        Currency currency;
        assembly {
            target := t
            currency := c
        }
        bytes32 key;
        assembly ("memory-safe") {
            mstore(0, and(target, 0xffffffffffffffffffffffffffffffffffffffff))
            mstore(32, and(currency, 0xffffffffffffffffffffffffffffffffffffffff))
            key := keccak256(0, 64)
        }
        assert(key == CurrencyDelta._computeSlot(target, currency));
    }

    // ========== Position key ==========
    function check_positionKey(address owner, int24 tl, int24 tu, bytes32 salt) public pure {
        bytes32 k = Position.calculatePositionKey(owner, tl, tu, salt);
        assert(k == keccak256(abi.encodePacked(owner, tl, tu, salt)));
    }

    function check_positionKey_dirty(uint256 o, uint256 a, uint256 b, bytes32 salt) public pure {
        address owner;
        int24 tl;
        int24 tu;
        assembly {
            owner := o
            tl := a
            tu := b
        }
        uint256 fmpBefore;
        assembly {
            fmpBefore := mload(0x40)
        }
        bytes32 k = Position.calculatePositionKey(owner, tl, tu, salt);
        uint256 fmpAfter;
        assembly {
            fmpAfter := mload(0x40)
        }
        assert(fmpBefore == fmpAfter);
        assert(
            k
                == keccak256(
                    abi.encodePacked(address(uint160(o)), int24(uint24(a)), int24(uint24(b)), salt)
                )
        );
    }

    // ========== PoolId ==========
    function check_poolId(address c0, address c1, uint24 fee, int24 ts, address h) public pure {
        PoolKey memory key = PoolKey(Currency.wrap(c0), Currency.wrap(c1), fee, ts, IHooks(h));
        assert(PoolId.unwrap(key.toId()) == keccak256(abi.encode(key)));
    }

    // ========== ParseBytes ==========
    function check_parse(bytes4 sel, bytes28 rest, int256 delta, uint256 feeWord) public pure {
        bytes memory r = abi.encodePacked(sel, rest, delta, feeWord);
        assert(r.parseSelector() == sel);
        assert(r.parseReturnDelta() == delta);
        uint24 fee = r.parseFee();
        assert(uint256(fee) == feeWord & 0xffffff);
        // the fee as later used by Pool.swap: override flag / mask / validation all use the low 24 bits only
        assert(fee.isOverride() == ((feeWord & 0x400000) != 0));
        assert(uint256(fee.removeOverrideFlag()) == feeWord & 0xBFFFFF);
        assert(fee.isDynamicFee() == ((feeWord & 0xffffff) == 0x800000));
    }

    // ========== ProtocolFeeLibrary ==========
    function check_protocolFee_valid(uint24 x) public pure {
        bool ref = (x & 0xfff) <= 1000 && (x >> 12) <= 1000;
        assert(x.isValidProtocolFee() == ref);
        assert(x.getZeroForOneFee() == x & 0xfff);
        assert(x.getOneForZeroFee() == x >> 12);
    }

    function check_protocolFee_valid_dirty(uint256 r) public pure {
        uint24 x;
        assembly {
            x := r
        }
        uint256 c = r & 0xffffff;
        bool ref = (c & 0xfff) <= 1000 && (c >> 12) <= 1000;
        assert(x.isValidProtocolFee() == ref);
    }

    function check_swapFee(uint16 pf, uint24 lf) public pure {
        vm.assume(pf <= 1000 && lf <= 1000000);
        uint256 ref = uint256(pf) + lf - (uint256(pf) * lf / 1000000);
        // comment: equivalent to protocolFee + lpFee(1_000_000 - protocolFee) / 1_000_000 rounded up
        uint256 ref2 = uint256(pf) + (uint256(lf) * (1000000 - pf) + 999999) / 1000000;
        uint24 got = pf.calculateSwapFee(lf);
        assert(got == ref);
        assert(got == ref2);
        assert(got <= 1000000);
    }

    // ========== LPFeeLibrary ==========
    function check_lpfee(uint24 x) public pure {
        assert(x.isDynamicFee() == (x == 0x800000));
        assert(x.isValid() == (x <= 1000000));
        assert(x.isOverride() == ((x >> 22) & 1 == 1));
        assert(x.removeOverrideFlag() == (x & ~uint24(1 << 22)));
    }

    // ========== TickBitmap ==========
    function check_compress(int24 tick, int24 ts) public pure {
        vm.assume(ts > 0);
        int24 c = TickBitmap.compress(tick, ts);
        int256 q = int256(tick) / int256(ts);
        if (tick < 0 && tick % ts != 0) q--;
        assert(int256(c) == q);
    }

    function check_position(int24 tick) public pure {
        (int16 w, uint8 b) = TickBitmap.position(tick);
        assert(int256(w) == int256(tick) >> 8);
        assert(uint256(b) == uint256(uint24(tick)) % 256);
    }

    function check_maxLiqPerTick(int24 ts) public pure {
        vm.assume(ts >= TickMath.MIN_TICK_SPACING && ts <= TickMath.MAX_TICK_SPACING);
        int24 minTick = TickMath.MIN_TICK / ts;
        if (TickMath.MIN_TICK % ts != 0) minTick--;
        int24 maxTick = TickMath.MAX_TICK / ts;
        uint24 numTicks = uint24(maxTick - minTick + 1);
        assert(Pool.tickSpacingToMaxLiquidityPerTick(ts) == type(uint128).max / numTicks);
    }

    // ========== Hooks ==========
    function check_hook_flags() public pure {
        assert(Hooks.BEFORE_INITIALIZE_FLAG == 1 << 13);
        assert(Hooks.ALL_HOOK_MASK == 0x3fff);
        // header comment: 0x2400 enables beforeInitialize and afterAddLiquidity only
        IHooks h = IHooks(address(0x2400));
        assert(h.hasPermission(Hooks.BEFORE_INITIALIZE_FLAG));
        assert(h.hasPermission(Hooks.AFTER_ADD_LIQUIDITY_FLAG));
        assert(!h.hasPermission(Hooks.AFTER_INITIALIZE_FLAG));
        assert(!h.hasPermission(Hooks.BEFORE_ADD_LIQUIDITY_FLAG));
        // all flags distinct single bits, covering exactly bits 0..13
        uint160[14] memory fl = [
            Hooks.BEFORE_INITIALIZE_FLAG,
            Hooks.AFTER_INITIALIZE_FLAG,
            Hooks.BEFORE_ADD_LIQUIDITY_FLAG,
            Hooks.AFTER_ADD_LIQUIDITY_FLAG,
            Hooks.BEFORE_REMOVE_LIQUIDITY_FLAG,
            Hooks.AFTER_REMOVE_LIQUIDITY_FLAG,
            Hooks.BEFORE_SWAP_FLAG,
            Hooks.AFTER_SWAP_FLAG,
            Hooks.BEFORE_DONATE_FLAG,
            Hooks.AFTER_DONATE_FLAG,
            Hooks.BEFORE_SWAP_RETURNS_DELTA_FLAG,
            Hooks.AFTER_SWAP_RETURNS_DELTA_FLAG,
            Hooks.AFTER_ADD_LIQUIDITY_RETURNS_DELTA_FLAG,
            Hooks.AFTER_REMOVE_LIQUIDITY_RETURNS_DELTA_FLAG
        ];
        uint160 acc;
        for (uint256 i = 0; i < 14; i++) {
            assert(fl[i] == uint160(1) << (13 - i));
            acc |= fl[i];
        }
        assert(acc == Hooks.ALL_HOOK_MASK);
    }

    function check_hasPermission(address a, uint8 bit) public pure {
        vm.assume(bit < 14);
        assert(IHooks(a).hasPermission(uint160(1) << bit) == ((uint160(a) >> bit) & 1 == 1));
    }

    function check_isValidHookAddress(address a, uint24 fee) public pure {
        uint160 x = uint160(a);
        bool bs = x & (1 << 7) != 0;
        bool bsr = x & (1 << 3) != 0;
        bool as_ = x & (1 << 6) != 0;
        bool asr = x & (1 << 2) != 0;
        bool aa = x & (1 << 10) != 0;
        bool aar = x & (1 << 1) != 0;
        bool ar = x & (1 << 8) != 0;
        bool arr = x & (1 << 0) != 0;
        bool ref;
        if ((!bs && bsr) || (!as_ && asr) || (!aa && aar) || (!ar && arr)) {
            ref = false;
        } else if (a == address(0)) {
            ref = fee != 0x800000;
        } else {
            ref = (x & 0x3fff) != 0 || fee == 0x800000;
        }
        assert(IHooks(a).isValidHookAddress(fee) == ref);
    }

    function valPerm(address a, Hooks.Permissions memory p) external pure {
        IHooks(a).validateHookPermissions(p);
    }

    function check_validateHookPermissions(address a, uint16 bits) public view {
        Hooks.Permissions memory p;
        p.beforeInitialize = bits & (1 << 13) != 0;
        p.afterInitialize = bits & (1 << 12) != 0;
        p.beforeAddLiquidity = bits & (1 << 11) != 0;
        p.afterAddLiquidity = bits & (1 << 10) != 0;
        p.beforeRemoveLiquidity = bits & (1 << 9) != 0;
        p.afterRemoveLiquidity = bits & (1 << 8) != 0;
        p.beforeSwap = bits & (1 << 7) != 0;
        p.afterSwap = bits & (1 << 6) != 0;
        p.beforeDonate = bits & (1 << 5) != 0;
        p.afterDonate = bits & (1 << 4) != 0;
        p.beforeSwapReturnDelta = bits & (1 << 3) != 0;
        p.afterSwapReturnDelta = bits & (1 << 2) != 0;
        p.afterAddLiquidityReturnDelta = bits & (1 << 1) != 0;
        p.afterRemoveLiquidityReturnDelta = bits & (1 << 0) != 0;
        bool ok = (uint160(a) & 0x3fff) == (bits & 0x3fff);
        try this.valPerm(a, p) {
            assert(ok);
        } catch {
            assert(!ok);
        }
    }

    // ========== SafeCast ==========
    function sc128(int256 x) external pure returns (int128) {
        return SafeCast.toInt128(x);
    }

    function scU2I128(uint256 x) external pure returns (int128) {
        return SafeCast.toInt128(x);
    }

    function scU160(uint256 x) external pure returns (uint160) {
        return SafeCast.toUint160(x);
    }

    function scU128(uint256 x) external pure returns (uint128) {
        return SafeCast.toUint128(x);
    }

    function scI2U128(int128 x) external pure returns (uint128) {
        return SafeCast.toUint128(x);
    }

    function scI256(uint256 x) external pure returns (int256) {
        return SafeCast.toInt256(x);
    }

    function check_safecast(int256 x, uint256 u, int128 y) public view {
        try this.sc128(x) returns (int128 r) {
            assert(inI128(x) && r == x);
        } catch {
            assert(!inI128(x));
        }
        try this.scU2I128(u) returns (int128 r) {
            assert(u <= uint256(uint128(type(int128).max)) && int256(r) == int256(u));
        } catch {
            assert(u > uint256(uint128(type(int128).max)));
        }
        try this.scU160(u) returns (uint160 r) {
            assert(u <= type(uint160).max && r == u);
        } catch {
            assert(u > type(uint160).max);
        }
        try this.scU128(u) returns (uint128 r) {
            assert(u <= type(uint128).max && r == u);
        } catch {
            assert(u > type(uint128).max);
        }
        try this.scI2U128(y) returns (uint128 r) {
            assert(y >= 0 && int256(uint256(r)) == y);
        } catch {
            assert(y < 0);
        }
        try this.scI256(u) returns (int256 r) {
            assert(u <= uint256(type(int256).max) && uint256(r) == u);
        } catch {
            assert(u > uint256(type(int256).max));
        }
    }

    // ========== Currency pure helpers ==========
    function check_currency_pure(address a, address b, uint256 id) public pure {
        Currency x = Currency.wrap(a);
        Currency y = Currency.wrap(b);
        assert((x == y) == (a == b));
        assert((x < y) == (uint160(a) < uint160(b)));
        assert((x > y) == (uint160(a) > uint160(b)));
        assert((x >= y) == (uint160(a) >= uint160(b)));
        assert(x.isAddressZero() == (a == address(0)));
        assert(x.toId() == uint256(uint160(a)));
        assert(Currency.unwrap(CurrencyLibrary.fromId(id)) == address(uint160(id)));
        assert(CurrencyLibrary.fromId(x.toId()) == x);
    }

    // ========== StateLibrary slot formulas vs Solidity mapping layout ==========
    function check_statelib_slots(bytes32 poolId, int24 tick, int16 word, bytes32 posKey) public pure {
        bytes32 st = keccak256(abi.encode(poolId, uint256(6)));
        assert(StateLibrary._getPoolStateSlot(PoolId.wrap(poolId)) == st);
        assert(StateLibrary._getTickInfoSlot(PoolId.wrap(poolId), tick) == keccak256(abi.encode(tick, uint256(st) + 4)));
        assert(
            StateLibrary._getPositionInfoSlot(PoolId.wrap(poolId), posKey)
                == keccak256(abi.encode(posKey, uint256(st) + 6))
        );
        assert(keccak256(abi.encodePacked(int256(word), bytes32(uint256(st) + 5))) == keccak256(abi.encode(word, uint256(st) + 5)));
    }
}

// forge-fuzz wrappers: same properties, run with --fuzz-runs >= 50000 and a fixed seed
contract PackSpecFuzz is PackSpec {
    function testFuzz_bd_pack(int128 a, int128 b) public pure { check_bd_pack(a, b); }
    function testFuzz_bd_pack_dirty(uint256 a, uint256 b) public pure { check_bd_pack_dirty(a, b); }
    function testFuzz_bd_getters(int256 x) public pure { check_bd_getters(x); }
    function testFuzz_bd_add(int256 a, int256 b) public view { check_bd_add(a, b); }
    function testFuzz_bd_add_small(int128 a0, int128 a1, int128 b0, int128 b1) public view {
        check_bd_add(refPack(a0, a1), refPack(b0, b1));
    }
    function testFuzz_bd_sub_small(int128 a0, int128 a1, int128 b0, int128 b1) public view {
        check_bd_sub(refPack(a0, a1), refPack(b0, b1));
    }
    function testFuzz_bd_sub(int256 a, int256 b) public view { check_bd_sub(a, b); }
    function testFuzz_bsd(int128 s, int128 u, int256 x) public pure { check_bsd(s, u, x); }
    function testFuzz_slot0_getters(bytes32 p) public pure { check_slot0_getters(p); }
    function testFuzz_slot0_setters(bytes32 p, uint160 sp, int24 t, uint24 pf, uint24 lf) public pure { check_slot0_setters(p, sp, t, pf, lf); }
    function testFuzz_slot0_setters_dirty(bytes32 p, uint256 x) public pure { check_slot0_setters_dirty(p, x); }
    function testFuzz_currencyDelta_slot(uint256 t, uint256 c) public pure { check_currencyDelta_slot(t, c); }
    function testFuzz_positionKey_dirty(uint256 o, uint256 a, uint256 b, bytes32 s) public pure { check_positionKey_dirty(o, a, b, s); }
    function testFuzz_positionKey(address o, int24 a, int24 b, bytes32 s) public pure { check_positionKey(o, a, b, s); }
    function testFuzz_poolId(address c0, address c1, uint24 fee, int24 ts, address h) public pure { check_poolId(c0, c1, fee, ts, h); }
    function testFuzz_parse(bytes4 s, bytes28 r, int256 d, uint256 fw) public pure { check_parse(s, r, d, fw); }
    function testFuzz_protocolFee_valid(uint24 x) public pure { check_protocolFee_valid(x); }
    function testFuzz_swapFee(uint16 pf, uint24 lf) public pure {
        pf = uint16(bound(pf, 0, 1000));
        lf = uint24(bound(lf, 0, 1000000));
        check_swapFee(pf, lf);
    }
    function testFuzz_compress(int24 t, int24 ts) public pure {
        ts = int24(bound(ts, 1, type(int24).max));
        check_compress(t, ts);
    }
    function testFuzz_position(int24 t) public pure { check_position(t); }
    function testFuzz_maxLiq(int24 ts) public pure {
        ts = int24(bound(ts, 1, 32767));
        check_maxLiqPerTick(ts);
    }
    function testFuzz_isValidHookAddress(address a, uint24 fee) public pure { check_isValidHookAddress(a, fee); }
    function testFuzz_validatePerm(address a, uint16 bits) public view { check_validateHookPermissions(a, bits); }
    function testFuzz_safecast(int256 x, uint256 u, int128 y) public view { check_safecast(x, u, y); }
    function test_hook_flags() public pure { check_hook_flags(); }
    function testFuzz_currency_pure(address a, address b, uint256 id) public pure { check_currency_pure(a, b, id); }
    function testFuzz_statelib_slots(bytes32 p, int24 t, int16 w, bytes32 k) public pure { check_statelib_slots(p, t, w, k); }
}
