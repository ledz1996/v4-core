// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell settle-subtraction under A3 (src/PoolManager.sol:360, :358-359, :285-286).
// The part cycle 42 left owed: protocol fee collection for address(0) and for the face id between sync(face) and
// settle, with the attacker as settler and with a second payer, on the same-unit face and on the face that rounds
// down to 1e12 wei. src/ is unchanged. Every scenario runs in one world twice: once untouched (control) and once attacked.
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IProtocolFees} from "../../src/interfaces/IProtocolFees.sol";
import {Currency} from "../../src/types/Currency.sol";
import {Actor, Op, K} from "./Kit43.sol";
import {FeeWorldBase, FW, Bal} from "./FeeWorld.sol";

struct Ctl {
    Bal honest;
    uint256 sinkNat;
    uint256 sinkX;
    uint256 pmNat;
    uint256 pmX;
}

abstract contract A3FeeBase is FeeWorldBase {
    FW internal w;
    Ctl internal ctl;
    uint256 internal F; // native protocol fee accrued at the start, wei
    uint256 internal FF; // protocol fee accrued under the face id, face units
    uint256 internal pm0; // native balance of the PoolManager at the start

    function setUp() public {
        w = _mk();
        F = _feeNat(w);
        FF = _feeFace(w);
        pm0 = address(w.m).balance;
        assertGt(F, 0, "native fee accrued");
        assertGt(FF, 0, "face fee accrued");
    }

    function _control() internal {
        uint256 snap = vm.snapshotState();
        (bool e, bool f) = _finish(w);
        assertTrue(e && f, "control: exit and fee collection");
        Ctl memory c;
        c.honest = _bal(w, address(w.honest));
        c.sinkNat = w.sink.balance;
        c.sinkX = w.x.balanceOf(w.sink);
        c.pmNat = address(w.m).balance;
        c.pmX = w.x.balanceOf(address(w.m));
        vm.revertToState(snap);
        ctl = c;
    }

    function _start(string memory name) internal {
        emit log_string(name);
        emit log_named_uint("face unit in wei", w.unit);
        emit log_named_uint("native protocol fee accrued, wei", F);
        emit log_named_uint("face-id protocol fee accrued, face units", FF);
        emit log_named_decimal_uint("PoolManager native at start", pm0, 18);
        _control();
        _log("attacker at start", w, address(w.att));
    }

    /// after the attack: balances, the honest full withdrawal, collection of what is left, comparison with the control.
    /// maxGain is the most the attacker and the payer together may end above their start, in wei of the native asset.
    function _end(uint256 maxGain, int256 expectSinkDelta) internal {
        _clean(w);
        _log("attacker after the attack", w, address(w.att));
        _log("payer after the attack", w, address(w.payer));
        emit log_named_decimal_uint("PoolManager native after the attack", address(w.m).balance, 18);
        emit log_named_decimal_uint("sink native after the attack", w.sink.balance, 18);
        uint256 two = _bal(w, address(w.att)).natTotal + _bal(w, address(w.payer)).natTotal;
        if (two > 2 * FUND) emit log_named_uint("attacker plus payer above their start by, wei", two - 2 * FUND);
        else emit log_named_uint("attacker plus payer below their start by, wei", 2 * FUND - two);
        assertLe(two, 2 * FUND + maxGain, "attacker and payer gained native");
        assertLe(_bal(w, address(w.att)).x + _bal(w, address(w.payer)).x, 2 * FUND, "attacker and payer gained X");
        (bool e, bool f) = _finish(w);
        assertTrue(e, "honest full withdrawal reverted");
        assertTrue(f, "fee collection after the withdrawal reverted");
        Bal memory h = _bal(w, address(w.honest));
        emit log_named_decimal_uint("honest native wallet after full withdrawal", h.natWallet, 18);
        emit log_named_decimal_uint("honest native wallet in the control", ctl.honest.natWallet, 18);
        emit log_named_decimal_uint("honest X after full withdrawal", h.x, 18);
        assertEq(h.natWallet, ctl.honest.natWallet, "honest native differs from control");
        assertEq(h.x, ctl.honest.x, "honest X differs from control");
        assertEq(h.claim0 + h.claimFace, 0, "honest claims left");
        emit log_named_decimal_uint("sink native at the end", w.sink.balance, 18);
        emit log_named_decimal_uint("sink native in the control", ctl.sinkNat, 18);
        emit log_named_decimal_uint("PoolManager native at the end", address(w.m).balance, 18);
        emit log_named_decimal_uint("PoolManager native in the control", ctl.pmNat, 18);
        assertEq(int256(w.sink.balance) - int256(ctl.sinkNat), expectSinkDelta, "sink native differs from control");
        assertGe(address(w.m).balance, ctl.pmNat, "PoolManager ends below the control");
    }

    function _fu(uint256 weiAmt) internal view returns (uint256) {
        return weiAmt / w.unit;
    }

    // ---- scenarios ----

    /// f01: the collection happens before the bracket
    function test_f01_collectBeforeSync() public {
        _start("f01 collect address(0) fees, then sync(face), settle");
        Op[] memory ops = new Op[](3);
        ops[0] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[1] = _op(K.SYNC, w.face, address(0), 0);
        ops[2] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.lastPaid(), 0, "credit");
        emit log_named_uint("credit of the settle", w.att.lastPaid());
        _end(0, 0);
    }

    /// f02: sync(face), collection of address(0) fees by anyone to the fixed sink, settle by the attacker
    function test_f02_collectNativeInsideBracket() public {
        _start("f02 sync(face), collect address(0) fees, settle");
        Op[] memory ops = new Op[](3);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.SETTLE, address(0), address(0), 0);
        (bool ok, bytes memory ret) = _run(w, w.att, ops);
        assertFalse(ok, "settle after the fall went through");
        if (w.unit == 1 || F >= 1e12) assertTrue(_isPanic11(ret), "expected Panic(0x11) from line 360");
        emit log_named_bytes("whole unlock reverted with", ret);
        assertEq(_feeNat(w), F, "the reverted unlock undid the collection");
        // same, with the settle in an inner call so the unlock goes on and the collection stays
        if (kind() != 0) {
            ops[2] = _try(_ops(_op(K.SETTLE, address(0), address(0), 0)));
            (ok,) = _run(w, w.att, ops);
            assertTrue(ok);
            assertFalse(w.att.lastTryOk(), "settle after the fall went through");
            assertTrue(_isPanic11(w.att.lastTryErr()), "expected Panic(0x11) from line 360");
            assertEq(_feeNat(w), 0);
            assertEq(w.sink.balance, F);
            assertEq(address(w.m).balance, pm0 - F);
            // the face is still the synced currency after the failed settle when the calls share one transient storage
            if (Currency.unwrap(_synced()) == w.face) {
                emit log_string("the face is still the synced currency after the failed settle (shared transient storage)");
                w.m.sync(Currency.wrap(address(0)));
            }
        }
        _end(0, 0);
    }

    function _synced() internal view returns (Currency) {
        return Currency.wrap(address(uint160(uint256(w.m.exttload(0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9)))));
    }

    function _sharedNow() internal returns (bool) {
        return _shared(w);
    }

    /// f03: sync(face), collection, the attacker forces native value back in, settle
    function test_f03_collectThenForcedSend() public {
        _start("f03 sync(face), collect address(0) fees, forced native send, settle");
        // (a) forced send of exactly the fee
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.FORCE_NATIVE, address(0), address(0), F);
        ops[3] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        emit log_named_uint("(a) forced send equal to the fee: credit in face units", w.att.lastPaid());
        assertEq(w.att.lastPaid(), 0, "credit after refill of the fee");
        assertEq(_bal(w, address(w.att)).natTotal, FUND - F, "attacker lost the fee");
        _end(0, 0);
    }

    function test_f03b_collectThenForcedSendMore() public {
        _start("f03b sync(face), collect address(0) fees, forced send of fee plus 1 native, settle, take through the face");
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.FORCE_NATIVE, address(0), address(0), F + 1 ether);
        ops[3] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        emit log_named_uint("credit in face units", w.att.lastPaid());
        assertEq(w.att.lastPaid(), _fu(1 ether), "credit is the forced send less the fee");
        assertEq(_bal(w, address(w.att)).natTotal, FUND - F, "attacker lost the fee");
        _end(0, 0);
    }

    /// f04: sync(face), collection, refill through the face, settle
    function test_f04_collectThenFaceRefill() public {
        _start("f04 sync(face), collect address(0) fees, face transfer of the fee to the PoolManager, settle");
        uint256 refill = (F + w.unit - 1) / w.unit;
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.PAY_TOKEN, w.face, address(0), refill + 5);
        ops[3] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        emit log_named_uint("face units paid in", refill + 5);
        emit log_named_uint("credit in face units", w.att.lastPaid());
        assertEq(w.att.lastPaid(), 5, "credit is the payment less the fee");
        assertEq(_bal(w, address(w.att)).natTotal, FUND - refill * w.unit, "attacker lost the fee");
        _end(0, 0);
    }

    /// f05: the controller names the attacker as recipient (a choice of the controller, a privileged role)
    function test_f05_collectToAttacker() public {
        _start("f05 sync(face), collect address(0) fees to the attacker, settle; then with a face refill");
        w.col.setAnyRecipient(true);
        if (kind() != 0) {
            Op[] memory ops = new Op[](3);
            ops[0] = _op(K.SYNC, w.face, address(0), 0);
            ops[1] = Op(K.COLLECT_TO, address(w.col), address(0), F / 2, abi.encode(address(w.att)));
            ops[2] = _try(_ops(_op(K.SETTLE, address(0), address(0), 0)));
            (bool ok,) = _run(w, w.att, ops);
            assertTrue(ok);
            assertFalse(w.att.lastTryOk());
            assertTrue(_isPanic11(w.att.lastTryErr()), "expected Panic(0x11) from line 360");
            w.m.sync(Currency.wrap(address(0)));
        } else {
            vm.prank(address(w.att));
            w.col.collectTo(address(w.att), address(0), F / 2);
        }
        assertEq(address(w.att).balance, FUND + F / 2, "the attacker holds what the controller sent it");
        Op[] memory o2 = new Op[](4);
        o2[0] = _op(K.SYNC, w.face, address(0), 0);
        o2[1] = Op(K.COLLECT_TO, address(w.col), address(0), 0, abi.encode(address(w.att)));
        o2[2] = _op(K.PAY_TOKEN, w.face, address(0), _fu(F - F / 2));
        o2[3] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok2,) = _run(w, w.att, o2);
        assertTrue(ok2);
        assertEq(w.att.lastPaid(), 0, "credit");
        emit log_named_uint("credit in face units after giving the second half back through the face", w.att.lastPaid());
        // the attacker ends with the half of the fee that the controller chose to send it and that it kept
        _end(F / 2, -int256(F));
    }

    /// f06: collection for the face id while the face is synced
    function test_f06_collectFaceIdWhileSynced() public {
        _start("f06 sync(face), collect face-id fees, settle");
        if (kind() != 0) {
            Op[] memory ops = new Op[](3);
            ops[0] = _op(K.SYNC, w.face, address(0), 0);
            ops[1] = _try(_ops(_op(K.COLLECT, address(w.col), w.face, 0)));
            ops[2] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
            (bool ok,) = _run(w, w.att, ops);
            assertTrue(ok);
            assertFalse(w.att.lastTryOk(), "collection of the synced face went through");
            assertEq(_sel(w.att.lastTryErr()), IProtocolFees.ProtocolFeeCurrencySynced.selector);
            assertEq(w.att.lastPaid(), 0);
        } else {
            Op[] memory ops = new Op[](2);
            ops[0] = _op(K.SYNC, w.face, address(0), 0);
            ops[1] = _op(K.COLLECT, address(w.col), w.face, 0);
            (bool ok, bytes memory ret) = _run(w, w.att, ops);
            assertFalse(ok);
            assertEq(_sel(ret), IProtocolFees.ProtocolFeeCurrencySynced.selector);
        }
        assertEq(_feeFace(w), FF, "face-id fee untouched");
        _end(0, 0);
    }

    /// f07: the face-id collection is let through by sync(address(0)), then the face is synced again
    function test_f07_collectFaceIdAfterReset() public {
        _start("f07 sync(face), sync(address(0)), collect face-id fees, sync(face), settle");
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.SYNC, address(0), address(0), 0);
        ops[2] = _op(K.COLLECT, address(w.col), w.face, 0);
        ops[3] = _op(K.SYNC, w.face, address(0), 0);
        ops[4] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.lastPaid(), 0, "credit");
        assertEq(_feeFace(w), 0);
        assertEq(w.sink.balance, FF * w.unit, "the sink holds the face-id fee as native balance");
        _end(0, 0);
    }

    /// f08: both collections inside a native bracket (value paid in, native taken back)
    function test_f08_collectInsideNativeBracket() public {
        _start("f08 settle with 1 native of value, collect face-id and address(0) fees, take 1 native");
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.SYNC, address(0), address(0), 0);
        ops[1] = _op(K.SETTLE, address(0), address(0), 1 ether);
        ops[2] = _op(K.COLLECT, address(w.col), w.face, 0);
        ops[3] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[4] = _op(K.TAKE, address(0), address(w.att), 1 ether);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.lastPaid(), 1 ether);
        _end(0, 0);
    }

    /// f09: a native take and a collection both lower the balance inside the bracket; the attacker refills both
    function test_f09_takeAndCollectInsideBracket() public {
        _start("f09 sync(face), native take of 1, collect address(0) fees, face refill of 1 plus the fee, settle, pay the native debt");
        uint256 refill = _fu(1 ether) + (F + w.unit - 1) / w.unit;
        Op[] memory ops = new Op[](6);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.TAKE, address(0), address(w.att), 1 ether);
        ops[2] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[3] = _op(K.PAY_TOKEN, w.face, address(0), refill);
        ops[4] = _op(K.SETTLE, address(0), address(0), 0);
        ops[5] = _op(K.CLOSE, address(0), address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.paidLog(0), 0, "credit of the face settle");
        assertEq(_bal(w, address(w.att)).natTotal, FUND - refill * w.unit, "attacker lost 1 native and the fee");
        _end(0, 0);
    }

    /// f10: a second payer's bracket contains the collection, inside one unlock
    function test_f10_secondPayerBracketContainsCollection() public {
        _start("f10 payer: sync(face); attacker inside: collect address(0) fees; payer: face transfer, settle, mint");
        uint256 P = _fu(1 ether);
        uint256 feeUnits = (F + w.unit - 1) / w.unit;
        // (a) the payer mints exactly what it paid: the unlock reverts, nothing is lost
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _call(w.att, _ops(_op(K.COLLECT, address(w.col), address(0), 0)));
        ops[2] = _op(K.PAY_TOKEN, w.face, address(0), P);
        ops[3] = _op(K.SETTLE, address(0), address(0), 0);
        ops[4] = _op(K.MINT, w.face, address(w.payer), P);
        (bool ok, bytes memory ret) = _run(w, w.payer, ops);
        assertFalse(ok, "the payer was credited in full");
        assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        assertEq(_bal(w, address(w.payer)).natTotal, FUND);
        // (b) the payer mints whatever it was credited: it is credited less by the fee
        ops[3] = _op(K.SETTLE_MINT, w.face, address(0), 0);
        ops[4] = _op(K.SYNC, address(0), address(0), 0);
        (ok,) = _run(w, w.payer, ops);
        assertTrue(ok);
        emit log_named_uint("payer paid, face units", P);
        emit log_named_uint("payer credited, face units", w.payer.lastPaid());
        assertEq(w.payer.lastPaid(), P - feeUnits, "credit lower by the collected amount");
        assertEq(_bal(w, address(w.att)).natTotal, FUND, "attacker unchanged");
        _end(0, 0);
    }

    /// f11: the same across top-level calls, which only holds in one shared transient storage
    function test_f11_secondPayerAcrossCalls() public {
        _start("f11 payer: sync(face) as a top-level call; anyone: collect address(0) fees; payer: unlock, face transfer, settle, mint");
        if (!_sharedNow()) {
            emit log_string("skipped under --isolate: the sync does not survive the top-level call");
            _end(0, 0);
            return;
        }
        uint256 P = _fu(1 ether);
        uint256 feeUnits = (F + w.unit - 1) / w.unit;
        w.payer.direct(_ops(_op(K.SYNC, w.face, address(0), 0)));
        vm.prank(address(w.att));
        w.col.collect(address(0), 0);
        Op[] memory ops = new Op[](2);
        ops[0] = _op(K.PAY_TOKEN, w.face, address(0), P);
        ops[1] = _op(K.SETTLE_MINT, w.face, address(0), 0);
        (bool ok,) = _run(w, w.payer, ops);
        assertTrue(ok);
        emit log_named_uint("payer paid, face units", P);
        emit log_named_uint("payer credited, face units", w.payer.lastPaid());
        assertEq(w.payer.lastPaid(), P - feeUnits);
        _end(0, 0);
    }

    /// f12: settleFor in both directions with the collection inside the bracket
    function test_f12_settleForWithCollection() public {
        _start("f12 attacker: sync(face), collect, forced send of fee plus 1 native, settleFor(payer); payer takes. Then the reverse");
        Op[] memory ops = new Op[](5);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.FORCE_NATIVE, address(0), address(0), F + 1 ether);
        ops[3] = _op(K.SETTLE_FOR, address(w.payer), address(0), 0);
        ops[4] = _call(w.payer, _ops(_op(K.TAKE_ALL, w.face, address(0), 0)));
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.lastPaid(), _fu(1 ether));
        assertEq(_bal(w, address(w.payer)).natTotal, FUND + 1 ether);
        assertEq(_bal(w, address(w.att)).natTotal, FUND - 1 ether - F);
        // reverse: the payer opens the bracket, the attacker acts inside, the payer settles for the attacker.
        // No fee is left to collect, so the collection moves nothing and the forced 1 native is credited in full.
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _call(w.att, _ops(_op(K.COLLECT, address(w.col), address(0), 0)));
        ops[2] = _call(w.att, _ops(_op(K.FORCE_NATIVE, address(0), address(0), 1 ether)));
        ops[3] = _op(K.SETTLE_FOR, address(w.att), address(0), 0);
        ops[4] = _call(w.att, _ops(_op(K.TAKE_ALL, w.face, address(0), 0)));
        (ok,) = _run(w, w.payer, ops);
        assertTrue(ok);
        assertEq(w.payer.lastPaid(), _fu(1 ether));
        assertEq(_bal(w, address(w.att)).natTotal, FUND - 1 ether - F);
        _end(0, 0);
    }

    /// f13: a forced send smaller than the collected fee
    function test_f13_forcedSendBelowFee() public {
        _start("f13 sync(face), collect address(0) fees, forced send of the fee less one face unit, settle");
        if (kind() == 0) {
            emit log_string("not run on the repository's face: the inner revert would leave vm.deal moves behind");
            _end(0, 0);
            return;
        }
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(0), 0);
        ops[2] = _op(K.FORCE_NATIVE, address(0), address(0), F - w.unit);
        ops[3] = _try(_ops(_op(K.SETTLE, address(0), address(0), 0)));
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertFalse(w.att.lastTryOk());
        assertTrue(_isPanic11(w.att.lastTryErr()), "expected Panic(0x11) from line 360");
        w.m.sync(Currency.wrap(address(0)));
        assertEq(_bal(w, address(w.att)).natTotal, FUND - (F - w.unit));
        _end(0, 0);
    }

    /// f14: collection of the plain ERC-20 fee inside a face bracket
    function test_f14_collectXInsideFaceBracket() public {
        _start("f14 sync(face), collect X fees, settle");
        Op[] memory ops = new Op[](3);
        ops[0] = _op(K.SYNC, w.face, address(0), 0);
        ops[1] = _op(K.COLLECT, address(w.col), address(w.x), 0);
        ops[2] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        (bool ok,) = _run(w, w.att, ops);
        assertTrue(ok);
        assertEq(w.att.lastPaid(), 0);
        _end(0, 0);
    }

    /// f15: on the truncating face a partial collection sets the residue below one face unit, then 1 wei is forced in.
    /// This is the rounding of cycle 42 reached through the collection in place of a native settle and take.
    function test_f15_collectionShapesTheResidue() public {
        _start("f15 collect a chosen part of the address(0) fee so the residue is one face unit less 1 wei, sync(face), forced 1 wei, settle, take 1 face unit");
        if (w.unit == 1) {
            emit log_string("same-unit face: there is no residue below one face unit");
            _end(0, 0);
            return;
        }
        uint256 r = address(w.m).balance % w.unit;
        uint256 c = (r + 1) % w.unit; // after collecting c the residue is unit - 1
        if (c == 0) c = w.unit;
        emit log_named_uint("residue below one face unit before, wei", r);
        emit log_named_uint("collected part of the fee, wei", c);
        Op[] memory ops = new Op[](4);
        ops[0] = _op(K.COLLECT, address(w.col), address(0), c);
        ops[1] = _op(K.SYNC, w.face, address(0), 0);
        ops[2] = _op(K.FORCE_NATIVE, address(0), address(0), 1);
        ops[3] = _op(K.SETTLE_TAKE, w.face, address(0), 0);
        uint256 g0 = gasleft();
        (bool ok,) = _run(w, w.att, ops);
        uint256 g1 = gasleft();
        assertTrue(ok);
        emit log_named_uint("gas of the round measured around the call", g0 - g1);
        assertEq(w.att.lastPaid(), 1, "one face unit credited for 1 wei");
        uint256 gain = _bal(w, address(w.att)).natTotal - FUND;
        emit log_named_uint("attacker gain in wei", gain);
        assertEq(gain, w.unit - 1);
        // the PoolManager now holds less than the control by the gain
        (bool e, bool f) = _finish(w);
        emit log_named_string("honest full withdrawal", e ? "went through" : "reverted");
        emit log_named_string("collection of the remaining fees", f ? "went through" : "reverted");
        emit log_named_uint("PoolManager native left, wei", address(w.m).balance);
        emit log_named_uint("PoolManager native left in the control, wei", ctl.pmNat);
        emit log_named_uint("address(0) fee still accrued and unpaid, wei", _feeNat(w));
        emit log_named_uint("sink native, wei", w.sink.balance);
        emit log_named_uint("sink native in the control, wei", ctl.sinkNat);
        if (e && f) {
            assertEq(address(w.m).balance, ctl.pmNat - gain, "the rounding surplus of the face pool paid for the gain");
            assertEq(_bal(w, address(w.honest)).natWallet, ctl.honest.natWallet);
        }
    }
}

contract A3FeeRepoFaceTest is A3FeeBase {
    function kind() internal pure override returns (uint256) {
        return 0;
    }
}

contract A3FeeSameUnitTest is A3FeeBase {
    function kind() internal pure override returns (uint256) {
        return 1;
    }
}

contract A3FeeUnit1e12Test is A3FeeBase {
    function kind() internal pure override returns (uint256) {
        return 2;
    }
}
