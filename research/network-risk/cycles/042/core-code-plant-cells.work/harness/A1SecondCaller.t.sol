// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell unlock-close under A1. A second caller acts in the transient storage a first caller left.
// World A receives the attack, world B is the control: same honest steps, no attacker.
// Run WITHOUT --isolate: every external call of a test function then shares one transient storage.
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {Currency} from "../../src/types/Currency.sol";
import {SwapParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {SafeCast} from "../../src/libraries/SafeCast.sol";
import {Actor, Op, K} from "./Actor.sol";
import {World, Hold, WorldBase} from "./World.sol";

/// attacker token: balanceOf(manager) is whatever its owner sets, transfer always succeeds
contract ElasticToken {
    uint256 public bal;

    function set(uint256 b) external {
        bal = b;
    }

    function balanceOf(address) external view returns (uint256) {
        return bal;
    }

    function transfer(address, uint256) external pure returns (bool) {
        return true;
    }
}

contract A1SecondCallerTest is WorldBase {
    using TransientStateLibrary for IPoolManager;

    World A;
    World B;
    uint256 constant X = 2 ether; // below what the manager holds of each currency
    bool shared; // true when transient storage survives from one top-level call to the next

    function setUp() public {
        World memory a = _mk();
        World memory b = _mk();
        A = a;
        B = b;
        // left on purpose: a sync made in setUp, to see whether it is still there when the test starts
        a.m.sync(Currency.wrap(address(a.t1)));
    }

    function _detect() internal {
        IPoolManager im = IPoolManager(address(A.m));
        emit log_named_address("synced currency carried from setUp into the test", Currency.unwrap(im.getSyncedCurrency()));
        A.m.sync(Currency.wrap(address(A.t1)));
        shared = Currency.unwrap(im.getSyncedCurrency()) == address(A.t1);
        A.m.sync(Currency.wrap(address(0)));
        emit log_named_string("mode", shared ? "shared transient storage (no --isolate)" : "isolated calls (--isolate)");
    }

    function _attackersBefore() internal pure returns (Hold memory h) {
        h.t0 = 2 * FUND;
        h.t1 = 2 * FUND;
        h.nat = 2 * FUND;
    }

    /// closes every scenario: the attackers hold no more than they started with, the honest user withdraws
    /// everything in both worlds and ends with the same wallet, and the attacked manager holds at least the control.
    function _finish() internal {
        World memory a = A;
        World memory b = B;
        _clean(a);
        Hold memory f = _hold(a, address(a.first));
        Hold memory s = _hold(a, address(a.second));
        Hold memory before = _attackersBefore();
        _logHold("first after", f);
        _logHold("second after", s);
        assertLe(f.t0 + s.t0, before.t0, "attackers gained t0");
        assertLe(f.t1 + s.t1, before.t1, "attackers gained t1");
        assertLe(f.nat + s.nat, before.nat, "attackers gained native");

        _logHold("manager A before honest withdraws", _mgr(a));
        _logHold("manager B before honest withdraws", _mgr(b));
        a.honest.runStrict(_withdrawOps(a)); // a revert here is a freeze
        b.honest.runStrict(_withdrawOps(b));
        Hold memory ha = _hold(a, address(a.honest));
        Hold memory hb = _hold(b, address(b.honest));
        _logHold("honest A after withdrawing", ha);
        _logHold("honest B after withdrawing", hb);
        assertEq(ha.t0, hb.t0, "honest t0 differs from control");
        assertEq(ha.t1, hb.t1, "honest t1 differs from control");
        assertEq(ha.nat, hb.nat, "honest native differs from control");
        Hold memory ma = _mgr(a);
        Hold memory mb = _mgr(b);
        _logHold("manager A after honest withdrew", ma);
        _logHold("manager B after honest withdrew", mb);
        assertGe(ma.t0, mb.t0, "manager t0 below control");
        assertGe(ma.t1, mb.t1, "manager t1 below control");
        assertGe(ma.nat, mb.nat, "manager native below control");
        // what the attackers lost is what the attacked manager holds above the control
        assertEq(ma.t0 - mb.t0, before.t0 - f.t0 - s.t0, "t0 not conserved");
        assertEq(ma.nat - mb.nat, before.nat - f.nat - s.nat, "native not conserved");
    }

    function _one(Op memory o) internal pure returns (Op[] memory ops) {
        ops = new Op[](1);
        ops[0] = o;
    }

    function _two(Op memory o, Op memory p) internal pure returns (Op[] memory ops) {
        ops = new Op[](2);
        ops[0] = o;
        ops[1] = p;
    }

    function _three(Op memory o, Op memory p, Op memory q) internal pure returns (Op[] memory ops) {
        ops = new Op[](3);
        ops[0] = o;
        ops[1] = p;
        ops[2] = q;
    }

    function _payAndSettle(World memory w) internal pure returns (Op[] memory ops) {
        ops = _three(
            _op(K.SYNC, address(w.t0), address(0), 0),
            _op(K.PAY_TOKEN, address(w.t0), address(0), X),
            _op(K.SETTLE, address(0), address(0), 0)
        );
    }

    function _append(Op[] memory a, Op memory o) internal pure returns (Op[] memory ops) {
        ops = new Op[](a.length + 1);
        for (uint256 i = 0; i < a.length; i++) {
            ops[i] = a[i];
        }
        ops[a.length] = o;
    }

    // 01. first unlocks and returns; second then calls every guarded function with no unlock of its own
    function test_A1_01_unlockReturn_thenSecondWithoutUnlock() public {
        _detect();
        World memory a = A;
        a.first.runStrict(new Op[](0));
        _clean(a);
        Op[6] memory tries = [
            _op(K.TAKE, address(a.t0), address(a.second), X),
            _op(K.SETTLE, address(0), address(0), 0),
            _op(K.SETTLE_FOR, address(a.second), address(0), 0),
            _op(K.MINT, address(a.t0), address(a.second), X),
            _op(K.BURN, address(a.t0), address(a.honest), 1 ether),
            _op(K.CLEAR, address(a.t0), address(0), 0)
        ];
        for (uint256 i = 0; i < 6; i++) {
            (bool ok, bytes memory ret) = a.second.direct(_one(tries[i]));
            assertFalse(ok, "guarded call went through with the manager locked");
            assertEq(_sel(ret), IPoolManager.ManagerLocked.selector, "not ManagerLocked");
        }
        _finish();
    }

    // 02. first syncs an ERC-20 and leaves; second settles and tries to take a credit
    function test_A1_02_staleSync_secondSettlesForNothing() public {
        _detect();
        World memory a = A;
        (bool ok,) = a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        assertTrue(ok);
        (ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        assertTrue(ok, "settle of nothing must pass");
        assertEq(a.second.lastPaid(), 0, "second was credited without paying");
        _finish();
    }

    // 03. first syncs an ERC-20 and leaves; the honest user then pays native value without calling sync first
    function test_A1_03_staleSync_blocksNativeDeposit_untilSyncNative() public {
        _detect();
        World memory a = A;
        World memory b = B;
        a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        // honest swap: 1 native in, t1 out, paid with settle{value} and no sync, as CurrencySettler does
        SwapParams memory sp = SwapParams(true, -1 ether, 4295128740);
        Op[] memory swapOps = _three(
            _opd(K.SWAP, address(0), abi.encode(a.nkey, sp)),
            _op(K.CLOSE, address(0), address(0), 0),
            _op(K.CLOSE, address(a.t1), address(0), 0)
        );
        (bool ok, bytes memory ret) = a.honest.run(swapOps);
        if (shared) {
            assertFalse(ok, "native settle went through while an ERC-20 was synced");
            assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector, "not NonzeroNativeValue");
            emit log_string("blocked deposit: honest native settle reverted with NonzeroNativeValue");
            // lifted by anyone: sync(address(0)). Here the second attacker contract stands in for any account.
            (ok,) = a.second.direct(_one(_op(K.SYNC, address(0), address(0), 0)));
            assertTrue(ok);
            (ok,) = a.honest.run(swapOps);
        }
        assertTrue(ok, "honest swap still blocked after sync(address(0))");
        Op[] memory swapB = _three(
            _opd(K.SWAP, address(0), abi.encode(b.nkey, sp)),
            _op(K.CLOSE, address(0), address(0), 0),
            _op(K.CLOSE, address(b.t1), address(0), 0)
        );
        b.honest.runStrict(swapB);
        _finish();
    }

    // 03b. same, the honest integration follows the comment at PoolManager.sol:348 and syncs native first
    function test_A1_03b_staleSync_honestSyncsNativeFirst() public {
        _detect();
        World memory a = A;
        World memory b = B;
        a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        SwapParams memory sp = SwapParams(true, -1 ether, 4295128740);
        (bool ok,) = a.honest.run(
            _three(
                _opd(K.SWAP, address(0), abi.encode(a.nkey, sp)),
                _op(K.CLOSE_SYNC0, address(0), address(0), 0),
                _op(K.CLOSE, address(a.t1), address(0), 0)
            )
        );
        assertTrue(ok);
        b.honest.runStrict(
            _three(
                _opd(K.SWAP, address(0), abi.encode(b.nkey, sp)),
                _op(K.CLOSE_SYNC0, address(0), address(0), 0),
                _op(K.CLOSE, address(b.t1), address(0), 0)
            )
        );
        _finish();
    }

    // 04. a stale sync of each kind is in place while the honest user withdraws everything
    function test_A1_04_staleSync_withdrawalsNotBlocked() public {
        _detect();
        World memory a = A;
        a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        _finish();
    }

    function test_A1_04b_staleSyncOfT1_withdrawalsNotBlocked() public {
        _detect();
        World memory a = A;
        a.first.direct(_one(_op(K.SYNC, address(a.t1), address(0), 0)));
        _finish();
    }

    // 05. first syncs, transfers X and leaves without settling; second settles and takes the credit
    function test_A1_05_syncAndTransfer_secondCollectsFirstsTokens() public {
        _detect();
        World memory a = A;
        a.first.direct(
            _two(_op(K.SYNC, address(a.t0), address(0), 0), _op(K.PAY_TOKEN, address(a.t0), address(0), X))
        );
        (bool ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        assertTrue(ok);
        if (shared) {
            assertEq(a.second.lastPaid(), X, "second should collect exactly what first sent");
            assertEq(a.t0.balanceOf(address(a.second)), FUND + X);
        } else {
            assertEq(a.second.lastPaid(), 0);
        }
        assertEq(a.t0.balanceOf(address(a.first)), FUND - X);
        _finish();
    }

    // 06. first syncs; the honest user then takes tokens out; second settles against the fallen balance
    function test_A1_06_staleSync_honestTakes_secondSettleReverts() public {
        _detect();
        World memory a = A;
        World memory b = B;
        a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        Op[] memory hon = _two(
            _op(K.BURN, address(a.t0), address(a.honest), 1 ether), _op(K.TAKE, address(a.t0), address(a.honest), 1 ether)
        );
        a.honest.runStrict(hon);
        hon[0].a = address(b.t0);
        hon[0].b = address(b.honest);
        hon[1].a = address(b.t0);
        hon[1].b = address(b.honest);
        b.honest.runStrict(hon);
        (bool ok, bytes memory ret) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        if (shared) {
            assertFalse(ok, "settle after the balance fell must revert at line 360");
            assertEq(ret, abi.encodeWithSignature("Panic(uint256)", 0x11), "not an arithmetic panic");
        } else {
            assertTrue(ok);
            assertEq(a.second.lastPaid(), 0);
        }
        // put the honest claims back so that the common withdrawal applies
        Op[] memory back = new Op[](4);
        back[0] = _op(K.SYNC, address(a.t0), address(0), 0);
        back[1] = _op(K.PAY_TOKEN, address(a.t0), address(0), 1 ether);
        back[2] = _op(K.SETTLE, address(0), address(0), 0);
        back[3] = _op(K.MINT, address(a.t0), address(a.honest), 1 ether);
        a.honest.runStrict(back);
        back[0].a = address(b.t0);
        back[1].a = address(b.t0);
        back[3].a = address(b.t0);
        back[3].b = address(b.honest);
        b.honest.runStrict(back);
        _finish();
    }

    // 07. first syncs and transfers; the honest user then deposits the same token with its own sync
    function test_A1_07_staleSyncAndTransfer_honestDepositCreditedExactly() public {
        _detect();
        World memory a = A;
        World memory b = B;
        a.first.direct(
            _two(_op(K.SYNC, address(a.t0), address(0), 0), _op(K.PAY_TOKEN, address(a.t0), address(0), X))
        );
        Op[] memory dep = new Op[](5);
        dep[0] = _op(K.SYNC, address(a.t0), address(0), 0);
        dep[1] = _op(K.PAY_TOKEN, address(a.t0), address(0), 2 ether);
        dep[2] = _op(K.SETTLE, address(0), address(0), 0);
        dep[3] = _op(K.MINT, address(a.t0), address(a.honest), 2 ether);
        dep[4] = _op(K.BURN, address(a.t0), address(a.honest), 2 ether);
        Op[] memory depTake = _append(dep, _op(K.TAKE, address(a.t0), address(a.honest), 2 ether));
        a.honest.runStrict(depTake);
        assertEq(a.honest.lastPaid(), 2 ether, "honest credited something other than what it paid");
        for (uint256 i = 0; i < depTake.length; i++) {
            if (depTake[i].a == address(a.t0)) depTake[i].a = address(b.t0);
            if (depTake[i].b == address(a.honest)) depTake[i].b = address(b.honest);
        }
        b.honest.runStrict(depTake);
        // the second caller now finds nothing to collect: first's X stays in the manager as surplus
        (bool ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        assertTrue(ok);
        assertEq(a.second.lastPaid(), 0);
        _finish();
    }

    // 08. take without paying, by first and by second inside first's unlock
    function test_A1_08_unsettledTakeReverts() public {
        _detect();
        World memory a = A;
        (bool ok, bytes memory ret) = a.first.run(_one(_op(K.TAKE, address(a.t0), address(a.first), X)));
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        Op[] memory inner = _one(_op(K.TAKE, address(a.t0), address(a.second), X));
        (ok, ret) = a.first.run(_one(_opd(K.CALL_ACTOR, address(a.second), abi.encode(inner))));
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        // native as well
        (ok, ret) = a.first.run(_one(_op(K.TAKE, address(0), address(a.second), X)));
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        // a credit left open reverts too
        (ok, ret) = a.first.run(_payAndSettle(a));
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        _finish();
    }

    // 09. settleFor: first pays for second, second takes inside the same unlock; and the same left open
    function test_A1_09_settleForSecond() public {
        _detect();
        World memory a = A;
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.SYNC, address(a.t0), address(0), 0);
        ops[1] = _op(K.PAY_TOKEN, address(a.t0), address(0), X);
        ops[2] = _op(K.SETTLE_FOR, address(a.second), address(0), 0);
        ops[3] = _opd(K.CALL_ACTOR, address(a.second), abi.encode(_one(_op(K.TAKE, address(a.t0), address(a.second), X))));
        (bool ok,) = a.first.run(ops);
        assertTrue(ok);
        assertEq(a.t0.balanceOf(address(a.second)), FUND + X);
        assertEq(a.t0.balanceOf(address(a.first)), FUND - X);
        // credit to second left open: the whole unlock reverts and first keeps its tokens
        Op[] memory open = new Op[](3);
        open[0] = ops[0];
        open[1] = ops[1];
        open[2] = ops[2];
        bytes memory ret;
        (ok, ret) = a.first.run(open);
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        assertEq(a.t0.balanceOf(address(a.first)), FUND - X);
        // second then opens its own unlock and tries to take the credit that was rolled back
        (ok, ret) = a.second.run(_one(_op(K.TAKE, address(a.t0), address(a.second), X)));
        assertFalse(ok);
        _finish();
    }

    // 10. first mints claims; second tries to burn first's and the honest user's claims
    function test_A1_10_mint_thenSecondBurns() public {
        _detect();
        World memory a = A;
        a.first.runStrict(_append(_payAndSettle(a), _op(K.MINT, address(a.t0), address(a.first), X)));
        (bool ok,) = a.second.run(
            _two(_op(K.BURN, address(a.t0), address(a.first), X), _op(K.TAKE, address(a.t0), address(a.second), X))
        );
        assertFalse(ok, "second burned first's claims without allowance");
        (ok,) = a.second.run(
            _two(
                _op(K.BURN, address(a.t0), address(a.honest), 1 ether),
                _op(K.TAKE, address(a.t0), address(a.second), 1 ether)
            )
        );
        assertFalse(ok, "second burned the honest user's claims");
        (ok,) = a.second.run(
            _two(_op(K.BURN, address(0), address(a.honest), 1 ether), _op(K.TAKE, address(0), address(a.second), 1 ether))
        );
        assertFalse(ok, "second burned the honest user's native claims");
        // inside first's unlock, as a nested caller
        Op[] memory inner = _two(
            _op(K.BURN, address(a.t0), address(a.honest), 1 ether), _op(K.TAKE, address(a.t0), address(a.second), 1 ether)
        );
        (ok,) = a.first.run(_one(_opd(K.CALL_ACTOR, address(a.second), abi.encode(inner))));
        assertFalse(ok);
        // with first's approval second may burn first's claims: first's own funds move to second
        a.first.approveClaims(address(a.second), uint256(uint160(address(a.t0))), X);
        (ok,) = a.second.run(
            _two(_op(K.BURN, address(a.t0), address(a.first), X), _op(K.TAKE, address(a.t0), address(a.second), X))
        );
        assertTrue(ok);
        _finish();
    }

    // 11. first pays and clears; second finds nothing
    function test_A1_11_clear_thenSecond() public {
        _detect();
        World memory a = A;
        a.first.runStrict(_append(_payAndSettle(a), _op(K.CLEAR, address(a.t0), address(0), X)));
        (bool ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        assertTrue(ok);
        assertEq(a.second.lastPaid(), 0);
        (ok,) = a.second.run(_one(_op(K.TAKE, address(a.t0), address(a.second), X)));
        assertFalse(ok);
        (ok,) = a.second.run(_one(_op(K.CLEAR, address(a.t0), address(0), X)));
        assertFalse(ok, "clear of a delta the caller does not have");
        _finish();
    }

    // 12. a reverted inner call: its sync, transfer and settle are rolled back with it
    function test_A1_12_revertedInnerCall() public {
        _detect();
        World memory a = A;
        Op[] memory pay = _payAndSettle(a);
        // take, then "pay" inside a call that reverts: still owed
        (bool ok, bytes memory ret) = a.first.run(
            _two(_op(K.TAKE, address(a.t0), address(a.first), X), _opd(K.TRY_REVERT, address(0), abi.encode(pay)))
        );
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        // take, reverted payment, real payment
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.TAKE, address(a.t0), address(a.first), X);
        ops[1] = _opd(K.TRY_REVERT, address(0), abi.encode(pay));
        ops[2] = pay[0];
        ops[3] = pay[1];
        ops[4] = pay[2];
        (ok,) = a.first.run(ops);
        assertTrue(ok);
        // a sync made inside a reverted call does not block the native settle that follows
        Op[] memory nat = new Op[](3);
        nat[0] = _opd(K.TRY_REVERT, address(0), abi.encode(_one(_op(K.SYNC, address(a.t0), address(0), 0))));
        nat[1] = _op(K.SETTLE, address(0), address(0), 1 ether);
        nat[2] = _op(K.TAKE, address(0), address(a.first), 1 ether);
        (ok,) = a.first.run(nat);
        assertTrue(ok);
        // a reverted unlock by second inside first's unlock leaves first able to finish
        Op[] memory nested = new Op[](2);
        nested[0] = _opd(K.TRY, address(0), abi.encode(_one(_op(K.NESTED_UNLOCK, address(0), address(0), 0))));
        nested[1] = _opd(
            K.TRY,
            address(0),
            abi.encode(_one(_opd(K.CALL_ACTOR, address(a.second), abi.encode(_one(_op(K.NESTED_UNLOCK, address(0), address(0), 0))))))
        );
        (ok,) = a.first.run(nested);
        assertTrue(ok);
        _finish();
    }

    // 13. unlock inside unlock
    function test_A1_13_nestedUnlock() public {
        _detect();
        World memory a = A;
        (bool ok, bytes memory ret) = a.first.run(_one(_op(K.NESTED_UNLOCK, address(0), address(0), 0)));
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.AlreadyUnlocked.selector);
        (ok, ret) = a.first.run(
            _one(_opd(K.CALL_ACTOR, address(a.second), abi.encode(_one(_op(K.NESTED_UNLOCK, address(0), address(0), 0)))))
        );
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.AlreadyUnlocked.selector);
        _finish();
    }

    // 14. second takes inside first's unlock and first pays for it
    function test_A1_14_secondTakes_firstPaysForIt() public {
        _detect();
        World memory a = A;
        Op[] memory ops = new Op[](4);
        ops[0] = _opd(K.CALL_ACTOR, address(a.second), abi.encode(_one(_op(K.TAKE, address(a.t0), address(a.second), X))));
        ops[1] = _op(K.SYNC, address(a.t0), address(0), 0);
        ops[2] = _op(K.PAY_TOKEN, address(a.t0), address(0), X);
        ops[3] = _op(K.SETTLE_FOR, address(a.second), address(0), 0);
        (bool ok,) = a.first.run(ops);
        assertTrue(ok);
        assertEq(a.t0.balanceOf(address(a.second)), FUND + X);
        assertEq(a.t0.balanceOf(address(a.first)), FUND - X);
        _finish();
    }

    // 15. first syncs its own token whose balance it controls
    function test_A1_15_staleSyncOfElasticToken() public {
        _detect();
        World memory a = A;
        ElasticToken e = new ElasticToken();
        a.first.direct(_one(_op(K.SYNC, address(e), address(0), 0)));
        e.set(1e30);
        // second settles: credited 1e30 of the elastic token only, takes it, nothing else moves
        (bool ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(e), address(0), 0)));
        assertTrue(ok);
        if (shared) assertEq(a.second.lastPaid(), 1e30);
        // tries to use the elastic credit to take a real token
        a.first.direct(_one(_op(K.SYNC, address(e), address(0), 0)));
        e.set(2e30);
        (ok,) = a.second.run(_two(_op(K.SETTLE, address(0), address(0), 0), _op(K.TAKE, address(a.t0), address(a.second), X)));
        assertFalse(ok, "a credit in one currency paid for a take in another");
        // a balance above the int128 cap
        a.first.direct(_one(_op(K.SYNC, address(e), address(0), 0)));
        e.set(type(uint256).max);
        bytes memory ret;
        (ok, ret) = a.second.run(_one(_op(K.SETTLE, address(0), address(0), 0)));
        if (shared) {
            assertFalse(ok);
            assertEq(_sel(ret), SafeCast.SafeCastOverflow.selector);
        }
        // the honest user pays native while the elastic token is still synced
        (ok, ret) = a.honest.run(_two(_op(K.SETTLE, address(0), address(0), 1 ether), _op(K.TAKE, address(0), address(a.honest), 1 ether)));
        if (shared) {
            assertFalse(ok);
            assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
        } else {
            assertTrue(ok);
        }
        _finish();
    }

    // 16. first leaves a sync of t0 plus a transfer; the honest user then deposits native with sync(0) first;
    //     second finds the synced currency reset and collects nothing
    function test_A1_16_staleSyncAndTransfer_thenNativeSync() public {
        _detect();
        World memory a = A;
        a.first.direct(
            _two(_op(K.SYNC, address(a.t0), address(0), 0), _op(K.PAY_TOKEN, address(a.t0), address(0), X))
        );
        (bool ok,) = a.honest.run(
            _three(
                _op(K.SYNC, address(0), address(0), 0),
                _op(K.SETTLE, address(0), address(0), 1 ether),
                _op(K.TAKE, address(0), address(a.honest), 1 ether)
            )
        );
        assertTrue(ok);
        (ok,) = a.second.run(_one(_op(K.SETTLE_ALL_CREDIT, address(a.t0), address(0), 0)));
        assertTrue(ok);
        assertEq(a.second.lastPaid(), 0);
        _finish();
    }

    // 17. first leaves a sync of t0; second pays native value "for" the honest user and others
    function test_A1_17_staleSync_settleForWithValue() public {
        _detect();
        World memory a = A;
        a.first.direct(_one(_op(K.SYNC, address(a.t0), address(0), 0)));
        (bool ok, bytes memory ret) = a.second.run(_one(_op(K.SETTLE_FOR, address(a.honest), address(0), 1 ether)));
        assertFalse(ok);
        if (shared) assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
        else assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        _finish();
    }
    // 18. the second caller is called by the honest user between its transfer and its settle (a callback the honest
    //     flow would have to make). It settles and takes the honest user's tokens. The honest unlock then cannot net out.
    function test_A1_18_secondSettlesInsideHonestPayment() public {
        _detect();
        World memory a = A;
        Op[] memory inner = _two(_op(K.SETTLE, address(0), address(0), 0), _op(K.TAKE, address(a.t0), address(a.second), 2 ether));
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.SYNC, address(a.t0), address(0), 0);
        ops[1] = _op(K.PAY_TOKEN, address(a.t0), address(0), 2 ether);
        ops[2] = _opd(K.CALL_ACTOR, address(a.second), abi.encode(inner));
        ops[3] = _op(K.SETTLE, address(0), address(0), 0);
        ops[4] = _op(K.MINT, address(a.t0), address(a.honest), 2 ether);
        uint256 hBefore = a.t0.balanceOf(address(a.honest));
        (bool ok, bytes memory ret) = a.honest.run(ops);
        assertFalse(ok, "honest unlock completed although its payment was credited to the second caller");
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        assertEq(a.t0.balanceOf(address(a.honest)), hBefore, "honest tokens moved");
        assertEq(a.t0.balanceOf(address(a.second)), FUND, "second kept tokens");
        _finish();
    }

    // 19. inventory: what a first caller can leave in transient storage for the next call
    function test_A1_19_inventoryOfCarriedState() public {
        _detect();
        World memory a = A;
        IPoolManager im = IPoolManager(address(a.m));
        bytes32 reservesSlot = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
        // completed unlock with every kind of action
        Op[] memory ops = new Op[](9);
        ops[0] = _op(K.TAKE, address(a.t0), address(a.first), X);
        ops[1] = _op(K.SYNC, address(a.t0), address(0), 0);
        ops[2] = _op(K.PAY_TOKEN, address(a.t0), address(0), X + 1 ether);
        ops[3] = _op(K.SETTLE, address(0), address(0), 0);
        ops[4] = _op(K.MINT, address(a.t0), address(a.first), 1 ether);
        ops[5] = _op(K.BURN, address(a.t0), address(a.first), 1 ether);
        ops[6] = _op(K.CLEAR, address(a.t0), address(0), 1 ether);
        ops[7] = _op(K.SETTLE, address(0), address(0), 1 ether);
        ops[8] = _op(K.TAKE, address(0), address(a.first), 1 ether);
        a.first.runStrict(ops);
        assertFalse(im.isUnlocked());
        assertEq(im.getNonzeroDeltaCount(), 0);
        assertEq(Currency.unwrap(im.getSyncedCurrency()), address(0), "settle resets the synced currency (line 361)");
        assertEq(im.currencyDelta(address(a.first), Currency.wrap(address(a.t0))), 0);
        assertEq(im.currencyDelta(address(a.first), Currency.wrap(address(0))), 0);
        emit log_named_uint("reserves slot left after a completed unlock (stale, unused while the currency slot is 0)", uint256(im.exttload(reservesSlot)));
        // a sync inside an unlock that is not followed by settle
        a.first.runStrict(_one(_op(K.SYNC, address(a.t1), address(0), 0)));
        if (shared) assertEq(Currency.unwrap(im.getSyncedCurrency()), address(a.t1), "a sync without settle is the one value that stays");
        assertFalse(im.isUnlocked());
        assertEq(im.getNonzeroDeltaCount(), 0);
        // a reverted unlock leaves nothing
        a.m.sync(Currency.wrap(address(0)));
        (bool ok,) = a.first.run(_two(_op(K.SYNC, address(a.t1), address(0), 0), _op(K.TAKE, address(a.t0), address(a.first), X)));
        assertFalse(ok);
        assertEq(Currency.unwrap(im.getSyncedCurrency()), address(0), "a reverted unlock left a synced currency");
        assertFalse(im.isUnlocked());
        assertEq(im.getNonzeroDeltaCount(), 0);
        _finish();
    }
}
