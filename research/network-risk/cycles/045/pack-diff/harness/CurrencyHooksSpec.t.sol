// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {Currency, CurrencyLibrary} from "../src/types/Currency.sol";
import {CustomRevert} from "../src/libraries/CustomRevert.sol";
import {Hooks} from "../src/libraries/Hooks.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {SwapParams, ModifyLiquidityParams} from "../src/types/PoolOperation.sol";
import {BalanceDelta, toBalanceDelta} from "../src/types/BalanceDelta.sol";
import {BeforeSwapDelta} from "../src/types/BeforeSwapDelta.sol";
import {ERC6909Claims} from "../src/ERC6909Claims.sol";
import {Extsload} from "../src/Extsload.sol";
import {Exttload} from "../src/Exttload.sol";
import {IERC20Minimal} from "../src/interfaces/external/IERC20Minimal.sol";

// Token whose transfer() behaviour is selected by `mode`; records the exact calldata it received.
contract ModeToken {
    uint256 public mode;
    bytes public lastCall;

    function setMode(uint256 m) external {
        mode = m;
    }

    fallback() external payable {
        lastCall = msg.data;
        uint256 m = mode;
        assembly {
            switch m
            case 0 { mstore(0, 1) return(0, 32) } // true
            case 1 { return(0, 0) } // nothing
            case 2 { mstore(0, 0) return(0, 32) } // false
            case 3 { mstore(0, 2) return(0, 32) } // non-1 nonzero
            case 4 { mstore(0, shl(248, 1)) return(0, 1) } // 1 byte 0x01
            case 5 { mstore(0, 1) mstore(32, 7) return(0, 64) } // 64 bytes, first word 1
            case 6 { mstore(0, 0xdeadbeef) revert(28, 4) } // revert with 4 bytes
            case 7 { revert(0, 0) } // empty revert
            case 8 { mstore(0, 1) return(1, 31) } // 31 bytes (value 1 in low byte)
            case 9 { mstore(0, not(0)) return(0, 32) } // all ones
            case 10 { mstore(0, 0) return(0, 31) } // 31 zero bytes
            case 11 { mstore(0, 0) return(0, 1) } // 1 zero byte
            default { mstore(0, 1) return(0, 32) }
        }
    }
}

contract CurrencyHarness {
    function transfer(Currency c, address to, uint256 amount) external {
        c.transfer(to, amount);
    }

    // returns fmp before/after and whether the 3 words used at fmp are zero afterwards
    function transferMem(Currency c, address to, uint256 amount) external returns (uint256 a, uint256 b, bool clean) {
        assembly {
            a := mload(0x40)
        }
        c.transfer(to, amount);
        assembly {
            b := mload(0x40)
            clean := iszero(or(or(mload(b), mload(add(b, 0x20))), mload(add(b, 0x40))))
        }
    }

    // scratch word 0 holds 1 before the call (as it could after any earlier mstore(0, 1))
    function transferDirtyScratch(Currency c, address to, uint256 amount) external {
        assembly {
            mstore(0, 1)
        }
        c.transfer(to, amount);
    }

    function transferDirtyTo(Currency c, uint256 toRaw, uint256 amount) external {
        address to;
        assembly {
            to := toRaw
        }
        c.transfer(to, amount);
    }

    receive() external payable {}
}

contract Rejecter {
    receive() external payable {
        revert("nope");
    }
}

contract RevertHarness {
    using CustomRevert for bytes4;

    function r0(bytes4 s) external pure { s.revertWith(); }
    function rAddr(bytes4 s, uint256 a) external pure {
        address x; assembly { x := a }
        s.revertWith(x);
    }
    function rI24(bytes4 s, uint256 a) external pure {
        int24 x; assembly { x := a }
        s.revertWith(x);
    }
    function rU160(bytes4 s, uint256 a) external pure {
        uint160 x; assembly { x := a }
        s.revertWith(x);
    }
    function rI24x2(bytes4 s, uint256 a, uint256 b) external pure {
        int24 x; int24 y; assembly { x := a y := b }
        s.revertWith(x, y);
    }
    function rU160x2(bytes4 s, uint256 a, uint256 b) external pure {
        uint160 x; uint160 y; assembly { x := a y := b }
        s.revertWith(x, y);
    }
    function rAddrx2(bytes4 s, uint256 a, uint256 b) external pure {
        address x; address y; assembly { x := a y := b }
        s.revertWith(x, y);
    }
    // makes a failing call to `target` then bubbles
    function bubble(address target, bytes calldata cd, bytes4 fsel, bytes4 ctx, bool dirtyMem) external {
        if (dirtyMem) {
            assembly {
                let p := mload(0x40)
                for { let i := 0 } lt(i, 0x400) { i := add(i, 0x20) } { mstore(add(p, i), not(0)) }
            }
        }
        (bool ok,) = target.call(cd);
        require(!ok);
        CustomRevert.bubbleUpAndRevertWith(target, fsel, ctx);
    }
}

