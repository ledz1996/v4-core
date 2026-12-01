// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPM} from "./VActors.sol";
import {SkimLean} from "./VLean.sol";
import {UnitFace} from "./VFaceLocal.t.sol";

contract VLeanLocalTest is Test {
    address constant FACE = 0x3600000000000000000000000000000000000000;

    function _run(uint256 u, uint256 n) internal returns (uint256 gain, uint256 loss, uint256 gasRounds) {
        PoolManager pm = new PoolManager(address(0xA11CE));
        vm.etch(FACE, address(new UnitFace(u)).code);
        vm.deal(address(pm), 1 ether);
        SkimLean s = new SkimLean();
        gasRounds = s.run(IPM(address(pm)), FACE, n);
        gain = address(s).balance;
        loss = 1 ether - address(pm).balance;
    }

    function test_lean_arc_unit() public {
        (uint256 g1, uint256 l1,) = _run(1e12, 1);
        assertEq(g1, 1e12 - 1);
        assertEq(l1, g1);
        (uint256 g100, uint256 l100, uint256 a) = _run(1e12, 100);
        assertEq(g100, 100 * (1e12 - 1));
        assertEq(l100, g100);
        (,, uint256 b) = _run(1e12, 200);
        emit log_named_uint("local marginal gas per round (model face)", (b - a) / 100);
    }

    function test_CTL_lean_unit1() public {
        (uint256 g, uint256 l,) = _run(1, 100);
        assertEq(g, 0);
        assertEq(l, 0);
    }
}
