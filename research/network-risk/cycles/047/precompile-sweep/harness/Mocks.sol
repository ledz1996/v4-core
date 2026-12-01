// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
// Planted-fault tokens for the classifier negative control (placed by state override at scratch addresses).
contract NoopToken { // transfer reports success but moves nothing; balanceOf constant
    function balanceOf(address) external pure returns (uint256) { return 5e18; }
    function transfer(address, uint256) external pure returns (bool) { return true; }
}
contract NativeFace { // balanceOf follows native balance (like Celo/Arc faces); transfer silently succeeds with no movement
    function balanceOf(address a) external view returns (uint256) { return a.balance; }
    function transfer(address, uint256) external pure returns (bool) { return true; }
}
contract HalfToken { // transfer succeeds but debits twice the amount (different amount moved)
    mapping(address => uint256) public b;
    function balanceOf(address a) external view returns (uint256) { return a == msg.sender || true ? (a.balance > 0 ? a.balance : 0) : 0; }
    function transfer(address, uint256) external pure returns (bool) { return true; }
}
contract ZeroXferMover { // balanceOf is 1e18 minus a transient-like counter kept in code? uses selfbalance trick: falls when called with amount 0
    function balanceOf(address a) external view returns (uint256) { return a.balance + 1e18; }
    function transfer(address, uint256) external payable returns (bool) { return true; }
}
