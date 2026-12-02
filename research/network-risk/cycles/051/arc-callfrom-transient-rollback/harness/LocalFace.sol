// SPDX-License-Identifier: UNLICENSED
// cycle 051 local negative control only: stands in for Arc's native-asset ERC-20 face (6 decimals) on anvil.
pragma solidity 0.8.26;

contract LocalFace {
    function balanceOf(address a) external view returns (uint256) {
        return a.balance / 1e12;
    }
}
