// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {console2} from "forge-std/console2.sol";
import {NativeERC20} from "../src/test/NativeERC20.sol";
import {Bomb} from "./Kit.sol";

/// Does a balance change made through the cheatcode survive the revert of the frame that made it?
contract CheatJournalTest is Test {
    address internal constant A = address(0xAAAA);
    address internal constant B = address(0xBBBB);

    function dealThenRevert() external {
        vm.deal(A, 7 ether);
        revert("x");
    }

    function test_dealIsNotRolledBack() public {
        vm.deal(A, 1 ether);
        try this.dealThenRevert() {} catch {}
        console2.log("balance of A after a reverted frame that set it to 7 ether:", A.balance);
    }

    function nativeErc20ThenRevert(NativeERC20 t) external {
        t.transferFrom(A, B, 1 ether);
        revert("x");
    }

    function test_repoDoubleIsNotRolledBack() public {
        NativeERC20 t = new NativeERC20();
        vm.deal(A, 1 ether);
        vm.prank(A);
        t.approve(address(this), type(uint256).max);
        try this.nativeErc20ThenRevert(t) {} catch {}
        console2.log("A after reverted NativeERC20 transfer of 1 ether:", A.balance);
        console2.log("B after reverted NativeERC20 transfer of 1 ether:", B.balance);
    }

    function prankBombThenRevert(bool doRevert) external {
        vm.prank(A);
        new Bomb{value: 1 ether}(B);
        if (doRevert) revert("x");
    }

    function test_prankedForcedTransfer() public {
        vm.deal(A, 3 ether);
        vm.deal(address(this), 0);
        this.prankBombThenRevert(false);
        console2.log("A, B after a pranked forced transfer of 1 ether:", A.balance, B.balance);
        try this.prankBombThenRevert(true) {} catch {}
        console2.log("A, B after the same in a reverted frame:", A.balance, B.balance);
    }
}

contract TStore {
    function set(uint256 v) external {
        assembly {
            tstore(0, v)
        }
    }

    function get() external view returns (uint256 v) {
        assembly {
            v := tload(0)
        }
    }
}

/// Does vm.revertToState put transient storage back? Run without --isolate.
contract SnapshotTransientTest is Test {
    function test_revertToStateAndTransientStorage() public {
        TStore t = new TStore();
        t.set(1);
        uint256 snap = vm.snapshotState();
        t.set(2);
        vm.revertToState(snap);
        console2.log("transient value after set(1), snapshot, set(2), revertToState:", t.get());
    }
}
