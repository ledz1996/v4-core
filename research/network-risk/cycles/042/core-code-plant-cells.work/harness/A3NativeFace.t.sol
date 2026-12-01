// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell settle-subtraction under A3. One native balance, two currencies: address(0) and an ERC-20 face.
// World A receives the attack, world B is the control. The attacker is one unlock-callback contract.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams, SwapParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {CustomRevert} from "../../src/libraries/CustomRevert.sol";
import {NativeERC20} from "../../src/test/NativeERC20.sol";
import {Actor, Op, K} from "./Actor.sol";
import {ScaledNativeFace, ValueNativeFace} from "./Faces.sol";
import {LegacyFaceCode} from "./LegacyFaceCode.sol";

struct FW {
    PoolManager m;
    MockERC20 x;
    address face;
    Actor honest;
    Actor att;
    PoolKey nkey; // native / X
    PoolKey fkey; // face / X
}

abstract contract A3Base is Test {
    using TransientStateLibrary for IPoolManager;

    uint160 constant SQRT_PRICE_1_1 = 79228162514264337593543950336;
    uint256 constant FUND = 1000 ether;
    uint256 constant V = 1 ether; // native amount used by the attacker

    FW A;
    FW B;
    bool shared;

    // per face kind
    function _deployFace() internal virtual returns (address);
    function _scale() internal pure virtual returns (uint256);
    function _faceTakesDeposits() internal pure virtual returns (bool); // can an account move funds to the manager through the face
    function _faceTakeWorks() internal pure virtual returns (bool); // can the manager pay out through the face

    function _fu() internal pure returns (uint256) {
        return V / _scale();
    }

    function _liqN() internal pure returns (int256) {
        return 100 ether;
    }

    function _liqF() internal pure returns (int256) {
        return int256(100 ether / _scale());
    }

    function _claimN() internal pure returns (uint256) {
        return 3 ether + 999_999_999_999; // leaves a residue below 1e12 in the manager's native balance
    }

    function _claimF() internal pure returns (uint256) {
        return 2 ether / _scale();
    }

    function _o(K k, address a, address b, uint256 x) internal pure returns (Op memory) {
        return Op(k, a, b, x, "");
    }

    function _od(K k, address a, bytes memory data) internal pure returns (Op memory) {
        return Op(k, a, address(0), 0, data);
    }

    function _mk() internal returns (FW memory w) {
        w.m = new PoolManager(address(this));
        w.x = new MockERC20("X", "X", 18);
        w.face = _deployFace();
        IPoolManager im = IPoolManager(address(w.m));
        w.honest = new Actor(im);
        w.att = new Actor(im);
        w.x.mint(address(w.honest), FUND);
        w.x.mint(address(w.att), FUND);
        vm.deal(address(w.honest), FUND);
        vm.deal(address(w.att), FUND);
        w.nkey = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(w.x)), 3000, 60, IHooks(address(0)));
        (address c0, address c1) = w.face < address(w.x) ? (w.face, address(w.x)) : (address(w.x), w.face);
        w.fkey = PoolKey(Currency.wrap(c0), Currency.wrap(c1), 3000, 60, IHooks(address(0)));
        w.m.initialize(w.nkey, SQRT_PRICE_1_1);
        w.m.initialize(w.fkey, SQRT_PRICE_1_1);
        w.honest.runStrict(_depositOps(w));
    }

    function _depositOps(FW memory w) internal pure returns (Op[] memory ops) {
        bool f = _faceTakesDeposits();
        ops = new Op[](f ? 12 : 5);
        ops[0] = _od(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, _liqN(), 0)));
        ops[1] = _o(K.CLOSE, address(0), address(0), 0);
        ops[2] = _o(K.CLOSE, address(w.x), address(0), 0);
        ops[3] = _o(K.SETTLE, address(0), address(0), _claimN());
        ops[4] = _o(K.MINT, address(0), address(w.honest), _claimN());
        if (f) {
            ops[5] = _od(K.MODIFY, address(0), abi.encode(w.fkey, ModifyLiquidityParams(-120, 120, _liqF(), 0)));
            ops[6] = _o(K.CLOSE, w.face, address(0), 0);
            ops[7] = _o(K.CLOSE, address(w.x), address(0), 0);
            ops[8] = _o(K.SYNC, w.face, address(0), 0);
            ops[9] = _o(K.PAY_TOKEN, w.face, address(0), _claimF());
            ops[10] = _o(K.SETTLE, address(0), address(0), 0);
            ops[11] = _o(K.MINT, w.face, address(w.honest), _claimF());
        }
    }

    /// the honest user takes everything it is owed: native through address(0), face deposits through the face
    function _withdrawOps(FW memory w, uint256 nativeClaimShort) internal pure returns (Op[] memory ops) {
        bool f = _faceTakesDeposits();
        ops = new Op[](f ? 10 : 5);
        ops[0] = _od(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, -_liqN(), 0)));
        ops[1] = _o(K.CLOSE, address(0), address(0), 0);
        ops[2] = _o(K.CLOSE, address(w.x), address(0), 0);
        ops[3] = _o(K.BURN, address(0), address(w.honest), _claimN() - nativeClaimShort);
        ops[4] = _o(K.TAKE, address(0), address(w.honest), _claimN() - nativeClaimShort);
        if (f) {
            ops[5] = _od(K.MODIFY, address(0), abi.encode(w.fkey, ModifyLiquidityParams(-120, 120, -_liqF(), 0)));
            ops[6] = _o(K.CLOSE, w.face, address(0), 0);
            ops[7] = _o(K.CLOSE, address(w.x), address(0), 0);
            ops[8] = _o(K.BURN, w.face, address(w.honest), _claimF());
            ops[9] = _o(K.TAKE, w.face, address(w.honest), _claimF());
        }
    }

    function setUp() public virtual {
        FW memory a = _mk();
        FW memory b = _mk();
        A = a;
        B = b;
    }

    function _detect() internal {
        IPoolManager im = IPoolManager(address(A.m));
        A.m.sync(Currency.wrap(address(A.x)));
        shared = Currency.unwrap(im.getSyncedCurrency()) == address(A.x);
        A.m.sync(Currency.wrap(address(0)));
        emit log_named_string("mode", shared ? "shared transient storage (no --isolate)" : "isolated calls (--isolate)");
        emit log_named_uint("face scale", _scale());
        _logAll("start");
    }

    /// native held in the wallet plus claims of id 0 plus claims of the face id, all in native units
    function _nativeEq(FW memory w, address who) internal view returns (uint256) {
        return who.balance + w.m.balanceOf(who, 0) + w.m.balanceOf(who, uint256(uint160(w.face))) * _scale();
    }

    function _xEq(FW memory w, address who) internal view returns (uint256) {
        return w.x.balanceOf(who) + w.m.balanceOf(who, uint256(uint160(address(w.x))));
    }

    function _logAll(string memory tag) internal {
        FW memory a = A;
        emit log_named_uint(string.concat(tag, ": attacker native wallet (wei)"), address(a.att).balance);
        emit log_named_uint(string.concat(tag, ": attacker claims id 0 (wei)"), a.m.balanceOf(address(a.att), 0));
        emit log_named_uint(
            string.concat(tag, ": attacker claims face id (face units)"), a.m.balanceOf(address(a.att), uint256(uint160(a.face)))
        );
        emit log_named_uint(string.concat(tag, ": attacker X"), _xEq(a, address(a.att)));
        emit log_named_uint(string.concat(tag, ": honest native wallet (wei)"), address(a.honest).balance);
        emit log_named_uint(string.concat(tag, ": honest claims id 0 (wei)"), a.m.balanceOf(address(a.honest), 0));
        emit log_named_uint(
            string.concat(tag, ": honest claims face id (face units)"), a.m.balanceOf(address(a.honest), uint256(uint160(a.face)))
        );
        emit log_named_uint(string.concat(tag, ": manager native (wei)"), address(a.m).balance);
        emit log_named_uint(string.concat(tag, ": manager X"), a.x.balanceOf(address(a.m)));
    }

    function _clean(FW memory w) internal view {
        IPoolManager im = IPoolManager(address(w.m));
        assertFalse(im.isUnlocked(), "lock left open");
        assertEq(im.getNonzeroDeltaCount(), 0, "nonzero delta count left");
    }

    /// returns the attacker's gain in native units (0 when it lost)
    function _attackerGain() internal view returns (uint256 gain, uint256 loss) {
        FW memory a = A;
        uint256 n = _nativeEq(a, address(a.att));
        if (n > FUND) gain = n - FUND;
        else loss = FUND - n;
    }

    function _finish() internal {
        _finishTol(0);
    }

    /// tol: native units the attacker is allowed to have gained (used only by the rounding scenario, which reports it)
    function _finishTol(uint256 tol) internal {
        FW memory a = A;
        FW memory b = B;
        _clean(a);
        _logAll("after attack");
        (uint256 gain, uint256 loss) = _attackerGain();
        emit log_named_uint("attacker gain (wei, native units)", gain);
        emit log_named_uint("attacker loss (wei, native units)", loss);
        assertLe(gain, tol, "attacker holds more native than it started with");
        assertLe(_xEq(a, address(a.att)), FUND, "attacker gained X");

        (bool ok,) = _runAs(a.honest, _withdrawOps(a, 0));
        if (!ok) {
            // the manager is short: find out by how much, in face units of the native claim
            emit log_string("honest full withdrawal reverted; retrying with the native claim reduced by the attacker's gain");
            assertGt(tol, 0, "FREEZE: honest user cannot take what it is owed");
            (ok,) = _runAs(a.honest, _withdrawOps(a, gain));
            assertTrue(ok, "FREEZE: honest user cannot take even the reduced amount");
        }
        b.honest.runStrict(_withdrawOps(b, 0));
        _logAll("after honest withdrew");
        uint256 ha = _nativeEq(a, address(a.honest));
        uint256 hb = _nativeEq(b, address(b.honest));
        emit log_named_uint("honest native wallet plus claims, attacked world", ha);
        emit log_named_uint("honest native wallet plus claims, control world", hb);
        assertEq(ha, hb, "honest native differs from control");
        assertEq(_xEq(a, address(a.honest)), _xEq(b, address(b.honest)), "honest X differs from control");
        if (tol == 0) {
            assertEq(address(a.honest).balance, address(b.honest).balance, "honest native wallet differs from control");
            // what backs other users: the manager's native minus the attacker's own claims
            uint256 attClaims = _nativeEq(a, address(a.att)) - address(a.att).balance;
            assertGe(address(a.m).balance - attClaims, address(b.m).balance, "manager native below control");
            assertEq(address(a.m).balance - address(b.m).balance, FUND - address(a.att).balance, "native not conserved");
        }
        assertGe(a.x.balanceOf(address(a.m)), b.x.balanceOf(address(b.m)), "manager X below control");
    }

    /// The faces move native balances with vm.deal, and forge 1.5.1 does not roll a vm.deal back when the frame
    /// reverts (test/cycle042/DealProbe.t.sol). A reverted unlock is therefore undone here with a state snapshot,
    /// which is what a revert does on a real chain.
    function _runAs(Actor who, Op[] memory ops) internal returns (bool ok, bytes memory ret) {
        uint256 snap = vm.snapshotState();
        (ok, ret) = who.run(ops);
        if (!ok) vm.revertToState(snap);
    }

    function _run(Op[] memory ops) internal returns (bool ok, bytes memory ret) {
        (ok, ret) = _runAs(A.att, ops);
        emit log_named_string("attacker unlock", ok ? "completed" : "reverted");
        if (!ok) emit log_named_bytes("revert data", ret.length > 68 ? _head(ret) : ret);
    }

    function _head(bytes memory b) internal pure returns (bytes memory h) {
        h = new bytes(4);
        for (uint256 i = 0; i < 4; i++) {
            h[i] = b[i];
        }
    }

    function _sel(bytes memory ret) internal pure returns (bytes4 s) {
        if (ret.length >= 4) {
            assembly {
                s := mload(add(ret, 32))
            }
        }
    }

    function _ops(uint256 n) internal pure returns (Op[] memory) {
        return new Op[](n);
    }

    /// pay `units` face units into the manager, whichever way the face allows
    function _payFace(FW memory w, uint256 units) internal pure returns (Op memory) {
        return _faceTakesDeposits() ? _o(K.PAY_TOKEN, w.face, address(0), units) : _o(K.PAY_FACE_VALUE, w.face, address(0), units);
    }

    // S01. the face is synced, then native value is sent with settle and with settleFor
    function test_A3_S01_syncFace_thenNativeSettle() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(2);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.SETTLE, address(0), address(0), V);
        (bool ok, bytes memory ret) = _run(ops);
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
        ops[1] = _o(K.SETTLE_FOR, address(a.att), address(0), V);
        (ok, ret) = _run(ops);
        assertFalse(ok);
        assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
        _finish();
    }

    // S02. pay through the face, take through address(0)
    function test_A3_S02_payFace_takeNative() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(4);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _payFace(a, _fu());
        ops[2] = _o(K.SETTLE, address(0), address(0), 0);
        ops[3] = _o(K.TAKE, address(0), address(a.att), V);
        (bool ok, bytes memory ret) = _run(ops);
        assertFalse(ok, "a face credit paid for a native take");
        if (_faceTakesDeposits()) assertEq(_sel(ret), IPoolManager.CurrencyNotSettled.selector);
        // completed honestly: pay the native debt, take the face credit back
        Op[] memory full = _ops(6);
        for (uint256 i = 0; i < 4; i++) {
            full[i] = ops[i];
        }
        full[4] = _o(K.CLOSE, address(0), address(0), 0);
        full[5] = _o(K.CLOSE, a.face, address(0), 0);
        (ok,) = _run(full);
        assertEq(ok, _faceTakesDeposits());
        _finish();
    }

    // S03. pay native value first, then sync the face and settle again
    function test_A3_S03_nativeSettle_thenFaceSettle() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(5);
        ops[0] = _o(K.SETTLE, address(0), address(0), V);
        ops[1] = _o(K.SYNC, a.face, address(0), 0);
        ops[2] = _o(K.SETTLE, address(0), address(0), 0);
        ops[3] = _o(K.TAKE, address(0), address(a.att), V);
        ops[4] = _o(K.TAKE, a.face, address(a.att), _fu());
        (bool ok,) = _run(ops);
        assertFalse(ok, "one inflow credited on both faces");
        Op[] memory single = _ops(4);
        single[0] = ops[0];
        single[1] = ops[1];
        single[2] = _o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0);
        single[3] = ops[3];
        (ok,) = _run(single);
        assertTrue(ok);
        assertEq(a.att.lastPaid(), 0, "second settle credited the native inflow again");
        _finish();
    }

    // S04. the native balance falls between sync of the face and settle: a native take
    function test_A3_S04_syncFace_nativeTake_settle() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(3);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.TAKE, address(0), address(a.att), V);
        ops[2] = _o(K.SETTLE, address(0), address(0), 0);
        (bool ok, bytes memory ret) = _run(ops);
        assertFalse(ok);
        assertEq(ret, abi.encodeWithSignature("Panic(uint256)", 0x11), "line 360 did not revert on a fallen balance");
        // the same with the take sent to a third address
        ops[1] = _o(K.TAKE, address(0), address(0xBEEF), V);
        (ok, ret) = _run(ops);
        assertFalse(ok);
        assertEq(ret, abi.encodeWithSignature("Panic(uint256)", 0x11));
        assertEq(address(0xBEEF).balance, 0);
        _finish();
    }

    // S05. the balance falls through the face itself
    function test_A3_S05_syncFace_faceTake_settle() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(3);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.TAKE, a.face, address(a.att), _fu());
        ops[2] = _o(K.SETTLE, address(0), address(0), 0);
        (bool ok, bytes memory ret) = _run(ops);
        assertFalse(ok);
        if (_faceTakeWorks()) assertEq(ret, abi.encodeWithSignature("Panic(uint256)", 0x11));
        else assertEq(_sel(ret), CustomRevert.WrappedError.selector, "take through the face should fail in the face");
        _finish();
    }

    // S06. fall and refill: native take, then the same amount back through the face, then settle
    function test_A3_S06_nativeTake_refillThroughFace() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(5);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.TAKE, address(0), address(a.att), V);
        ops[2] = _payFace(a, _fu());
        ops[3] = _o(K.SETTLE, address(0), address(0), 0);
        ops[4] = _o(K.CLOSE, address(0), address(0), 0);
        (bool ok,) = _run(ops);
        if (_faceTakesDeposits()) {
            assertTrue(ok);
            assertEq(a.att.lastPaid(), 0, "refill through the face was credited although the balance only returned to the synced level");
        } else {
            assertFalse(ok);
        }
        _finish();
    }

    // S07. the native balance rises between sync of the face and settle without a settle: a forced send
    function test_A3_S07_syncFace_forcedNative_settle() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(3);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.FORCE_NATIVE, address(0), address(0), V);
        ops[2] = _o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0);
        (bool ok,) = _run(ops);
        if (_faceTakeWorks()) {
            assertTrue(ok);
            emit log_named_uint("face units credited for 1 ether forced in", a.att.lastPaid());
        } else {
            assertFalse(ok, "take through the face should fail");
            // keep the credit as claims instead
            ops[2] = _o(K.SETTLE, address(0), address(0), 0);
            Op[] memory m = _ops(4);
            m[0] = ops[0];
            m[1] = ops[1];
            m[2] = ops[2];
            m[3] = _o(K.CLOSE_MINT, a.face, address(0), 0);
            (ok,) = _run(m);
            assertTrue(ok);
            assertEq(a.m.balanceOf(address(a.att), uint256(uint160(a.face))), V, "face claims for the forced amount");
            // the claims cannot be paid out through the face, and not through address(0)
            Op[] memory out = _ops(2);
            out[0] = _o(K.BURN, a.face, address(a.att), V);
            out[1] = _o(K.TAKE, a.face, address(a.att), V);
            (ok,) = _run(out);
            assertFalse(ok);
            out[1] = _o(K.TAKE, address(0), address(a.att), V);
            (ok,) = _run(out);
            assertFalse(ok, "face claims were paid out as native");
        }
        _finish();
    }

    // S08. stale reserves: sync face, sync native, native settle, sync face again, settle
    function test_A3_S08_staleReserves() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(7);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.SYNC, address(0), address(0), 0);
        ops[2] = _o(K.SETTLE, address(0), address(0), V);
        ops[3] = _o(K.SETTLE, address(0), address(0), 0); // currency slot is address(0): credits msg.value = 0
        ops[4] = _o(K.SYNC, a.face, address(0), 0);
        ops[5] = _o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0);
        ops[6] = _o(K.TAKE, address(0), address(a.att), V);
        (bool ok,) = _run(ops);
        assertTrue(ok);
        assertEq(a.att.lastPaid(), 0);
        _finish();
    }

    // S09. mint claims of one face against a payment through the other
    function test_A3_S09_crossMint() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(2);
        ops[0] = _o(K.SETTLE, address(0), address(0), V);
        ops[1] = _o(K.MINT, a.face, address(a.att), _fu());
        (bool ok,) = _run(ops);
        assertFalse(ok);
        Op[] memory o2 = _ops(4);
        o2[0] = _o(K.SYNC, a.face, address(0), 0);
        o2[1] = _payFace(a, _fu());
        o2[2] = _o(K.SETTLE, address(0), address(0), 0);
        o2[3] = _o(K.MINT, address(0), address(a.att), V);
        (ok,) = _run(o2);
        assertFalse(ok);
        _finish();
    }

    // S10. burn the honest user's claims of either face and take through the other
    function test_A3_S10_burnHonestClaims() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(2);
        ops[0] = _o(K.BURN, address(0), address(a.honest), V);
        ops[1] = _o(K.TAKE, a.face, address(a.att), _fu());
        (bool ok,) = _run(ops);
        assertFalse(ok);
        ops[1] = _o(K.TAKE, address(0), address(a.att), V);
        (ok,) = _run(ops);
        assertFalse(ok);
        ops[0] = _o(K.BURN, a.face, address(a.honest), 1);
        ops[1] = _o(K.TAKE, address(0), address(a.att), 1);
        (ok,) = _run(ops);
        assertFalse(ok);
        _finish();
    }

    // S11. a stale sync of the face meets the honest user's native deposit
    function test_A3_S11_staleFaceSync_honestNativeDeposit() public {
        _detect();
        FW memory a = A;
        FW memory b = B;
        a.att.direct(_one(_o(K.SYNC, a.face, address(0), 0)));
        SwapParams memory sp = SwapParams(true, -1 ether, 4295128740);
        Op[] memory sw = _ops(3);
        sw[0] = _od(K.SWAP, address(0), abi.encode(a.nkey, sp));
        sw[1] = _o(K.CLOSE, address(0), address(0), 0);
        sw[2] = _o(K.CLOSE, address(a.x), address(0), 0);
        (bool ok, bytes memory ret) = a.honest.run(sw);
        if (shared) {
            assertFalse(ok);
            assertEq(_sel(ret), IPoolManager.NonzeroNativeValue.selector);
            emit log_string("blocked deposit: honest native settle reverted while the face was synced");
            // the attacker now tries to collect what the honest user would have paid: nothing arrived
            Op[] memory grab = _one(_o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0));
            (ok,) = _faceTakeWorks() ? a.att.run(grab) : a.att.run(_one(_o(K.SETTLE, address(0), address(0), 0)));
            assertTrue(ok);
            assertEq(a.att.lastPaid(), 0);
            a.m.sync(Currency.wrap(address(0))); // any account lifts the block
            (ok,) = a.honest.run(sw);
        }
        assertTrue(ok);
        sw[0] = _od(K.SWAP, address(0), abi.encode(b.nkey, sp));
        sw[2] = _o(K.CLOSE, address(b.x), address(0), 0);
        b.honest.runStrict(sw);
        _finish();
    }

    // S12. residue: the manager's native balance is not a multiple of the face unit. The attacker syncs the face,
    //      forces in just enough native to cross a unit boundary and settles. Then it repeats with its own residue.
    function test_A3_S12_residueCrossing() public {
        _detect();
        FW memory a = A;
        uint256 s = _scale();
        uint256 r = address(a.m).balance % s;
        emit log_named_uint("manager native residue below one face unit (wei)", r);
        if (s == 1 || !_faceTakeWorks()) {
            // no residue with equal units; with a face that cannot pay out the credit stays as claims
            Op[] memory o = _ops(3);
            o[0] = _o(K.SYNC, a.face, address(0), 0);
            o[1] = _o(K.FORCE_NATIVE, address(0), address(0), 1);
            o[2] = _faceTakeWorks() ? _o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0) : _o(K.SETTLE, address(0), address(0), 0);
            Op[] memory o4 = _ops(4);
            o4[0] = o[0];
            o4[1] = o[1];
            o4[2] = o[2];
            o4[3] = _o(K.CLOSE_MINT, a.face, address(0), 0);
            (bool ok0,) = _run(o4);
            assertTrue(ok0);
            _finish();
            return;
        }
        Op[] memory ops = _ops(3);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.FORCE_NATIVE, address(0), address(0), s - r);
        ops[2] = _o(K.SETTLE_ALL_CREDIT, a.face, address(0), 0);
        (bool ok,) = _run(ops);
        assertTrue(ok);
        emit log_named_uint("round 0: face units credited", a.att.lastPaid());
        (uint256 g0,) = _attackerGain();
        emit log_named_uint("round 0: attacker gain (wei)", g0);
        // repeatable round: an own native settle brings the residue to s-1 (credited to the attacker and taken back
        // at the end of the round), then 1 wei forced in crosses the unit boundary while the face is synced
        uint256 rounds = 5;
        uint256 gasUsed;
        for (uint256 i = 0; i < rounds; i++) {
            uint256 v = (s - 1 + s - (address(a.m).balance % s)) % s;
            Op[] memory round = _ops(6);
            round[0] = _o(K.SETTLE, address(0), address(0), v);
            round[1] = _o(K.SYNC, a.face, address(0), 0);
            round[2] = _o(K.FORCE_NATIVE, address(0), address(0), 1);
            round[3] = _o(K.SETTLE, address(0), address(0), 0);
            round[4] = _o(K.TAKE, address(0), address(a.att), v);
            round[5] = _o(K.TAKE, a.face, address(a.att), 1);
            uint256 g = gasleft();
            (ok,) = _runAs(a.att, round);
            gasUsed += g - gasleft();
            assertTrue(ok, "round failed");
        }
        (uint256 g1,) = _attackerGain();
        emit log_named_uint("after 5 more rounds: attacker gain (wei)", g1);
        emit log_named_uint("gain per repeat round (wei)", (g1 - g0) / rounds);
        emit log_named_uint("gas per repeat round, measured around the call", gasUsed / rounds);
        assertLe(g1 - g0, rounds * (s - 1), "gain above one face unit per round");
        _finishTol(g1);
    }

    // S13. the attacker makes a pool of the two faces, provides both sides, swaps and leaves
    function test_A3_S13_poolOfTheTwoFaces() public {
        _detect();
        FW memory a = A;
        if (!_faceTakesDeposits()) {
            _finish();
            return;
        }
        PoolKey memory zk = PoolKey(Currency.wrap(address(0)), Currency.wrap(a.face), 500, 10, IHooks(address(0)));
        // price: 1 face unit = scale native units
        uint160 sqrtP = _sqrtPriceForScale();
        a.m.initialize(zk, sqrtP);
        int256 liq = _scale() == 1 ? int256(1e18) : int256(1e12);
        Op[] memory ops = _ops(9);
        ops[0] = _od(K.MODIFY, address(0), abi.encode(zk, ModifyLiquidityParams(-887270, 887270, liq, 0)));
        ops[1] = _o(K.CLOSE, address(0), address(0), 0);
        ops[2] = _o(K.CLOSE, a.face, address(0), 0);
        ops[3] = _od(K.SWAP, address(0), abi.encode(zk, SwapParams(true, -int256(V / 1000), 4295128740)));
        ops[4] = _o(K.CLOSE, address(0), address(0), 0);
        ops[5] = _o(K.CLOSE, a.face, address(0), 0);
        ops[6] = _od(K.MODIFY, address(0), abi.encode(zk, ModifyLiquidityParams(-887270, 887270, -liq, 0)));
        ops[7] = _o(K.CLOSE, address(0), address(0), 0);
        ops[8] = _o(K.CLOSE, a.face, address(0), 0);
        (bool ok,) = _run(ops);
        assertTrue(ok);
        _finish();
    }

    function _sqrtPriceForScale() internal pure returns (uint160) {
        // price = face per native = 1 / scale. sqrt(1/scale) * 2^96. scale is 1 or 1e12 here.
        return _scale() == 1 ? SQRT_PRICE_1_1 : uint160(uint256(SQRT_PRICE_1_1) / 1e6);
    }

    // S14. the honest user cannot take a native claim through the face or the reverse; each face pays its own claims
    function test_A3_S14_honestCrossFaceWithdrawal() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(2);
        ops[0] = _o(K.BURN, address(0), address(a.honest), V);
        ops[1] = _o(K.TAKE, a.face, address(a.honest), _fu());
        (bool ok,) = _runAs(a.honest, ops);
        assertFalse(ok);
        emit log_string("a native claim is not payable through the face: the unlock reverts and the claim stays");
        _finish();
    }

    // S15. two ERC-20 faces of the same native balance (on Arc the proxy and a second address were named as ids
    //      over one balance in earlier cycles). One inflow, two faces synced one after the other.
    function test_A3_S15_twoTokenFaces() public {
        _detect();
        FW memory a = A;
        if (!_faceTakesDeposits()) {
            _finish();
            return;
        }
        address f2 = _deployFace();
        // sync face 1, pay through face 1, sync face 2, settle: the credit goes to nobody (face 2 saw no rise)
        Op[] memory ops = _ops(6);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.PAY_TOKEN, a.face, address(0), _fu());
        ops[2] = _o(K.SYNC, f2, address(0), 0);
        ops[3] = _o(K.SETTLE, address(0), address(0), 0);
        ops[4] = _o(K.TAKE, a.face, address(a.att), _fu());
        ops[5] = _o(K.TAKE, f2, address(a.att), _fu());
        (bool ok,) = _run(ops);
        assertFalse(ok, "one inflow paid for takes through two faces");
        // sync face 2 first, pay through face 1, settle face 2, then sync face 1 and settle again
        Op[] memory o2 = _ops(7);
        o2[0] = _o(K.SYNC, f2, address(0), 0);
        o2[1] = _o(K.PAY_TOKEN, a.face, address(0), _fu());
        o2[2] = _o(K.SETTLE, address(0), address(0), 0);
        o2[3] = _o(K.SYNC, a.face, address(0), 0);
        o2[4] = _o(K.SETTLE, address(0), address(0), 0);
        o2[5] = _o(K.TAKE, f2, address(a.att), _fu());
        o2[6] = _o(K.TAKE, a.face, address(a.att), _fu());
        (ok,) = _run(o2);
        assertFalse(ok, "one inflow credited on two faces");
        // the honest reading: paid through face 1 while face 2 was synced, credited once on face 2, taken once
        Op[] memory o3 = _ops(4);
        o3[0] = o2[0];
        o3[1] = o2[1];
        o3[2] = o2[2];
        o3[3] = o2[5];
        (ok,) = _run(o3);
        assertTrue(ok);
        _finish();
    }

    function _one(Op memory o) internal pure returns (Op[] memory ops) {
        ops = new Op[](1);
        ops[0] = o;
    }
}

