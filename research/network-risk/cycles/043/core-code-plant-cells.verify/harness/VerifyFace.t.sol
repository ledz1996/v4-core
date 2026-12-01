// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cell settle-subtraction under A3. Lines src/PoolManager.sol:360, :358-359, :285-286 as written.
// The native face here is EchoFace. It differs from src/test/NativeERC20.sol in three ways: it has a unit,
// it has no allowance and no transferFrom, and its transfer runs the recipient's code with the value attached
// (the recipient of a face transfer can re-enter the PoolManager), falling back to a silent credit when the
// recipient cannot receive value, as the PoolManager cannot.

import "./VBase.sol";

contract EchoFace {
    Vm constant hevm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    uint256 public immutable unit;

    constructor(uint256 _unit) {
        unit = _unit;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / unit;
    }

    function transfer(address dst, uint256 n) external returns (bool) {
        uint256 w = n * unit;
        require(msg.sender.balance >= w, "face: balance");
        hevm.deal(msg.sender, msg.sender.balance - w);
        hevm.deal(address(this), address(this).balance + w);
        (bool ok,) = dst.call{value: w}("");
        if (!ok) {
            hevm.deal(address(this), address(this).balance - w);
            hevm.deal(dst, dst.balance + w);
        }
        return true;
    }
}

