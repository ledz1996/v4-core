// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
import {Test} from "forge-std/Test.sol";
import {ArcRunner} from "./ArcProbe.sol";
import {NativeFace} from "./ArcFaceVerify.t.sol";

contract ArcProbeLocal is Test {
    function test_probe_on_local_face_model() public {
        NativeFace m = new NativeFace(1e12, 6);
        vm.etch(0x3600000000000000000000000000000000000000, address(m).code);
        vm.deal(address(this), 10e18);
        ArcRunner p = new ArcRunner();
        uint256[16] memory o = p.run{value: 2e18}();
        for (uint256 i; i < 16; ++i) emit log_named_uint(vm.toString(i), o[i]);
    }
}
