// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell unlock-close under A2. Fixture: a PoolManager, a currency R whose balances change with no transfer,
// a plain ERC-20 S, the native asset, an R/S pool and a native/S pool, an honest user with a position in each pool and
// claims of R, S and native, and two attacker contracts.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {Actor, Op, K, ChangingToken} from "./Kit43.sol";

struct RW {
    PoolManager m;
    ChangingToken r;
    MockERC20 s;
    Actor honest;
    Actor a1;
    Actor a2;
    PoolKey rkey;
    PoolKey nkey;
}

struct H3 {
    uint256 r; // wallet plus claims
    uint256 s;
    uint256 nat;
}

/// a network event: k = 0 rebase by x basis points, 1 = credit x to the PoolManager, 2 = debit x from the PoolManager
struct Ev {
    uint8 k;
    uint256 x;
}

struct Fin {
    bool fullExit; // the honest user removed both positions and took every claim, R included
    bool otherExit; // when the full exit failed: the honest user took all S and native and kept R as claims
    uint256 honR; // R in the honest wallet at the end
    uint256 honS;
    uint256 honNat;
    uint256 honRUnpaid; // R claims the PoolManager could not pay
    uint256 pmR; // R left in the PoolManager
    uint256 attR; // both attackers, wallet plus claims
    uint256 attS;
    uint256 attNat;
}