abstract contract FaceSuite is VBase {
    EchoFace face;
    uint256 U;
    uint256 constant FEE = 5e15; // native protocol fee accrued by one honest swap of 5 ether
    uint8 hook; // what the attacker's receive() does

    struct Out {
        Purse rook;
        Purse hana;
        Purse yuki;
        uint256 controller;
    }

    function _unit() internal pure virtual returns (uint256);

    function setUp() public {
        _world(new GrantCoin());
        U = _unit();
        face = new EchoFace(U);
        vm.prank(CONTROLLER);
        m.setProtocolFee(kNY, uint24(1000) | (uint24(1000) << 12));
        hana.trade(kNY, true, -5 ether);
        assertEq(m.protocolFeesAccrued(Currency.wrap(address(0))), FEE, "accrued native protocol fee");
    }

    function _finish() internal returns (Out memory o) {
        _closed();
        _hanaLeaves();
        _closed();
        _yukiLeaves();
        _closed();
        o.rook = _purse(address(this));
        o.hana = _purse(address(hana));
        o.yuki = _purse(address(yuki));
        o.controller = CONTROLLER.balance;
    }

    function _collect() internal {
        vm.prank(CONTROLLER);
        m.collectProtocolFees(CONTROLLER, Currency.wrap(address(0)), 0);
    }

    /// control: the controller collects the native fee outside any bracket, the attacker does nothing
    function _control() internal returns (Out memory o) {
        uint256 id = vm.snapshotState();
        _collect();
        o = _finish();
        vm.revertToState(id);
    }

    function _report(string memory name, Out memory c, Out memory a) internal view {
        console2.log(name);
        _show("  control  attacker", c.rook);
        _show("  attack   attacker", a.rook);
        _show("  control  hana    ", c.hana);
        _show("  attack   hana    ", a.hana);
        console2.log("  controller native, control and attack", c.controller, a.controller);
    }

    function _onReceive() internal override {
        if (hook == 1) {
            hook = 0;
            m.sync(Currency.wrap(address(face)));
        }
    }

    // ------------------------------------------------------------------ steps

    function s_feeNoPay() external self returns (bytes memory err, uint256 resBefore, uint256 balAfter) {
        m.sync(Currency.wrap(address(face)));
        resBefore = Peek.res(m);
        _collect();
        balAfter = face.balanceOf(address(m));
        bool ok;
        (ok, err) = address(m).call(abi.encodeCall(m.settle, ()));
        require(!ok, "settle did not revert after the fee left");
    }

    function s_feePay(uint256 units, bool collectFirst) external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(face)));
        if (collectFirst) _collect();
        face.transfer(address(m), units);
        if (!collectFirst) _collect();
        paid = m.settle();
        m.take(Currency.wrap(address(face)), address(this), paid);
    }

    function s_feeOfFaceId() external self returns (bytes memory err) {
        m.sync(Currency.wrap(address(face)));
        vm.prank(CONTROLLER);
        bool ok;
        (ok, err) = address(m).call(abi.encodeCall(m.collectProtocolFees, (CONTROLLER, Currency.wrap(address(face)), 0)));
        require(!ok, "collection of the synced face id did not revert");
        m.sync(Currency.wrap(address(0)));
    }

    function s_valueWhileFaceSynced() external self returns (bytes memory e1, bytes memory e2) {
        m.sync(Currency.wrap(address(face)));
        bool ok;
        (ok, e1) = address(m).call{value: 1 ether}(abi.encodeCall(m.settle, ()));
        require(!ok, "settle with value passed while the face was synced");
        (ok, e2) = address(m).call{value: 1 ether}(abi.encodeCall(m.settleFor, (address(mole))));
        require(!ok, "settleFor with value passed while the face was synced");
        m.sync(Currency.wrap(address(0)));
    }

    /// take through the face; the recipient code syncs the face while the PoolManager is at its low point
    function s_reenterTakeFace(uint256 units) external self returns (uint256 paid) {
        hook = 1;
        m.take(Currency.wrap(address(face)), address(this), units);
        face.transfer(address(m), units);
        paid = m.settle();
    }

    /// take native; the recipient code syncs the face at the low point; pay back through the face
    function s_reenterTakeNative(uint256 units, bool repayNative) external self returns (uint256 paid) {
        hook = 1;
        m.take(Currency.wrap(address(0)), address(this), units * U);
        face.transfer(address(m), units);
        paid = m.settle();
        // now: native delta -units*U, face delta +paid
        if (repayNative) {
            m.take(Currency.wrap(address(face)), address(this), paid);
            m.sync(Currency.wrap(address(0)));
            m.settle{value: units * U}();
        }
    }

    function s_forced(uint256 weiIn) external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(face)));
        new Pusher{value: weiIn}(payable(address(m)));
        paid = m.settle();
        if (paid > 0) m.take(Currency.wrap(address(face)), address(this), paid);
    }

    /// the rounding round of a coarser unit, n times inside one unlock
    function s_rounds(uint256 n) external self {
        for (uint256 i = 0; i < n; i++) {
            uint256 r = address(m).balance % U;
            m.take(Currency.wrap(address(0)), address(this), r + 1);
            m.sync(Currency.wrap(address(face)));
            new Pusher{value: 1}(payable(address(m)));
            uint256 paid = m.settle();
            if (paid > 0) m.take(Currency.wrap(address(face)), address(this), paid);
            m.sync(Currency.wrap(address(0)));
            m.settle{value: r + 1}();
        }
    }

    // ------------------------------------------------------------------ tests

    function test_fee_collected_inside_bracket_no_payment() public {
        Out memory c = _control();
        (bytes memory err, uint256 resBefore, uint256 balAfter) =
            abi.decode(m.unlock(abi.encodeCall(this.s_feeNoPay, ())), (bytes, uint256, uint256));
        assertEq(err, abi.encodeWithSignature("Panic(uint256)", 0x11), "not Panic(0x11) at line 360");
        assertEq(resBefore - balAfter, FEE / U, "the face balance did not fall by the fee");
        Out memory a = _finish();
        _report("native fee collected between sync(face) and settle, attacker pays nothing", c, a);
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
        _same(a.yuki, c.yuki, "yuki");
        assertEq(a.controller, c.controller, "controller");
    }

    function test_fee_collected_inside_bracket_attacker_pays() public {
        Out memory c = _control();
        for (uint256 k = 0; k < 2; k++) {
            uint256 id = vm.snapshotState();
            uint256 units = 20 ether / U;
            uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_feePay, (units, k == 0))), (uint256));
            assertEq(paid, units - FEE / U, "credit is not the payment less the collected fee");
            Out memory a = _finish();
            _report(
                k == 0
                    ? "fee collected, then attacker pays 20 native through the face"
                    : "attacker pays 20 native through the face, then fee collected",
                c,
                a
            );
            assertEq(a.rook.n + FEE, c.rook.n, "attacker did not lose exactly the fee");
            _same(a.yuki, c.yuki, "yuki");
            // the attacker's loss stays in the PoolManager as surplus: hana is paid exactly as in the control
            _same(a.hana, c.hana, "hana");
            assertEq(a.controller, c.controller, "controller");
            vm.revertToState(id);
        }
    }

    function test_fee_of_face_id_inside_bracket() public {
        Out memory c = _control();
        bytes memory err = abi.decode(m.unlock(abi.encodeCall(this.s_feeOfFaceId, ())), (bytes));
        assertEq(bytes4(err), bytes4(keccak256("ProtocolFeeCurrencySynced()")), "not ProtocolFeeCurrencySynced");
        _collect();
        Out memory a = _finish();
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
    }

    function test_value_while_face_synced() public {
        Out memory c = _control();
        (bytes memory e1, bytes memory e2) =
            abi.decode(m.unlock(abi.encodeCall(this.s_valueWhileFaceSynced, ())), (bytes, bytes));
        assertEq(bytes4(e1), bytes4(keccak256("NonzeroNativeValue()")));
        assertEq(bytes4(e2), bytes4(keccak256("NonzeroNativeValue()")));
        _collect();
        Out memory a = _finish();
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
    }

    function test_reenter_from_face_transfer() public {
        Out memory c = _control();
        uint256 units = 50 ether / U;
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_reenterTakeFace, (units))), (uint256));
        assertEq(paid, units, "credit after re-entered sync");
        _collect();
        Out memory a = _finish();
        _report("take through the face, sync from the recipient code, pay back through the face", c, a);
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
    }

    function test_reenter_from_native_take() public {
        Out memory c = _control();
        uint256 units = 50 ether / U;
        // leaving with native -50 and face +50 open: the unlock must revert at line 112
        // forge does not roll back vm.deal inside a frame that reverts (see test_harness_limit below), so the
        // state is restored from a snapshot after the expected revert
        uint256 id = vm.snapshotState();
        vm.expectRevert(bytes4(keccak256("CurrencyNotSettled()")));
        m.unlock(abi.encodeCall(this.s_reenterTakeNative, (units, false)));
        vm.revertToState(id);
        hook = 0;
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_reenterTakeNative, (units, true))), (uint256));
        assertEq(paid, units);
        _collect();
        Out memory a = _finish();
        _report("take native, sync(face) from the recipient code, pay back through the face, repay native", c, a);
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
    }

    function test_forced_native_inside_bracket() public {
        Out memory c = _control();
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_forced, (3 ether))), (uint256));
        assertEq(paid, 3 ether / U);
        _collect();
        Out memory a = _finish();
        _report("3 native forced in between sync(face) and settle", c, a);
        _same(a.rook, c.rook, "attacker");
        _same(a.hana, c.hana, "hana");
    }

    function test_rounding_rounds() public {
        Out memory c = _control();
        uint256 before_ = address(this).balance;
        uint256 mgrBefore = address(m).balance;
        uint256 g0 = gasleft();
        m.unlock(abi.encodeCall(this.s_rounds, (1)));
        uint256 gasOne = g0 - gasleft();
        uint256 gainOne = address(this).balance - before_;
        g0 = gasleft();
        m.unlock(abi.encodeCall(this.s_rounds, (20)));
        uint256 gasTwenty = g0 - gasleft();
        uint256 gainAll = address(this).balance - before_;
        console2.log("unit in wei", U);
        console2.log("gain of the attacker in wei, first round", gainOne);
        console2.log("gas of one round in its own unlock (call gas, without the 21000 base)", gasOne);
        console2.log("gas of twenty rounds in one unlock", gasTwenty);
        console2.log("gain of the attacker in wei after 21 rounds", gainAll);
        console2.log("PoolManager native lost in wei after 21 rounds", mgrBefore - address(m).balance);
        _collect();
        Out memory a = _finish();
        _report("21 rounding rounds", c, a);
        assertEq(gainAll, 21 * (U - 1), "gain per round is not unit minus one wei");
        assertEq(a.rook.n, c.rook.n + 21 * (U - 1), "attacker native");
        if (U == 1) {
            _same(a.hana, c.hana, "hana");
        } else {
            assertEq(a.hana.n + a.hana.cn, c.hana.n + c.hana.cn, "hana native plus unpaid native claims");
            console2.log("hana native short, left as claims, in wei", a.hana.cn);
        }
    }
}

/// A limit of every face built on vm.deal, src/test/NativeERC20.sol included.
contract DealRevertProbe is Test {
    EchoFace face = new EchoFace(1);

    receive() external payable {}

    function moveThenRevert(address to) external {
        face.transfer(to, 1 ether);
        revert("inner");
    }

    function test_harness_limit_deal_inside_reverted_frame() public {
        address sink = address(0xBEEF);
        vm.deal(address(this), 10 ether);
        vm.deal(sink, 0);
        try this.moveThenRevert(sink) {} catch {}
        console2.log("after a reverted frame that moved 1 native through the face: sender", address(this).balance);
        console2.log("after a reverted frame that moved 1 native through the face: sink", sink.balance);
    }
}

contract FaceSameUnitTest is FaceSuite {
    function _unit() internal pure override returns (uint256) {
        return 1;
    }
}

contract FaceCoarseUnitTest is FaceSuite {
    function _unit() internal pure override returns (uint256) {
        return 1e12;
    }
}
