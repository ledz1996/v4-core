// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Probe of the test tool, not of src/: is a balance set with vm.deal rolled back when the calling frame reverts?
import {Test} from "forge-std/Test.sol";
import {NativeERC20} from "../../src/test/NativeERC20.sol";

contract Mover is Test {
    function moveThenRevert(NativeERC20 f, address to, uint256 amt) external {
        f.transfer(to, amt);
        revert("after the face transfer");
    }

    function dealThenRevert(address to, uint256 amt) external {
        vm.deal(to, amt);
        revert("after deal");
    }

    receive() external payable {}
}

contract DealProbeTest is Test {
    function test_probe_dealInsideRevertedCall() public {
        Mover m = new Mover();
        NativeERC20 f = new NativeERC20();
        vm.deal(address(m), 10 ether);
        address to = address(0xCAFE);
        try m.dealThenRevert(to, 5 ether) {} catch {}
        emit log_named_uint("balance after vm.deal inside a reverted call (0 means rolled back)", to.balance);
        try m.moveThenRevert(f, to, 1 ether) {} catch {}
        emit log_named_uint("recipient after NativeERC20.transfer inside a reverted call", to.balance);
        emit log_named_uint("sender after NativeERC20.transfer inside a reverted call", address(m).balance);
    }
}
