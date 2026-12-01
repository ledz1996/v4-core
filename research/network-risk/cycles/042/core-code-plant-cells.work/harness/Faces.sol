// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell settle-subtraction under A3. Local models of an ERC-20 face of the native asset.
// The unit-equal face is src/test/NativeERC20.sol, used unchanged. These two are the unit's own.
import {Test} from "forge-std/Test.sol";

/// A face whose unit is `scale` native units: balanceOf truncates, transfer moves amount * scale without calling the recipient.
/// With scale = 1e12 this is a 6 decimals face over an 18 decimals native asset.
contract ScaledNativeFace is Test {
    uint256 public immutable scale;

    constructor(uint256 s) {
        scale = s;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / scale;
    }

    function transfer(address dst, uint256 wad) external returns (bool) {
        uint256 n = wad * scale;
        require(msg.sender.balance >= n, "face: balance");
        vm.deal(msg.sender, msg.sender.balance - n);
        vm.deal(dst, dst.balance + n);
        return true;
    }
}

/// A face whose transfer needs the amount attached as value, built to match what the established-l1 unit reports
/// for Polygon's 0x0000000000000000000000000000000000001010 (research/network-risk/cycles/042/established-l1.research.json):
/// balanceOf is the BALANCE opcode; transfer is payable, returns false when msg.value differs from the amount (and
/// keeps the value), refuses itself as recipient, and forwards the amount in a call with 5,000 gas and empty
/// calldata behind a reentrancy flag, passing a revert up. No transferFrom, no approve.
contract ValueNativeFace {
    bool private entered;

    function balanceOf(address a) external view returns (uint256) {
        return a.balance;
    }

    function transfer(address to, uint256 value) external payable returns (bool) {
        if (msg.value != value) return false;
        require(to != address(this), "can't send to MRC20");
        require(!entered, "reentrancy");
        entered = true;
        (bool ok, bytes memory ret) = to.call{value: value, gas: 5000}("");
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        entered = false;
        return true;
    }
}