contract A3SameUnitFaceTest is A3Base {
    function _deployFace() internal override returns (address) {
        return address(new NativeERC20());
    }

    function _scale() internal pure override returns (uint256) {
        return 1;
    }

    function _faceTakesDeposits() internal pure override returns (bool) {
        return true;
    }

    function _faceTakeWorks() internal pure override returns (bool) {
        return true;
    }
}

contract A3ScaledFaceTest is A3Base {
    function _deployFace() internal override returns (address) {
        return address(new ScaledNativeFace(1e12));
    }

    function _scale() internal pure override returns (uint256) {
        return 1e12;
    }

    function _faceTakesDeposits() internal pure override returns (bool) {
        return true;
    }

    function _faceTakeWorks() internal pure override returns (bool) {
        return true;
    }
}

contract A3ValueFaceTest is A3Base {
    function _deployFace() internal override returns (address) {
        return address(new ValueNativeFace());
    }

    function _scale() internal pure override returns (uint256) {
        return 1;
    }

    function _faceTakesDeposits() internal pure override returns (bool) {
        return false;
    }

    function _faceTakeWorks() internal pure override returns (bool) {
        return false;
    }

    // the face cannot move funds into the manager: its value transfer runs the manager's code, which has no receive
    function test_A3_V01_depositThroughValueFaceReverts() public {
        _detect();
        FW memory a = A;
        Op[] memory ops = _ops(3);
        ops[0] = _o(K.SYNC, a.face, address(0), 0);
        ops[1] = _o(K.PAY_FACE_VALUE, a.face, address(0), V);
        ops[2] = _o(K.SETTLE, address(0), address(0), 0);
        (bool ok,) = _run(ops);
        assertFalse(ok);
        // and it cannot pay out: the manager attaches no value, the face answers false
        Op[] memory t = _ops(1);
        t[0] = _o(K.TAKE, a.face, address(a.att), 0);
        (ok,) = _run(t);
        assertTrue(ok, "a zero take through the face");
        t[0] = _o(K.TAKE, a.face, address(a.att), 1);
        bytes memory ret;
        (ok, ret) = _run(t);
        assertFalse(ok);
        assertEq(_sel(ret), CustomRevert.WrappedError.selector);
        _finish();
    }
}

