// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, unit core-code-plant-cells. Shared fixture: one PoolManager, two tokens, an ERC-20/ERC-20 pool,
// a native/ERC-20 pool, an honest user with positions and claims, and two attacker contracts.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams, SwapParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {Actor, Op, K} from "./Actor.sol";

struct World {
    PoolManager m;
    MockERC20 t0;
    MockERC20 t1;
    Actor honest;
    Actor first;
    Actor second;
    PoolKey key;
    PoolKey nkey;
}

struct Hold {
    uint256 t0;
    uint256 t1;
    uint256 nat;
}

abstract contract WorldBase is Test {
    using TransientStateLibrary for IPoolManager;

    uint160 constant SQRT_PRICE_1_1 = 79228162514264337593543950336;
    uint256 constant FUND = 1000 ether;
    int256 constant LIQ = 100 ether;
    uint256 constant CLAIM_T0 = 5 ether;
    uint256 constant CLAIM_NAT = 3 ether;

    function _op(K k, address a, address b, uint256 x) internal pure returns (Op memory) {
        return Op(k, a, b, x, "");
    }

    function _opd(K k, address a, bytes memory data) internal pure returns (Op memory) {
        return Op(k, a, address(0), 0, data);
    }

    function _mk() internal returns (World memory w) {
        w.m = new PoolManager(address(this));
        MockERC20 a = new MockERC20("A", "A", 18);
        MockERC20 b = new MockERC20("B", "B", 18);
        (w.t0, w.t1) = address(a) < address(b) ? (a, b) : (b, a);
        IPoolManager im = IPoolManager(address(w.m));
        w.honest = new Actor(im);
        w.first = new Actor(im);
        w.second = new Actor(im);
        address[3] memory who = [address(w.honest), address(w.first), address(w.second)];
        for (uint256 i = 0; i < 3; i++) {
            w.t0.mint(who[i], FUND);
            w.t1.mint(who[i], FUND);
            vm.deal(who[i], FUND);
        }
        w.key = PoolKey(Currency.wrap(address(w.t0)), Currency.wrap(address(w.t1)), 3000, 60, IHooks(address(0)));
        w.nkey = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(w.t1)), 3000, 60, IHooks(address(0)));
        w.m.initialize(w.key, SQRT_PRICE_1_1);
        w.m.initialize(w.nkey, SQRT_PRICE_1_1);

        Op[] memory ops = new Op[](12);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.key, ModifyLiquidityParams(-120, 120, LIQ, 0)));
        ops[1] = _op(K.CLOSE, address(w.t0), address(0), 0);
        ops[2] = _op(K.CLOSE, address(w.t1), address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, LIQ, 0)));
        ops[4] = _op(K.CLOSE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, address(w.t1), address(0), 0);
        ops[6] = _op(K.SYNC, address(w.t0), address(0), 0);
        ops[7] = _op(K.PAY_TOKEN, address(w.t0), address(0), CLAIM_T0);
        ops[8] = _op(K.SETTLE, address(0), address(0), 0);
        ops[9] = _op(K.MINT, address(w.t0), address(w.honest), CLAIM_T0);
        ops[10] = _op(K.SETTLE, address(0), address(0), CLAIM_NAT);
        ops[11] = _op(K.MINT, address(0), address(w.honest), CLAIM_NAT);
        w.honest.runStrict(ops);
    }

    /// the honest user removes its two positions and burns its claims, taking everything it is owed
    function _withdrawOps(World memory w) internal pure returns (Op[] memory ops) {
        ops = new Op[](10);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.key, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[1] = _op(K.CLOSE, address(w.t0), address(0), 0);
        ops[2] = _op(K.CLOSE, address(w.t1), address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[4] = _op(K.CLOSE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, address(w.t1), address(0), 0);
        ops[6] = _op(K.BURN, address(w.t0), address(w.honest), CLAIM_T0);
        ops[7] = _op(K.TAKE, address(w.t0), address(w.honest), CLAIM_T0);
        ops[8] = _op(K.BURN, address(0), address(w.honest), CLAIM_NAT);
        ops[9] = _op(K.TAKE, address(0), address(w.honest), CLAIM_NAT);
    }

    function _wallet(World memory w, address who) internal view returns (Hold memory h) {
        h.t0 = w.t0.balanceOf(who);
        h.t1 = w.t1.balanceOf(who);
        h.nat = who.balance;
    }

    /// wallet plus ERC-6909 claims at face value
    function _hold(World memory w, address who) internal view returns (Hold memory h) {
        h = _wallet(w, who);
        h.t0 += w.m.balanceOf(who, uint256(uint160(address(w.t0))));
        h.t1 += w.m.balanceOf(who, uint256(uint160(address(w.t1))));
        h.nat += w.m.balanceOf(who, 0);
    }

    function _mgr(World memory w) internal view returns (Hold memory h) {
        return _wallet(w, address(w.m));
    }

    function _logHold(string memory tag, Hold memory h) internal {
        emit log_named_decimal_uint(string.concat(tag, " t0"), h.t0, 18);
        emit log_named_decimal_uint(string.concat(tag, " t1"), h.t1, 18);
        emit log_named_decimal_uint(string.concat(tag, " native"), h.nat, 18);
    }

    function _sel(bytes memory ret) internal pure returns (bytes4 s) {
        if (ret.length >= 4) {
            assembly {
                s := mload(add(ret, 32))
            }
        }
    }

    function _clean(World memory w) internal view {
        IPoolManager im = IPoolManager(address(w.m));
        assertFalse(im.isUnlocked(), "lock left open");
        assertEq(im.getNonzeroDeltaCount(), 0, "nonzero delta count left");
    }
}