contract Reverter {
    fallback() external payable {
        bytes memory d = msg.data;
        assembly { revert(add(d, 32), mload(d)) }
    }
}

// configurable hook: returns `ret` bytes verbatim, or reverts with it
contract MockHook {
    bytes public ret;
    bool public doRevert;
    function set(bytes calldata r, bool rv) external { ret = r; doRevert = rv; }
    fallback() external payable {
        bytes memory r = ret;
        if (doRevert) assembly { revert(add(r, 32), mload(r)) }
        assembly { return(add(r, 32), mload(r)) }
    }
}

contract HooksHarness {
    using Hooks for IHooks;

    function callHook(IHooks h, bytes calldata data) external returns (bytes memory) {
        return h.callHook(data);
    }

    function callHookWithReturnDelta(IHooks h, bytes calldata data, bool parse) external returns (int256) {
        return h.callHookWithReturnDelta(data, parse);
    }

    function beforeSwap(PoolKey memory key, SwapParams memory params, bytes calldata hd)
        external
        returns (int256 amountToSwap, BeforeSwapDelta hookReturn, uint24 lpFeeOverride)
    {
        return Hooks.beforeSwap(key.hooks, key, params, hd);
    }

    function afterSwap(PoolKey memory key, SwapParams memory params, BalanceDelta d, bytes calldata hd, BeforeSwapDelta b)
        external
        returns (BalanceDelta, BalanceDelta)
    {
        return Hooks.afterSwap(key.hooks, key, params, d, hd, b);
    }
}

contract Claims is ERC6909Claims {
    function mint(address to, uint256 id, uint256 amt) external { _mint(to, id, amt); }
    function burnFrom(address from, uint256 id, uint256 amt) external { _burnFrom(from, id, amt); }
}

contract ExtHarness is Extsload, Exttload {
    function s(bytes32 slot, bytes32 v) external { assembly { sstore(slot, v) } }
    function t(bytes32 slot, bytes32 v) external { assembly { tstore(slot, v) } }
    function tThenRead(bytes32[] calldata slots, bytes32[] calldata vals) external returns (bytes32[] memory out) {
        for (uint256 i; i < slots.length; i++) {
            bytes32 a = slots[i]; bytes32 b = vals[i];
            assembly { tstore(a, b) }
        }
        out = this.exttload(slots);
    }
}