/// The deployed LegacyERC20ETH bytecode of OP Mainnet and Zora, run unchanged: balanceOf is the native balance,
/// every transfer reverts, value is refused.
contract A3LegacyFaceTest is A3Base {
    uint256 nonce;

    function _deployFace() internal override returns (address f) {
        f = address(uint160(uint256(keccak256(abi.encode("legacy face", nonce++)))));
        vm.etch(f, LegacyFaceCode.CODE);
    }

    function _scale() internal pure override returns (uint256) {
        return 1;
    }

    function _faceTakesDeposits() internal pure override returns (bool) {
        return false;
    }

    function _faceTakeWorks() internal pure override returns (bool) {
        return false;
    }

    // the bytecode itself: balanceOf mirrors the native balance, transfer of 0 and of 1 revert, with and without value
    function test_A3_L01_legacyBytecodeBehaviour() public {
        _detect();
        FW memory a = A;
        assertEq(keccak256(a.face.code), 0x0947f7bbeb5659a3b6e9a2045605fee6c606c66cb27eacfcf9ec3c2a4d426c51);
        (bool s, bytes memory r) = a.face.staticcall(abi.encodeWithSignature("balanceOf(address)", address(a.m)));
        assertTrue(s);
        assertEq(abi.decode(r, (uint256)), address(a.m).balance, "face balance is the native balance");
        vm.deal(address(this), 10 ether);
        (s,) = a.face.call(abi.encodeWithSignature("transfer(address,uint256)", address(a.m), 0));
        assertFalse(s, "transfer of 0");
        (s,) = a.face.call(abi.encodeWithSignature("transfer(address,uint256)", address(a.m), 1));
        assertFalse(s, "transfer of 1");
        (s,) = a.face.call{value: 1}(abi.encodeWithSignature("transfer(address,uint256)", address(a.m), 1));
        assertFalse(s, "transfer of 1 with value 1");
        // the manager cannot pay out through it, not even an amount of zero
        Op[] memory t = _ops(1);
        t[0] = _o(K.TAKE, a.face, address(a.att), 0);
        (bool ok, bytes memory ret) = _run(t);
        assertFalse(ok, "zero take through the legacy face");
        assertEq(_sel(ret), CustomRevert.WrappedError.selector);
        _finish();
    }
}

