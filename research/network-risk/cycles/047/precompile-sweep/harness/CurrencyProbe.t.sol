// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
// Pins the rule the classifier uses: what the compiled PoolManager concludes from balanceOf/transfer on
// precompiles and code-less addresses (EVM: cancun, as in foundry.toml).
import {Test} from "forge-std/Test.sol";
import {CurrencyProbe} from "./Scenario.sol";

contract CurrencyProbeTest is Test {
    CurrencyProbe p;

    function setUp() public {
        p = new CurrencyProbe();
    }

    // identity precompile echoes the 36-byte calldata: balanceOf succeeds and returns the first word
    function test_identity_balanceOf_returns_first_word() public view {
        uint256 v = p.bal(address(4));
        assertEq(v, uint256(bytes32(abi.encodePacked(bytes4(0x70a08231), bytes28(bytes32(uint256(uint160(address(p)))))))));
    }

    // sha256 precompile: 32 bytes returned, balanceOf succeeds with a constant
    function test_sha256_balanceOf_constant() public view {
        assertEq(p.bal(address(2)), uint256(sha256(abi.encodeWithSelector(0x70a08231, address(p)))));
    }

    // ecrecover returns empty data for this input: the PoolManager's balanceOf reverts
    function test_ecrecover_balanceOf_reverts() public {
        vm.expectRevert();
        p.bal(address(1));
    }

    // code-less address: balanceOf reverts (return data too short)
    function test_nocode_balanceOf_reverts() public {
        vm.expectRevert();
        p.bal(address(0xdead0001));
    }

    // ecrecover / code-less: transfer returns empty data, the PoolManager concludes success with nothing moved
    function test_ecrecover_transfer_succeeds_silently() public {
        p.xfer(address(1), address(0xbeef), 1e18);
        p.xfer(address(0xdead0001), address(0xbeef), 1e18);
    }

    // identity: transfer returns 68 bytes whose first word != 1 -> ERC20TransferFailed
    function test_identity_transfer_fails() public {
        vm.expectRevert();
        p.xfer(address(4), address(0xbeef), 1);
    }

    // negative control (planted): this asserts the old classifier rule (codeless => balanceOf reverts) for 0x04; must FAIL
    function test_PLANT_identity_reverts_wrong_rule() public {
        vm.expectRevert();
        p.bal(address(4));
    }
}
