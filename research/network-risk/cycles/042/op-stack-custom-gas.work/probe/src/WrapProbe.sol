// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

interface IWrapped {
    function deposit() external payable;
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

/// Read-only probe for a wrapped native token. Placed by an eth_call state override, never deployed.
contract WrapProbe {
    function run(address wrapped, address target, uint256 amount)
        external
        returns (uint256 nativeBefore, uint256 wrappedBefore, bool depositOk, bool transferOk, uint256 nativeAfter, uint256 wrappedAfter, uint256 wrapperNativeBefore, uint256 wrapperNativeAfter)
    {
        nativeBefore = target.balance;
        wrappedBefore = IWrapped(wrapped).balanceOf(target);
        wrapperNativeBefore = wrapped.balance;
        (depositOk,) = wrapped.call{value: amount}(abi.encodeCall(IWrapped.deposit, ()));
        (transferOk,) = wrapped.call(abi.encodeCall(IWrapped.transfer, (target, amount)));
        nativeAfter = target.balance;
        wrappedAfter = IWrapped(wrapped).balanceOf(target);
        wrapperNativeAfter = wrapped.balance;
    }
}