abstract contract A2WorldBase is Test {
    using TransientStateLibrary for IPoolManager;

    uint160 constant SQRT_PRICE_1_1 = 79228162514264337593543950336;
    uint256 constant FUND = 1000 ether;
    int256 constant LIQ = 100 ether;
    uint256 constant CLAIM_R = 5 ether;
    uint256 constant CLAIM_S = 4 ether;
    uint256 constant CLAIM_NAT = 3 ether;
    bytes4 constant PANIC = 0x4e487b71;

    function _op(K k, address a, address b, uint256 x) internal pure returns (Op memory) {
        return Op(k, a, b, x, "");
    }

    function _opd(K k, address a, bytes memory data) internal pure returns (Op memory) {
        return Op(k, a, address(0), 0, data);
    }

    function _ops(Op memory a) internal pure returns (Op[] memory o) {
        o = new Op[](1);
        o[0] = a;
    }

    function _ops(Op memory a, Op memory b) internal pure returns (Op[] memory o) {
        o = new Op[](2);
        o[0] = a;
        o[1] = b;
    }

    function _ops(Op memory a, Op memory b, Op memory c) internal pure returns (Op[] memory o) {
        o = new Op[](3);
        o[0] = a;
        o[1] = b;
        o[2] = c;
    }

    function _ops(Op memory a, Op memory b, Op memory c, Op memory d) internal pure returns (Op[] memory o) {
        o = new Op[](4);
        o[0] = a;
        o[1] = b;
        o[2] = c;
        o[3] = d;
    }

    function _ops(Op memory a, Op memory b, Op memory c, Op memory d, Op memory e) internal pure returns (Op[] memory o) {
        o = new Op[](5);
        o[0] = a;
        o[1] = b;
        o[2] = c;
        o[3] = d;
        o[4] = e;
    }

    function _try(Op[] memory inner) internal pure returns (Op memory) {
        return Op(K.TRY, address(0), address(0), 0, abi.encode(inner));
    }

    function _tryRevert(Op[] memory inner) internal pure returns (Op memory) {
        return Op(K.TRY_REVERT, address(0), address(0), 0, abi.encode(inner));
    }

    function _call(Actor who, Op[] memory inner) internal pure returns (Op memory) {
        return Op(K.CALL_ACTOR, address(who), address(0), 0, abi.encode(inner));
    }

    function _mk() internal returns (RW memory w) {
        w.m = new PoolManager(address(this));
        w.r = new ChangingToken();
        w.s = new MockERC20("S", "S", 18);
        IPoolManager im = IPoolManager(address(w.m));
        w.honest = new Actor(im);
        w.a1 = new Actor(im);
        w.a2 = new Actor(im);
        address[3] memory who = [address(w.honest), address(w.a1), address(w.a2)];
        for (uint256 i = 0; i < 3; i++) {
            w.r.mint(who[i], FUND);
            w.s.mint(who[i], FUND);
            vm.deal(who[i], FUND);
        }
        w.rkey = address(w.r) < address(w.s)
            ? PoolKey(Currency.wrap(address(w.r)), Currency.wrap(address(w.s)), 3000, 60, IHooks(address(0)))
            : PoolKey(Currency.wrap(address(w.s)), Currency.wrap(address(w.r)), 3000, 60, IHooks(address(0)));
        w.nkey = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(w.s)), 3000, 60, IHooks(address(0)));
        w.m.initialize(w.rkey, SQRT_PRICE_1_1);
        w.m.initialize(w.nkey, SQRT_PRICE_1_1);
        address R = address(w.r);
        address S = address(w.s);
        Op[] memory ops = new Op[](17);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.rkey, ModifyLiquidityParams(-120, 120, LIQ, 0)));
        ops[1] = _op(K.CLOSE, R, address(0), 0);
        ops[2] = _op(K.CLOSE, S, address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, LIQ, 0)));
        ops[4] = _op(K.CLOSE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, S, address(0), 0);
        ops[6] = _op(K.SYNC, R, address(0), 0);
        ops[7] = _op(K.PAY_TOKEN, R, address(0), CLAIM_R);
        ops[8] = _op(K.SETTLE, address(0), address(0), 0);
        ops[9] = _op(K.MINT, R, address(w.honest), CLAIM_R);
        ops[10] = _op(K.SYNC, S, address(0), 0);
        ops[11] = _op(K.PAY_TOKEN, S, address(0), CLAIM_S);
        ops[12] = _op(K.SETTLE, address(0), address(0), 0);
        ops[13] = _op(K.MINT, S, address(w.honest), CLAIM_S);
        ops[14] = _op(K.SYNC, address(0), address(0), 0);
        ops[15] = _op(K.SETTLE, address(0), address(0), CLAIM_NAT);
        ops[16] = _op(K.MINT, address(0), address(w.honest), CLAIM_NAT);
        w.honest.runStrict(ops);
    }

    function _id(address a) internal pure returns (uint256) {
        return uint256(uint160(a));
    }

    /// the honest user removes both positions and takes every claim
    function _exitFull(RW memory w) internal pure returns (Op[] memory ops) {
        address R = address(w.r);
        address S = address(w.s);
        ops = new Op[](12);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.rkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[1] = _op(K.CLOSE, R, address(0), 0);
        ops[2] = _op(K.CLOSE, S, address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[4] = _op(K.CLOSE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, S, address(0), 0);
        ops[6] = _op(K.BURN, R, address(w.honest), CLAIM_R);
        ops[7] = _op(K.TAKE, R, address(w.honest), CLAIM_R);
        ops[8] = _op(K.BURN, S, address(w.honest), CLAIM_S);
        ops[9] = _op(K.TAKE, S, address(w.honest), CLAIM_S);
        ops[10] = _op(K.BURN, address(0), address(w.honest), CLAIM_NAT);
        ops[11] = _op(K.TAKE, address(0), address(w.honest), CLAIM_NAT);
    }

    /// the honest user removes both positions, takes all S and native, and keeps what it is owed in R as claims
    function _exitOther(RW memory w) internal pure returns (Op[] memory ops) {
        address R = address(w.r);
        address S = address(w.s);
        ops = new Op[](10);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.rkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[1] = _op(K.CLOSE_MINT, R, address(0), 0);
        ops[2] = _op(K.CLOSE, S, address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[4] = _op(K.CLOSE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, S, address(0), 0);
        ops[6] = _op(K.BURN, S, address(w.honest), CLAIM_S);
        ops[7] = _op(K.TAKE, S, address(w.honest), CLAIM_S);
        ops[8] = _op(K.BURN, address(0), address(w.honest), CLAIM_NAT);
        ops[9] = _op(K.TAKE, address(0), address(w.honest), CLAIM_NAT);
    }

    function _hold(RW memory w, address who) internal view returns (H3 memory h) {
        h.r = w.r.balanceOf(who) + w.m.balanceOf(who, _id(address(w.r)));
        h.s = w.s.balanceOf(who) + w.m.balanceOf(who, _id(address(w.s)));
        h.nat = who.balance + w.m.balanceOf(who, 0);
    }

    function _clean(RW memory w) internal view {
        IPoolManager im = IPoolManager(address(w.m));
        assertFalse(im.isUnlocked(), "lock left open");
        assertEq(im.getNonzeroDeltaCount(), 0, "nonzero delta count left");
    }

    function _synced(RW memory w) internal view returns (address) {
        return Currency.unwrap(IPoolManager(address(w.m)).getSyncedCurrency());
    }

    function _apply(RW memory w, Ev memory e) internal {
        if (e.k == 0) w.r.rebase(e.x);
        else if (e.k == 1) w.r.sysCredit(address(w.m), e.x);
        else w.r.sysDebit(address(w.m), e.x);
    }

    function _sel(bytes memory ret) internal pure returns (bytes4 s) {
        if (ret.length >= 4) {
            assembly {
                s := mload(add(ret, 32))
            }
        }
    }

    function _isPanic11(bytes memory e) internal pure returns (bool) {
        if (e.length != 36 || _sel(e) != PANIC) return false;
        uint256 code;
        assembly {
            code := mload(add(e, 36))
        }
        return code == 0x11;
    }

    /// the honest user leaves. First the full exit; when the PoolManager cannot pay R, the exit that keeps R as
    /// claims, followed by a take of as much R as the PoolManager holds.
    function _finish(RW memory w) internal returns (Fin memory f) {
        w.m.sync(Currency.wrap(address(0)));
        (f.fullExit,) = w.honest.run(_exitFull(w));
        if (!f.fullExit) {
            (f.otherExit,) = w.honest.run(_exitOther(w));
            uint256 owed = w.m.balanceOf(address(w.honest), _id(address(w.r)));
            uint256 have = w.r.balanceOf(address(w.m));
            uint256 x = owed < have ? owed : have;
            if (f.otherExit && x > 0) {
                (bool ok,) = w.honest.run(
                    _ops(_op(K.BURN, address(w.r), address(w.honest), x), _op(K.TAKE, address(w.r), address(w.honest), x))
                );
                require(ok, "partial R exit");
            }
        }
        f.honR = w.r.balanceOf(address(w.honest));
        f.honS = w.s.balanceOf(address(w.honest));
        f.honNat = address(w.honest).balance;
        f.honRUnpaid = w.m.balanceOf(address(w.honest), _id(address(w.r)));
        f.pmR = w.r.balanceOf(address(w.m));
        H3 memory a = _hold(w, address(w.a1));
        H3 memory b = _hold(w, address(w.a2));
        f.attR = a.r + b.r;
        f.attS = a.s + b.s;
        f.attNat = a.nat + b.nat;
    }
}
