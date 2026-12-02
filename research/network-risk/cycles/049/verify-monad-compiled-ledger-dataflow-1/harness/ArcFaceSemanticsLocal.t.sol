// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
import {Test} from "forge-std/Test.sol";
import {ArcFaceSemantics, HelperA, HelperB} from "./ArcFaceSemantics.sol";
import {NativeFace} from "./ArcFaceVerify.t.sol";

contract ArcFaceSemanticsLocal is Test {
    function _run(uint256 scale) internal {
        NativeFace m = new NativeFace(scale, 6);
        vm.etch(0x3600000000000000000000000000000000000000, address(m).code);
        address P = address(0xC0DE0001); address A = address(0xC0DE000a); address B = address(0xC0DE000b);
        vm.etch(P, type(ArcFaceSemantics).runtimeCode); vm.deal(P, 5e12 - 1);
        vm.etch(A, type(HelperA).runtimeCode); vm.deal(A, 1);
        vm.etch(B, type(HelperB).runtimeCode); vm.deal(B, 1);
        uint256[9] memory o = ArcFaceSemantics(P).run(A, B);
        for (uint256 i; i < 9; ++i) emit log_named_uint(vm.toString(i), o[i]);
    }
    function test_model_scale_1e12() public { _run(1e12); }
    function test_control_scale_1() public { _run(1); }
}