contract CurrencyHooksSpec is Test {
    CurrencyHarness h;
    ModeToken tok;

    function setUp() public {
        h = new CurrencyHarness();
        tok = new ModeToken();
        vm.deal(address(h), 100 ether);
    }

    // ---------------- Currency.transfer ----------------
    function _expectSuccess(uint256 mode) internal pure returns (bool) {
        // spec from the comment: not reverted AND (exactly 1 in >=32 bytes, OR no return data)
        return mode == 0 || mode == 1 || mode == 5;
    }

    function test_erc20_modes() public {
        for (uint256 m = 0; m < 10; m++) {
            tok.setMode(m);
            address to = address(0xBEEF);
            bool ok;
            bytes memory rd;
            (ok, rd) = address(h).call(abi.encodeCall(CurrencyHarness.transfer, (Currency.wrap(address(tok)), to, 123)));
            assertEq(ok, _expectSuccess(m), string.concat("mode ", vm.toString(m)));
            if (ok) {
                assertEq(tok.lastCall(), abi.encodeCall(IERC20Minimal.transfer, (to, 123)));
            } else {
                bytes memory reason = m == 6 ? abi.encodePacked(bytes4(0xdeadbeef)) : bytes("");
                if (m != 6 && m != 7) {
                    // call succeeded but return was not accepted: returndata of the token is bubbled
                    (, reason) = address(tok).call(abi.encodeCall(IERC20Minimal.transfer, (to, 123)));
                }
                bytes memory exp = abi.encodeWithSelector(
                    CustomRevert.WrappedError.selector,
                    address(tok),
                    IERC20Minimal.transfer.selector,
                    reason,
                    abi.encodePacked(CurrencyLibrary.ERC20TransferFailed.selector)
                );
                assertEq(rd, exp, string.concat("revert data mode ", vm.toString(m)));
            }
        }
    }

    function test_erc20_short_returns_with_dirty_scratch() public {
        for (uint256 m = 10; m < 12; m++) {
            tok.setMode(m);
            (bool ok,) = address(h).call(
                abi.encodeCall(CurrencyHarness.transferDirtyScratch, (Currency.wrap(address(tok)), address(0xBEEF), 1))
            );
            assertFalse(ok, string.concat("short return accepted, mode ", vm.toString(m)));
        }
        for (uint256 m = 0; m < 10; m++) {
            tok.setMode(m);
            (bool ok,) = address(h).call(
                abi.encodeCall(CurrencyHarness.transferDirtyScratch, (Currency.wrap(address(tok)), address(0xBEEF), 1))
            );
            assertEq(ok, _expectSuccess(m));
        }
    }

    function test_erc20_nocode_is_success() public {
        // documented: "or had no return data" -> a call to an address without code counts as success
        h.transfer(Currency.wrap(address(0x1234567)), address(0xBEEF), 1);
    }

    function testFuzz_erc20_calldata_and_memory(uint256 toRaw, uint256 amount) public {
        tok.setMode(0);
        h.transferDirtyTo(Currency.wrap(address(tok)), toRaw, amount);
        assertEq(tok.lastCall(), abi.encodeCall(IERC20Minimal.transfer, (address(uint160(toRaw)), amount)));
        (uint256 a, uint256 b, bool clean) = h.transferMem(Currency.wrap(address(tok)), address(uint160(toRaw)), amount);
        assertEq(a, b);
        assertTrue(clean);
    }

    function test_native() public {
        address payable to = payable(address(0xCAFE));
        uint256 b0 = to.balance;
        h.transfer(Currency.wrap(address(0)), to, 1 ether);
        assertEq(to.balance - b0, 1 ether);
        Rejecter r = new Rejecter();
        vm.expectRevert(
            abi.encodeWithSelector(
                CustomRevert.WrappedError.selector,
                address(r),
                bytes4(0),
                abi.encodeWithSignature("Error(string)", "nope"),
                abi.encodePacked(CurrencyLibrary.NativeTransferFailed.selector)
            )
        );
        h.transfer(Currency.wrap(address(0)), address(r), 1);
        // insufficient balance -> call fails -> NativeTransferFailed wrapper with empty reason
        vm.expectRevert(
            abi.encodeWithSelector(
                CustomRevert.WrappedError.selector, to, bytes4(0), bytes(""),
                abi.encodePacked(CurrencyLibrary.NativeTransferFailed.selector)
            )
        );
        h.transfer(Currency.wrap(address(0)), to, 1000 ether);
    }

    function test_balanceOf() public {
        assertEq(CurrencyLibrary.balanceOf(Currency.wrap(address(0)), address(h)), 100 ether);
    }

    // ---------------- CustomRevert ----------------
    function testFuzz_customRevert(bytes4 s, uint256 a, uint256 b) public {
        RevertHarness r = new RevertHarness();
        bytes memory rd;
        (, rd) = address(r).call(abi.encodeCall(r.r0, (s)));
        assertEq(rd, abi.encodePacked(s));
        (, rd) = address(r).call(abi.encodeCall(r.rAddr, (s, a)));
        assertEq(rd, abi.encodeWithSelector(s, address(uint160(a))));
        (, rd) = address(r).call(abi.encodeCall(r.rI24, (s, a)));
        assertEq(rd, abi.encodeWithSelector(s, int24(uint24(a))));
        (, rd) = address(r).call(abi.encodeCall(r.rU160, (s, a)));
        assertEq(rd, abi.encodeWithSelector(s, uint160(a)));
        (, rd) = address(r).call(abi.encodeCall(r.rI24x2, (s, a, b)));
        assertEq(rd, abi.encodeWithSelector(s, int24(uint24(a)), int24(uint24(b))));
        (, rd) = address(r).call(abi.encodeCall(r.rU160x2, (s, a, b)));
        assertEq(rd, abi.encodeWithSelector(s, uint160(a), uint160(b)));
        (, rd) = address(r).call(abi.encodeCall(r.rAddrx2, (s, a, b)));
        assertEq(rd, abi.encodeWithSelector(s, address(uint160(a)), address(uint160(b))));
    }

    function testFuzz_bubble(bytes calldata reason, bytes4 fsel, bytes4 ctx, bool dirty) public {
        RevertHarness r = new RevertHarness();
        Reverter rv = new Reverter();
        (, bytes memory rd) = address(r).call(abi.encodeCall(r.bubble, (address(rv), reason, fsel, ctx, dirty)));
        bytes memory exp =
            abi.encodeWithSelector(CustomRevert.WrappedError.selector, address(rv), fsel, reason, abi.encodePacked(ctx));
        // compare decoded content (padding bytes are not part of the value)
        assertEq(bytes4(rd), CustomRevert.WrappedError.selector);
        bytes memory body = new bytes(rd.length - 4);
        for (uint256 i; i < body.length; i++) body[i] = rd[i + 4];
        (address t, bytes4 s2, bytes memory rs, bytes memory dt) = abi.decode(body, (address, bytes4, bytes, bytes));
        assertEq(t, address(rv));
        assertEq(s2, fsel);
        assertEq(rs, reason);
        assertEq(dt, abi.encodePacked(ctx));
        assertEq(rd.length, exp.length);
        if (!dirty) assertEq(rd, exp);
    }

    // ---------------- Hooks.callHook ----------------
    function _hookAt(uint160 flags) internal returns (MockHook m) {
        MockHook impl = new MockHook();
        address a = address(uint160(0x004440000000000000000000000000000000000000) | flags);
        vm.etch(a, address(impl).code);
        m = MockHook(payable(a));
    }

    function test_callHook_cases() public {
        HooksHarness hh = new HooksHarness();
        bytes memory data = abi.encodeWithSelector(IHooks.beforeDonate.selector, address(this), uint256(1));
        bytes4 sel = IHooks.beforeDonate.selector;
        // no code
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHook(IHooks(address(uint160(0x004440000000000000000000000000000000003fff))), data);
        MockHook m = _hookAt(0x3fff);
        // returns nothing
        m.set("", false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHook(IHooks(address(m)), data);
        // returns 4 bytes (selector only, < 32)
        m.set(abi.encodePacked(sel), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHook(IHooks(address(m)), data);
        // returns 31 bytes
        m.set(abi.encodePacked(sel, bytes27(0)), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHook(IHooks(address(m)), data);
        // wrong selector
        m.set(abi.encode(IHooks.afterDonate.selector), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHook(IHooks(address(m)), data);
        // right selector + garbage in the rest of the word: only the 4-byte selector is compared
        m.set(abi.encodePacked(sel, bytes28(keccak256("x"))), false);
        bytes memory got = hh.callHook(IHooks(address(m)), data);
        assertEq(got, abi.encodePacked(sel, bytes28(keccak256("x"))));
        // exactly abi.encode(selector)
        m.set(abi.encode(sel), false);
        got = hh.callHook(IHooks(address(m)), data);
        assertEq(got, abi.encode(sel));
        // revert -> wrapped
        m.set(abi.encodeWithSignature("Error(string)", "h"), true);
        vm.expectRevert(
            abi.encodeWithSelector(
                CustomRevert.WrappedError.selector, address(m), sel, abi.encodeWithSignature("Error(string)", "h"),
                abi.encodePacked(Hooks.HookCallFailed.selector)
            )
        );
        hh.callHook(IHooks(address(m)), data);
        // returns-delta: length must be exactly 64 when parsing
        m.set(abi.encode(sel, int256(-5)), false);
        assertEq(hh.callHookWithReturnDelta(IHooks(address(m)), data, true), -5);
        assertEq(hh.callHookWithReturnDelta(IHooks(address(m)), data, false), 0);
        m.set(abi.encode(sel, int256(-5), uint256(0)), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHookWithReturnDelta(IHooks(address(m)), data, true);
        m.set(abi.encode(sel), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.callHookWithReturnDelta(IHooks(address(m)), data, true);
    }

    function testFuzz_beforeSwap_parse(int128 spec, int128 unspec, uint256 feeWord, int256 amt, bool dyn) public {
        vm.assume(amt != 0 && amt > type(int256).min / 2 && amt < type(int256).max / 2);
        HooksHarness hh = new HooksHarness();
        MockHook m = _hookAt(uint160(Hooks.BEFORE_SWAP_FLAG | Hooks.BEFORE_SWAP_RETURNS_DELTA_FLAG));
        int256 packed = int256((uint256(uint128(spec)) << 128) | uint128(unspec));
        m.set(abi.encode(IHooks.beforeSwap.selector, packed, feeWord), false);
        PoolKey memory key = PoolKey(Currency.wrap(address(1)), Currency.wrap(address(2)), dyn ? 0x800000 : 3000, 60, IHooks(address(m)));
        SwapParams memory p = SwapParams(true, amt, 0);
        int256 newAmt = amt + spec;
        bool bad = amt < 0 ? newAmt > 0 : newAmt < 0;
        if (spec == 0) bad = false;
        if (bad) vm.expectRevert(Hooks.HookDeltaExceedsSwapAmount.selector);
        (int256 a, BeforeSwapDelta r, uint24 fee) = hh.beforeSwap(key, p, "");
        if (!bad) {
            assertEq(a, spec == 0 ? amt : newAmt);
            assertEq(BeforeSwapDelta.unwrap(r), packed);
            assertEq(uint256(fee), dyn ? feeWord & 0xffffff : 0);
        }
        // wrong length
        m.set(abi.encode(IHooks.beforeSwap.selector, packed), false);
        vm.expectRevert(Hooks.InvalidHookResponse.selector);
        hh.beforeSwap(key, p, "");
    }

    function testFuzz_afterSwap(int128 s0, int128 s1, int128 bs, int128 bu, int256 ret, bool z, bool exactIn) public {
        HooksHarness hh = new HooksHarness();
        MockHook m = _hookAt(uint160(Hooks.AFTER_SWAP_FLAG | Hooks.AFTER_SWAP_RETURNS_DELTA_FLAG));
        if (uint256(ret) % 2 == 0) ret = int256(int128(ret));
        m.set(abi.encode(IHooks.afterSwap.selector, ret), false);
        PoolKey memory key = PoolKey(Currency.wrap(address(1)), Currency.wrap(address(2)), 3000, 60, IHooks(address(m)));
        SwapParams memory p = SwapParams(z, exactIn ? int256(-1) : int256(1), 0);
        BalanceDelta sd = toBalanceDelta(s0, s1);
        BeforeSwapDelta b = BeforeSwapDelta.wrap(int256((uint256(uint128(bs)) << 128) | uint128(bu)));
        // reference
        bool ok = ret >= type(int128).min && ret <= type(int128).max;
        int256 unspec = ok ? int256(bu) + ret : int256(0);
        ok = ok && unspec >= type(int128).min && unspec <= type(int128).max;
        int256 h0; int256 h1;
        bool specIs0 = (exactIn == z);
        if (specIs0) { h0 = bs; h1 = unspec; } else { h0 = unspec; h1 = bs; }
        int256 c0 = int256(s0) - h0; int256 c1 = int256(s1) - h1;
        bool nonzero = ok && (unspec != 0 || bs != 0);
        if (nonzero) ok = c0 >= type(int128).min && c0 <= type(int128).max && c1 >= type(int128).min && c1 <= type(int128).max;
        (bool success, bytes memory rd) = address(hh).call(abi.encodeCall(hh.afterSwap, (key, p, sd, "", b)));
        assertEq(success, ok);
        if (success) {
            (BalanceDelta cd, BalanceDelta hd) = abi.decode(rd, (BalanceDelta, BalanceDelta));
            if (nonzero) {
                assertEq(cd.amount0(), c0); assertEq(cd.amount1(), c1);
                assertEq(hd.amount0(), h0); assertEq(hd.amount1(), h1);
            } else {
                assertEq(BalanceDelta.unwrap(cd), BalanceDelta.unwrap(sd));
                assertEq(BalanceDelta.unwrap(hd), 0);
            }
        }
    }

    // ---------------- ERC6909 / Claims (reference model) ----------------
    function testFuzz_erc6909(
        address o, address sp, address rcv, uint256 id, uint256 bal, uint256 allow, bool op, uint256 amt, uint8 which
    ) public {
        vm.assume(o != sp && rcv != o);
        Claims c = new Claims();
        c.mint(o, id, bal);
        vm.prank(o);
        c.approve(sp, id, allow);
        vm.prank(o);
        c.setOperator(sp, op);
        uint256 rcvBefore = c.balanceOf(rcv, id);
        uint256 spBefore = c.balanceOf(sp, id);
        which = which % 3;
        bool authorised = op || allow >= amt;
        bool ok = amt <= bal && authorised;
        if (which == 0) {
            // transferFrom by spender
            if (rcv != o && rcvBefore + amt < rcvBefore) ok = false;
            vm.prank(sp);
            (bool s,) = address(c).call(abi.encodeCall(c.transferFrom, (o, rcv, id, amt)));
            assertEq(s, ok);
            if (s) {
                assertEq(c.balanceOf(o, id), bal - amt);
                assertEq(c.balanceOf(rcv, id), rcvBefore + amt);
                assertEq(c.allowance(o, sp, id), (op || allow == type(uint256).max) ? allow : allow - amt);
            }
        } else if (which == 1) {
            // burnFrom by spender (PoolManager.burn path)
            vm.prank(sp);
            (bool s,) = address(c).call(abi.encodeCall(c.burnFrom, (o, id, amt)));
            assertEq(s, ok);
            if (s) {
                assertEq(c.balanceOf(o, id), bal - amt);
                assertEq(c.allowance(o, sp, id), (op || allow == type(uint256).max) ? allow : allow - amt);
                assertEq(c.balanceOf(sp, id), spBefore);
            }
        } else {
            // transfer by owner
            vm.prank(o);
            (bool s,) = address(c).call(abi.encodeCall(c.transfer, (rcv, id, amt)));
            assertEq(s, amt <= bal);
            if (s) {
                assertEq(c.balanceOf(o, id), bal - amt);
                assertEq(c.balanceOf(rcv, id), rcvBefore + amt);
                assertEq(c.allowance(o, sp, id), allow);
            }
        }
        assertEq(c.isOperator(o, sp), op);
        // self burn needs no allowance
        uint256 cur = c.balanceOf(o, id);
        vm.prank(o);
        c.burnFrom(o, id, cur);
        assertEq(c.balanceOf(o, id), 0);
    }

    // ---------------- Extsload / Exttload ----------------
    function testFuzz_ext(bytes32 start, uint8 n, bytes32[4] memory vals, bytes32[3] memory sparse) public {
        start = bytes32(bound(uint256(start), 0, type(uint256).max - 4));
        ExtHarness e = new ExtHarness();
        n = uint8(bound(n, 0, 4));
        for (uint256 i; i < 4; i++) e.s(bytes32(uint256(start) + i), vals[i]);
        bytes32[] memory r = e.extsload(start, n);
        assertEq(r.length, n);
        for (uint256 i; i < n; i++) assertEq(r[i], vals[i]);
        assertEq(e.extsload(start), vals[0]);
        bytes32[] memory sl = new bytes32[](3);
        for (uint256 i; i < 3; i++) { sl[i] = bytes32(uint256(start) + (uint256(sparse[i]) % 4)); }
        r = e.extsload(sl);
        assertEq(r.length, 3);
        for (uint256 i; i < 3; i++) assertEq(r[i], vals[uint256(sparse[i]) % 4]);
        bytes32[] memory tv = new bytes32[](3);
        for (uint256 i; i < 3; i++) { sl[i] = sparse[i]; tv[i] = keccak256(abi.encode(i, sparse[i])); }
        r = e.tThenRead(sl, tv);
        assertEq(r.length, 3);
        // later writes to the same slot win
        for (uint256 i; i < 3; i++) {
            bytes32 expv = tv[i];
            for (uint256 j = i + 1; j < 3; j++) if (sl[j] == sl[i]) expv = tv[j];
            assertEq(r[i], expv);
        }
        bytes32[] memory empty = new bytes32[](0);
        assertEq(e.exttload(empty).length, 0);
        assertEq(e.extsload(empty).length, 0);
    }
}
