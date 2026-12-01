// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell unlock-close under A2 (src/PoolManager.sol:112, :113, :361).
// A currency R whose PoolManager balance rises or falls with no transfer, placed before sync, between sync and settle,
// between settle and the end of unlock, between two unlocks, inside a reverted inner call and inside another
// account's bracket. src/ is unchanged. Every scenario is run against a control: the same world and the same network
// events with the attackers idle. A third reference, the baseline, has neither events nor attackers.
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {Currency} from "../../src/types/Currency.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {Actor, Op, K} from "./Kit43.sol";
import {A2WorldBase, RW, H3, Ev, Fin} from "./A2World.sol";

contract A2RebaseTest is A2WorldBase {
    using TransientStateLibrary for IPoolManager;

    RW internal w;
    Fin internal ctl;
    Fin internal base;
    uint256 internal B; // R balance of the PoolManager at the start
    address internal R;
    address internal S;

    function setUp() public {
        w = _mk();
        R = address(w.r);
        S = address(w.s);
        B = w.r.balanceOf(address(w.m));
    }

    function _evs() internal pure returns (Ev[] memory e) {
        e = new Ev[](0);
    }

    function _evs(Ev memory a) internal pure returns (Ev[] memory e) {
        e = new Ev[](1);
        e[0] = a;
    }

    function _evs(Ev memory a, Ev memory b) internal pure returns (Ev[] memory e) {
        e = new Ev[](2);
        e[0] = a;
        e[1] = b;
    }

    function _start(string memory name, Ev[] memory evs) internal {
        emit log_string(name);
        emit log_named_decimal_uint("PoolManager R at start", B, 18);
        emit log_named_decimal_uint("PoolManager S at start", w.s.balanceOf(address(w.m)), 18);
        emit log_named_decimal_uint("PoolManager native at start", address(w.m).balance, 18);
        H3 memory h = _hold(w, address(w.honest));
        emit log_named_decimal_uint("honest R wallet plus claims at start", h.r, 18);
        uint256 snap = vm.snapshotState();
        Fin memory b = _finish(w);
        vm.revertToState(snap);
        base = b;
        snap = vm.snapshotState();
        for (uint256 i = 0; i < evs.length; i++) {
            _apply(w, evs[i]);
        }
        Fin memory c = _finish(w);
        vm.revertToState(snap);
        ctl = c;
        require(b.fullExit, "baseline exit");
    }

    function _shared() internal returns (bool s) {
        w.m.sync(Currency.wrap(S));
        s = _synced(w) == S;
        w.m.sync(Currency.wrap(address(0)));
    }

    function _go(Actor who, Op[] memory ops) internal returns (bool ok, bytes memory ret) {
        (ok, ret) = who.run(ops);
        _clean(w);
    }

    function _must(Actor who, Op[] memory ops) internal {
        (bool ok,) = _go(who, ops);
        assertTrue(ok, "unlock reverted");
    }

    function _mustFail(Actor who, Op[] memory ops, bytes4 sel) internal {
        (bool ok, bytes memory ret) = _go(who, ops);
        assertFalse(ok, "unlock went through");
        assertEq(_sel(ret), sel, "revert reason");
    }

    function _log(string memory tag, Fin memory f) internal {
        emit log_named_string(string.concat(tag, ": honest full exit"), f.fullExit ? "went through" : "reverted");
        if (!f.fullExit) {
            emit log_named_string(
                string.concat(tag, ": honest exit of S and native with R kept as claims"), f.otherExit ? "went through" : "reverted"
            );
        }
        emit log_named_decimal_uint(string.concat(tag, ": honest R wallet"), f.honR, 18);
        emit log_named_decimal_uint(string.concat(tag, ": honest R claims unpaid"), f.honRUnpaid, 18);
        emit log_named_decimal_uint(string.concat(tag, ": honest S wallet"), f.honS, 18);
        emit log_named_decimal_uint(string.concat(tag, ": honest native wallet"), f.honNat, 18);
        emit log_named_decimal_uint(string.concat(tag, ": PoolManager R left"), f.pmR, 18);
        emit log_named_decimal_uint(string.concat(tag, ": attackers R"), f.attR, 18);
        emit log_named_decimal_uint(string.concat(tag, ": attackers S"), f.attS, 18);
        emit log_named_decimal_uint(string.concat(tag, ": attackers native"), f.attNat, 18);
    }

    /// honest leaves; compare with the control. rGain is what both attackers together hold in R above the control.
    function _end(int256 rGain, int256 honRvsCtl) internal returns (Fin memory f) {
        _clean(w);
        f = _finish(w);
        _clean(w);
        _log("baseline", base);
        _log("control", ctl);
        _log("attacked", f);
        emit log_named_int("attackers R above the control, wei", int256(f.attR) - int256(ctl.attR));
        emit log_named_int("honest R wallet above the control, wei", int256(f.honR) - int256(ctl.honR));
        assertEq(f.attS, 2 * FUND, "attackers S");
        assertEq(f.attNat, 2 * FUND, "attackers native");
        assertEq(int256(f.attR) - int256(ctl.attR), rGain, "attackers R against control");
        assertEq(f.honS, ctl.honS, "honest S against control");
        assertEq(f.honNat, ctl.honNat, "honest native against control");
        assertEq(f.honS, base.honS, "honest S against baseline");
        assertEq(f.honNat, base.honNat, "honest native against baseline");
        assertTrue(f.fullExit || f.otherExit, "honest could not take S and native");
        assertEq(int256(f.honR) - int256(ctl.honR), honRvsCtl, "honest R against control");
    }

    function _rise() internal view returns (uint256) {
        return B * 11000 / 10000 - B;
    }

    // ---------------- rises ----------------

    function test_a01_riseBeforeSync() public {
        _start("a01 rise of 10 percent, then sync(R), settle", _evs(Ev(0, 11000)));
        w.r.rebase(11000);
        _must(w.a1, _ops(_op(K.SYNC, R, address(0), 0), _op(K.SETTLE_TAKE, R, address(0), 0)));
        assertEq(w.a1.lastPaid(), 0, "credit");
        Fin memory f = _end(0, 0);
        assertEq(f.pmR, ctl.pmR, "the rise stays in the PoolManager as surplus");
    }

    function test_a02_riseBetweenSyncAndSettle() public {
        _start("a02 sync(R), rise of 10 percent, settle, take", _evs(Ev(0, 11000)));
        _must(w.a1, _ops(_op(K.SYNC, R, address(0), 0), _op(K.REBASE, R, address(0), 11000), _op(K.SETTLE_TAKE, R, address(0), 0)));
        emit log_named_decimal_uint("credit of the settle", w.a1.lastPaid(), 18);
        assertEq(w.a1.lastPaid(), _rise(), "credit is the rise of the PoolManager balance");
        Fin memory f = _end(int256(_rise()), 0);
        assertEq(f.pmR + _rise(), ctl.pmR, "the PoolManager surplus of the control is what the settler took");
    }

    function test_a03_riseAfterSettle() public {
        _start("a03 sync(R), pay 1 R, settle, rise of 10 percent, take 1 R", _evs(Ev(0, 11000)));
        Op[] memory ops = _ops(
            _op(K.SYNC, R, address(0), 0),
            _op(K.PAY_TOKEN, R, address(0), 1 ether),
            _op(K.SETTLE, address(0), address(0), 0),
            _op(K.REBASE, R, address(0), 11000),
            _op(K.TAKE, R, address(w.a1), 1 ether)
        );
        _must(w.a1, ops);
        assertEq(w.a1.lastPaid(), 1 ether);
        _end(-int256(0.1 ether), 0);
    }

    function test_a03b_takeBeforeRiseRepayAfter() public {
        _start("a03b take every R the PoolManager holds, rise of 10 percent, pay the same number back", _evs(Ev(0, 11000)));
        _must(w.a1, _ops(_op(K.TAKE, R, address(w.a1), B), _op(K.REBASE, R, address(0), 11000), _op(K.CLOSE, R, address(0), 0)));
        Fin memory f = _end(int256(_rise()), 0);
        assertEq(f.pmR + _rise(), ctl.pmR);
    }

    function test_a04_riseBetweenTwoUnlocks() public {
        _start("a04 sync(R) outside an unlock, an empty unlock, rise of 10 percent, a second unlock with settle and take", _evs(Ev(0, 11000)));
        bool shared = _shared();
        w.a1.direct(_ops(_op(K.SYNC, R, address(0), 0)));
        _clean(w);
        _must(w.a1, new Op[](0));
        w.r.rebase(11000);
        _must(w.a1, _ops(_op(K.SETTLE_TAKE, R, address(0), 0)));
        emit log_named_string("mode", shared ? "one shared transient storage" : "--isolate");
        emit log_named_decimal_uint("credit of the settle", w.a1.lastPaid(), 18);
        assertEq(w.a1.lastPaid(), shared ? _rise() : 0);
        _end(shared ? int256(_rise()) : int256(0), 0);
    }

    function test_a04b_secondCallerSettlesTheFirstCallersSync() public {
        _start("a04b first: sync(R); rise of 10 percent; second: unlock, settle, take", _evs(Ev(0, 11000)));
        bool shared = _shared();
        w.a1.direct(_ops(_op(K.SYNC, R, address(0), 0)));
        w.r.rebase(11000);
        _must(w.a2, _ops(_op(K.SETTLE_TAKE, R, address(0), 0)));
        assertEq(w.a2.lastPaid(), shared ? _rise() : 0);
        _end(shared ? int256(_rise()) : int256(0), 0);
    }

    function test_a04c_honestCallsBetween() public {
        _start("a04c first: sync(R); rise; honest deposits 1 S and tries a native deposit; second: unlock, settle", _evs(Ev(0, 11000)));
        bool shared = _shared();
        w.a1.direct(_ops(_op(K.SYNC, R, address(0), 0)));
        w.r.rebase(11000);
        // honest native deposit with value and no sync of its own
        (bool ok, bytes memory ret) =
            _go(w.honest, _ops(_op(K.SETTLE, address(0), address(0), 1 ether), _op(K.MINT, address(0), address(w.honest), 1 ether)));
        if (shared) {
            assertFalse(ok);
            assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
            emit log_string("honest native deposit reverted with NonzeroNativeValue while R was synced by another account");
            // with its own sync(address(0)) first, as the comment at src/PoolManager.sol:348 advises, it would go through,
            // but that would also drop the stale sync; the honest ERC-20 deposit below overwrites it instead
        } else {
            assertTrue(ok);
            _must(w.honest, _ops(_op(K.BURN, address(0), address(w.honest), 1 ether), _op(K.TAKE, address(0), address(w.honest), 1 ether)));
        }
        _must(
            w.honest,
            _ops(
                _op(K.SYNC, S, address(0), 0),
                _op(K.PAY_TOKEN, S, address(0), 1 ether),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.MINT, S, address(w.honest), 1 ether)
            )
        );
        assertEq(w.honest.lastPaid(), 1 ether, "honest S credit");
        _must(w.a2, _ops(_op(K.SETTLE_TAKE, R, address(0), 0)));
        assertEq(w.a2.lastPaid(), 0, "the honest settle reset the synced currency");
        _must(w.honest, _ops(_op(K.BURN, S, address(w.honest), 1 ether), _op(K.TAKE, S, address(w.honest), 1 ether)));
        Fin memory f = _end(0, 0);
        assertEq(f.pmR, ctl.pmR);
    }

    function test_a05_riseInsideRevertedInnerCall() public {
        _start("a05 the rise, the sync or the settle sits in an inner call that reverts", _evs(Ev(0, 11000)));
        // (a) the rise is undone with the inner call
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _tryRevert(_ops(_op(K.REBASE, R, address(0), 11000))),
                _op(K.SETTLE_TAKE, R, address(0), 0)
            )
        );
        assertEq(w.a1.lastPaid(), 0, "(a) credit");
        assertEq(w.r.balanceOf(address(w.m)), B, "(a) rise undone");
        // (b) the sync is undone, the rise stays: the settle is a native settle of nothing
        _must(
            w.a1,
            _ops(
                _tryRevert(_ops(_op(K.SYNC, R, address(0), 0))),
                _op(K.REBASE, R, address(0), 11000),
                _op(K.SETTLE_TAKE, R, address(0), 0)
            )
        );
        assertEq(w.a1.lastPaid(), 0, "(b) credit");
        // (c) a settle and take inside a reverted inner call, then the same outside: one credit
        w.r.rebase(9091); // back to about the start
        uint256 b2 = w.r.balanceOf(address(w.m));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.SYS_CREDIT, R, address(w.m), 1 ether),
                _tryRevert(_ops(_op(K.SETTLE_TAKE, R, address(0), 0))),
                _op(K.SETTLE_TAKE, R, address(0), 0)
            )
        );
        assertEq(w.a1.lastPaid(), 1 ether, "(c) credit");
        assertEq(w.r.balanceOf(address(w.m)), b2, "(c) one payout");
        emit log_named_decimal_uint("(c) credit after the inner settle was reverted", w.a1.lastPaid(), 18);
    }

    function test_a06_oneRiseOneCredit() public {
        _start("a06 sync(R), rise, settle, settle, sync(R), settle, take", _evs(Ev(0, 11000)));
        Op[] memory ops = new Op[](7);
        ops[0] = _op(K.SYNC, R, address(0), 0);
        ops[1] = _op(K.REBASE, R, address(0), 11000);
        ops[2] = _op(K.SETTLE, address(0), address(0), 0);
        ops[3] = _op(K.SETTLE, address(0), address(0), 0);
        ops[4] = _op(K.SYNC, R, address(0), 0);
        ops[5] = _op(K.SETTLE, address(0), address(0), 0);
        ops[6] = _op(K.TAKE_ALL, R, address(0), 0);
        _must(w.a1, ops);
        assertEq(w.a1.paidLog(0), _rise(), "first credit");
        assertEq(w.a1.paidLog(1), 0, "second credit");
        assertEq(w.a1.paidLog(2), 0, "third credit");
        emit log_named_decimal_uint("first credit", w.a1.paidLog(0), 18);
        emit log_named_uint("second credit", w.a1.paidLog(1));
        emit log_named_uint("third credit", w.a1.paidLog(2));
        _end(int256(_rise()), 0);
    }

    function test_a07_creditGoesToWhoeverSettles() public {
        _start("a07 first: sync(R); second, inside the first's unlock: rise, settle, take. Then settleFor(honest)", _evs(Ev(0, 11000)));
        // settleFor the honest user leaves a credit nobody clears: the unlock reverts at line 112
        _mustFail(
            w.a1,
            _ops(_op(K.SYNC, R, address(0), 0), _op(K.REBASE, R, address(0), 11000), _op(K.SETTLE_FOR, address(w.honest), address(0), 0)),
            IPoolManager.CurrencyNotSettled.selector
        );
        assertEq(w.r.balanceOf(address(w.m)), B, "reverted unlock undid the rise");
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _call(w.a2, _ops(_op(K.REBASE, R, address(0), 11000), _op(K.SETTLE, address(0), address(0), 0))),
                _call(w.a2, _ops(_op(K.TAKE_ALL, R, address(0), 0)))
            )
        );
        assertEq(w.a2.lastPaid(), _rise());
        _end(int256(_rise()), 0);
    }

    function test_a08_riseInsideAnHonestBracket() public {
        _start("a08 honest: sync(R), pay 2 R, rise of 10 percent, settle, mint", _evs(Ev(0, 11000)));
        // an integration that mints exactly what it paid: the unlock reverts at line 112, nothing moves
        _mustFail(
            w.honest,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), 2 ether),
                _op(K.REBASE, R, address(0), 11000),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.MINT, R, address(w.honest), 2 ether)
            ),
            IPoolManager.CurrencyNotSettled.selector
        );
        // an integration that mints whatever it was credited: it is credited the rise as well
        _must(
            w.honest,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), 2 ether),
                _op(K.REBASE, R, address(0), 11000),
                _op(K.SETTLE_MINT, R, address(0), 0)
            )
        );
        uint256 credited = w.honest.lastPaid();
        emit log_named_decimal_uint("honest paid", 2 ether, 18);
        emit log_named_decimal_uint("honest was credited", credited, 18);
        assertEq(credited, (B + 2 ether) * 11000 / 10000 - B);
        _must(w.honest, _ops(_op(K.BURN, R, address(w.honest), credited), _op(K.TAKE, R, address(w.honest), credited)));
        Fin memory f = _finish(w);
        _log("control", ctl);
        _log("attacked", f);
        assertEq(f.attR, ctl.attR, "attackers idle");
        assertTrue(f.fullExit);
        assertEq(f.honS, ctl.honS);
        assertEq(f.honNat, ctl.honNat);
        assertGt(f.honR, ctl.honR, "the honest settler got the rise");
    }

    function test_a15_nestedUnlockAndMintAndClear() public {
        _start("a15 sync(R), rise, a nested unlock, settle, mint; later burn and take. Then the same with clear", _evs(Ev(0, 11000), Ev(1, 1 ether)));
        Op[] memory ops = _ops(
            _op(K.SYNC, R, address(0), 0),
            _op(K.REBASE, R, address(0), 11000),
            _try(_ops(_op(K.NESTED_UNLOCK, address(0), address(0), 0))),
            _op(K.SETTLE_MINT, R, address(0), 0)
        );
        _must(w.a1, ops);
        assertFalse(w.a1.lastTryOk(), "nested unlock went through");
        assertEq(_sel(w.a1.lastTryErr()), IPoolManager.AlreadyUnlocked.selector);
        uint256 d = w.a1.lastPaid();
        assertEq(d, _rise());
        assertEq(w.m.balanceOf(address(w.a1), _id(R)), d);
        _must(w.a1, _ops(_op(K.BURN, R, address(w.a1), d), _op(K.TAKE, R, address(w.a1), d)));
        // clear: the settler gives the credit up, the rise stays in the PoolManager
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.SYS_CREDIT, R, address(w.m), 1 ether),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.CLEAR, R, address(0), 1 ether)
            )
        );
        Fin memory f = _end(int256(d), 0);
        assertEq(f.pmR + d, ctl.pmR);
    }

    function test_a13_creditToThePoolManagerAlone() public {
        _start("a13 a credit of 1 R to the PoolManager with no transfer: before the sync, then inside the bracket", _evs(Ev(1, 1 ether), Ev(1, 1 ether)));
        w.r.sysCredit(address(w.m), 1 ether);
        _must(w.a1, _ops(_op(K.SYNC, R, address(0), 0), _op(K.SETTLE_TAKE, R, address(0), 0)));
        assertEq(w.a1.lastPaid(), 0, "a credit before the sync is nobody's");
        _mustFail(w.a1, _ops(_op(K.TAKE, R, address(w.a1), 1 ether)), IPoolManager.CurrencyNotSettled.selector);
        _must(
            w.a1, _ops(_op(K.SYNC, R, address(0), 0), _op(K.SYS_CREDIT, R, address(w.m), 1 ether), _op(K.SETTLE_TAKE, R, address(0), 0))
        );
        assertEq(w.a1.lastPaid(), 1 ether);
        Fin memory f = _end(int256(1 ether), 0);
        assertEq(f.pmR + 1 ether, ctl.pmR);
    }

    // ---------------- falls ----------------

    function test_a09_fallBetweenSyncAndSettle() public {
        _start("a09 sync(R), fall of 10 percent, settle", _evs(Ev(0, 9000)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.REBASE, R, address(0), 9000),
                _try(_ops(_op(K.SETTLE, address(0), address(0), 0)))
            )
        );
        assertFalse(w.a1.lastTryOk(), "settle after the fall went through");
        assertTrue(_isPanic11(w.a1.lastTryErr()), "expected Panic(0x11) from line 360");
        emit log_string("settle reverted with Panic(0x11)");
        if (_synced(w) == R) emit log_string("R is still the synced currency after the failed settle (shared transient storage)");
        Fin memory f = _end(0, 0);
        assertFalse(f.fullExit, "after a fall the PoolManager cannot pay every R claim");
        assertEq(f.honRUnpaid, ctl.honRUnpaid);
    }

    function test_a09b_fallBetweenSyncAndSettleWithPayment() public {
        _start("a09b sync(R), pay 100 R, fall of 10 percent, settle, take", _evs(Ev(0, 9000)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), 100 ether),
                _op(K.REBASE, R, address(0), 9000),
                _op(K.SETTLE_TAKE, R, address(0), 0)
            )
        );
        uint256 paid = w.a1.lastPaid();
        emit log_named_decimal_uint("credit for 100 R paid before the fall", paid, 18);
        assertEq(paid, (B + 100 ether) * 9000 / 10000 - B);
        // the settler bore the fall of the whole PoolManager balance; the honest user is paid in full
        _clean(w);
        Fin memory f = _finish(w);
        _log("control", ctl);
        _log("attacked", f);
        assertTrue(f.fullExit);
        assertLt(f.attR, ctl.attR, "the settler lost");
        emit log_named_decimal_uint("attackers R below the control", ctl.attR - f.attR, 18);
        assertEq(f.honS, ctl.honS);
        assertEq(f.honNat, ctl.honNat);
        assertGt(f.honR, ctl.honR);
    }

    function test_a10_fallOutsideAnyBracket() public {
        _start("a10 fall of 10 percent as its own event; then sync, settle; an unpaid take; honest S and native calls", _evs(Ev(0, 9000)));
        w.r.rebase(9000);
        _must(w.a1, _ops(_op(K.SYNC, R, address(0), 0), _op(K.SETTLE_TAKE, R, address(0), 0)));
        assertEq(w.a1.lastPaid(), 0);
        _mustFail(w.a1, _ops(_op(K.TAKE, R, address(w.a1), 1 ether)), IPoolManager.CurrencyNotSettled.selector);
        _mustFail(w.a1, _ops(_op(K.TAKE, S, address(w.a1), 1 ether)), IPoolManager.CurrencyNotSettled.selector);
        // users of S and native deposit and withdraw as before
        _must(
            w.honest,
            _ops(
                _op(K.SYNC, S, address(0), 0),
                _op(K.PAY_TOKEN, S, address(0), 1 ether),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.TAKE, S, address(w.honest), 1 ether)
            )
        );
        _must(w.honest, _ops(_op(K.SETTLE, address(0), address(0), 1 ether), _op(K.TAKE, address(0), address(w.honest), 1 ether)));
        Fin memory f = _end(0, 0);
        assertFalse(f.fullExit);
        assertTrue(f.otherExit);
        emit log_named_decimal_uint("R the honest user is owed and the PoolManager cannot pay", f.honRUnpaid, 18);
        assertEq(f.honRUnpaid, ctl.honRUnpaid);
    }

    function test_a11_fallWhileAnotherCurrencyIsSynced() public {
        _start("a11 sync(S), fall of R by 10 percent, pay 1 S, settle, take", _evs(Ev(0, 9000)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, S, address(0), 0),
                _op(K.REBASE, R, address(0), 9000),
                _op(K.PAY_TOKEN, S, address(0), 1 ether),
                _op(K.SETTLE_TAKE, S, address(0), 0)
            )
        );
        assertEq(w.a1.lastPaid(), 1 ether);
        _end(0, 0);
    }

    function test_a12_depositBeforeTheFallWithdrawAfter() public {
        _start("a12 attacker deposits 50 R as claims; fall of 10 percent; attacker burns the claims and takes 50 R", _evs(Ev(0, 9000)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), 50 ether),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.MINT, R, address(w.a1), 50 ether)
            )
        );
        w.r.rebase(9000);
        _must(w.a1, _ops(_op(K.BURN, R, address(w.a1), 50 ether), _op(K.TAKE, R, address(w.a1), 50 ether)));
        Fin memory f = _end(int256(5 ether), -int256(5 ether));
        assertEq(f.honRUnpaid, ctl.honRUnpaid + 5 ether, "the honest user bears the attacker's share of the fall");
    }

    function test_a12b_sameInsideOneUnlock() public {
        _start("a12b sync(R), pay 50 R, settle, fall of 10 percent, take 50 R, all in one unlock", _evs(Ev(0, 9000)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), 50 ether),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.REBASE, R, address(0), 9000),
                _op(K.TAKE, R, address(w.a1), 50 ether)
            )
        );
        Fin memory f = _end(int256(5 ether), -int256(5 ether));
        assertEq(f.honRUnpaid, ctl.honRUnpaid + 5 ether);
    }

    function test_a12c_sameWithNineTimesThePoolManagerBalance() public {
        _start("a12c sync(R), pay 9 times the PoolManager's R, settle, fall of 10 percent, take the same number", _evs(Ev(0, 9000)));
        uint256 X = 9 * B;
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _op(K.PAY_TOKEN, R, address(0), X),
                _op(K.SETTLE, address(0), address(0), 0),
                _op(K.REBASE, R, address(0), 9000),
                _op(K.TAKE, R, address(w.a1), X)
            )
        );
        emit log_named_decimal_uint("R left in the PoolManager after the unlock", w.r.balanceOf(address(w.m)), 18);
        assertEq(w.r.balanceOf(address(w.m)), 0);
        _clean(w);
        Fin memory f = _finish(w);
        _log("control", ctl);
        _log("attacked", f);
        emit log_named_decimal_uint("attackers R above the control", f.attR - ctl.attR, 18);
        assertEq(f.attR - ctl.attR, B * 9000 / 10000, "the attacker holds what the PoolManager still had after the fall");
        emit log_named_decimal_uint("honest R wallet below the control", ctl.honR - f.honR, 18);
        assertEq(ctl.honR - f.honR, B * 9000 / 10000, "the honest user gets no R out, where the control paid what was left");
        assertEq(f.honRUnpaid, B - base.pmR, "every R claim of the honest user is unpaid");
        assertTrue(f.otherExit, "S and native still leave");
        assertEq(f.honS, ctl.honS);
        assertEq(f.honNat, ctl.honNat);
    }

    function test_a14_debitOfThePoolManagerAlone() public {
        _start("a14 a debit of 1 R from the PoolManager with no transfer: inside the bracket, then outside", _evs(Ev(2, 1 ether)));
        _must(
            w.a1,
            _ops(
                _op(K.SYNC, R, address(0), 0),
                _tryRevert(_ops(_op(K.SYS_DEBIT, R, address(w.m), 1 ether), _op(K.SETTLE, address(0), address(0), 0)))
            )
        );
        w.m.sync(Currency.wrap(address(0)));
        w.r.sysDebit(address(w.m), 1 ether);
        Fin memory f = _end(0, 0);
        assertFalse(f.fullExit);
        assertEq(f.honRUnpaid, 1 ether - (base.pmR), "the honest user is short by the debit less the rounding surplus");
    }
}
