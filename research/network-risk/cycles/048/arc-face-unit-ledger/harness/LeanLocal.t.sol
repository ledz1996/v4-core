// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Cycle 48, arc-face-unit-ledger. Local run of the lean attacker rounds (same launcher that is used live),
// with the cycle-47 FaceModel etched at the face address. Checks the accounting of each variant and logs gas.

import {Test} from "forge-std/Test.sol";
import {FaceModel} from "./V1ArcFace.t.sol";
import {GasLauncher, LeanB, LeanC, LAUNCH, FACE, FORWARDER, LEAN_B, LEAN_C} from "./Lean.sol";

contract LeanLocalTest is Test {
    function _setUp(uint256 unit) internal {
        FaceModel model = new FaceModel(unit);
        vm.etch(FACE, address(model).code);
        vm.etch(LAUNCH, type(GasLauncher).runtimeCode);
        vm.setNonce(LAUNCH, 1);
        vm.etch(LEAN_B, type(LeanB).runtimeCode);
        vm.etch(LEAN_C, type(LeanC).runtimeCode);
        vm.etch(FORWARDER, hex"5f35ff"); // PUSH0 CALLDATALOAD SELFDESTRUCT
        vm.deal(address(this), 100 ether);
    }

    function _go(uint256 unit, uint256 variant, uint256 rounds) internal returns (GasLauncher.Obs memory o) {
        _setUp(unit);
        o = GasLauncher(LAUNCH).go{value: 1 ether + rounds}(variant, rounds, 1 ether);
    }

    function _check(uint256 variant) internal {
        uint256 unit = 1e12;
        GasLauncher.Obs memory a = _go(unit, variant, 100);
        assertTrue(a.attackOk, "attack ran");
        uint256 capital = variant < 2 ? 100 : 0;
        assertEq(a.attacker0, capital);
        assertEq(a.attacker1 - a.attacker0, 100 * (unit - 1), "gain = rounds * (unit - 1)");
        assertEq(a.pmNative0 - a.pmNative1, 100 * (unit - 1), "manager lost the same");
        assertFalse(a.fullWithdrawOk, "honest holder cannot withdraw everything");
        assertTrue(a.restWithdrawOk);
        assertEq(a.honestClaimEnd, 100 * (unit - 1), "unbacked claim");
        emit log_named_uint("variant", variant);
        emit log_named_uint("gas, 100 rounds", a.attackGas);
    }

    function test_variant_A() public { _check(0); }
    function test_variant_B() public { _check(1); }
    function test_variant_C() public { _check(2); }

    function _marginal(uint256 variant) internal {
        uint256 s = vm.snapshotState();
        GasLauncher.Obs memory a = _go(1e12, variant, 100);
        vm.revertToState(s);
        GasLauncher.Obs memory b = _go(1e12, variant, 200);
        assertTrue(a.attackOk && b.attackOk);
        emit log_named_uint("variant", variant);
        emit log_named_uint("marginal gas per round (local EVM, FaceModel)", (b.attackGas - a.attackGas) / 100);
    }

    function test_marginal_A() public { _marginal(0); }
    function test_marginal_B() public { _marginal(1); }
    function test_marginal_C() public { _marginal(2); }

    /// Control: with an 18-decimal face (unit 1) the same rounds gain nothing and the holder is whole.
    function _control(uint256 variant) internal {
        GasLauncher.Obs memory a = _go(1, variant, 100);
        assertTrue(a.attackOk);
        assertEq(a.attacker1, a.attacker0, "no gain with unit 1");
        assertEq(a.pmNative1, a.pmNative0);
        assertTrue(a.fullWithdrawOk);
        assertEq(a.honestClaimEnd, 0);
    }

    function test_control_unit1_A() public { _control(0); }
    function test_control_unit1_B() public { _control(1); }
    function test_control_unit1_C() public { _control(2); }
}