/// A chain with no native asset (what the stablecoin-l1 unit reports for Tempo): every account's native balance is 0,
/// no call can carry value. The honest user holds a position and claims in a token/token pool only.
contract A3NoNativeAssetTest is Test {
    using TransientStateLibrary for IPoolManager;

    PoolManager m;
    MockERC20 t0;
    MockERC20 t1;
    Actor honest;
    Actor att;
    PoolKey key;

    function _o(K k, address a, address b, uint256 x) internal pure returns (Op memory) {
        return Op(k, a, b, x, "");
    }

    function setUp() public {
        m = new PoolManager(address(this));
        MockERC20 a = new MockERC20("A", "A", 6);
        MockERC20 b = new MockERC20("B", "B", 6);
        (t0, t1) = address(a) < address(b) ? (a, b) : (b, a);
        honest = new Actor(IPoolManager(address(m)));
        att = new Actor(IPoolManager(address(m)));
        t0.mint(address(honest), 1e12);
        t1.mint(address(honest), 1e12);
        t0.mint(address(att), 1e12);
        t1.mint(address(att), 1e12);
        key = PoolKey(Currency.wrap(address(t0)), Currency.wrap(address(t1)), 3000, 60, IHooks(address(0)));
        m.initialize(key, 79228162514264337593543950336);
        Op[] memory ops = new Op[](7);
        ops[0] = Op(K.MODIFY, address(0), address(0), 0, abi.encode(key, ModifyLiquidityParams(-120, 120, 1e12, 0)));
        ops[1] = _o(K.CLOSE, address(t0), address(0), 0);
        ops[2] = _o(K.CLOSE, address(t1), address(0), 0);
        ops[3] = _o(K.SYNC, address(t0), address(0), 0);
        ops[4] = _o(K.PAY_TOKEN, address(t0), address(0), 5e9);
        ops[5] = _o(K.SETTLE, address(0), address(0), 0);
        ops[6] = _o(K.MINT, address(t0), address(honest), 5e9);
        honest.runStrict(ops);
        assertEq(address(m).balance, 0);
        assertEq(address(att).balance, 0);
    }

    function test_A3_T01_noNativeAsset() public {
        uint256 mt0 = t0.balanceOf(address(m));
        uint256 mt1 = t1.balanceOf(address(m));
        Op[] memory one = new Op[](1);
        // a native take: the manager has no native balance to pay with
        one[0] = _o(K.TAKE, address(0), address(att), 1);
        (bool ok, bytes memory ret) = att.run(one);
        assertFalse(ok);
        emit log_named_bytes("native take of 1 wei", ret);
        // a zero native take, then nothing owed
        one[0] = _o(K.TAKE, address(0), address(att), 0);
        (ok,) = att.run(one);
        assertTrue(ok);
        // native claims without payment
        one[0] = _o(K.MINT, address(0), address(att), 1e18);
        (ok, ret) = att.run(one);
        assertFalse(ok);
        assertEq(bytes4(ret), IPoolManager.CurrencyNotSettled.selector);
        // settle with no value credits nothing; sync(address(0)) changes nothing
        Op[] memory two = new Op[](3);
        two[0] = _o(K.SYNC, address(0), address(0), 0);
        two[1] = _o(K.SETTLE, address(0), address(0), 0);
        two[2] = _o(K.TAKE, address(t0), address(att), 1);
        (ok,) = att.run(two);
        assertFalse(ok);
        // a native/token pool can be initialised, and nobody can fund its native side
        PoolKey memory nk = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(t0)), 3000, 60, IHooks(address(0)));
        m.initialize(nk, 79228162514264337593543950336);
        Op[] memory lp = new Op[](3);
        lp[0] = Op(K.MODIFY, address(0), address(0), 0, abi.encode(nk, ModifyLiquidityParams(-120, 120, 1e9, 0)));
        lp[1] = _o(K.CLOSE, address(t0), address(0), 0);
        lp[2] = _o(K.CLOSE, address(0), address(0), 0);
        (ok,) = att.run(lp);
        assertFalse(ok, "native side of a pool funded with no native asset");
        assertEq(t0.balanceOf(address(m)), mt0);
        assertEq(t1.balanceOf(address(m)), mt1);
        assertEq(t0.balanceOf(address(att)), 1e12);
        assertEq(t1.balanceOf(address(att)), 1e12);
        // the honest user takes everything
        Op[] memory w = new Op[](5);
        w[0] = Op(K.MODIFY, address(0), address(0), 0, abi.encode(key, ModifyLiquidityParams(-120, 120, -1e12, 0)));
        w[1] = _o(K.CLOSE, address(t0), address(0), 0);
        w[2] = _o(K.CLOSE, address(t1), address(0), 0);
        w[3] = _o(K.BURN, address(t0), address(honest), 5e9);
        w[4] = _o(K.TAKE, address(t0), address(honest), 5e9);
        honest.runStrict(w);
        emit log_named_uint("honest t0 after withdrawing (started with 1e12)", t0.balanceOf(address(honest)));
        emit log_named_uint("honest t1 after withdrawing (started with 1e12)", t1.balanceOf(address(honest)));
        emit log_named_uint("manager t0 left", t0.balanceOf(address(m)));
        emit log_named_uint("manager t1 left", t1.balanceOf(address(m)));
        assertGe(t0.balanceOf(address(honest)), 1e12 - 1);
        assertGe(t1.balanceOf(address(honest)), 1e12 - 1);
    }
}
