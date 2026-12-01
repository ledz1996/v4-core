// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "src/PoolManager.sol";
import {IPoolManager} from "src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "src/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "src/types/Currency.sol";
import {HToken} from "./InvTokens.sol";

/// Honest depositor that pays native like test/utils/CurrencySettler (settle{value} without a prior sync(native)).
contract NativeDepositor is IUnlockCallback {
    IPoolManager immutable pm;

    constructor(IPoolManager p) {
        pm = p;
    }

    function deposit(uint256 a) external payable {
        pm.unlock(abi.encode(a));
    }

    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        uint256 a = abi.decode(d, (uint256));
        pm.settle{value: a}();
        pm.mint(address(this), 0, a);
        return "";
    }
}

/// Observation, not a fund loss: when several user operations share one transaction's transient storage
/// (bundled user operations), any earlier operation can leave an ERC-20 synced (sync is callable without unlock,
/// PoolManager.sol:279-288), and a later honest native settle without its own sync(native) reverts with
/// NonzeroNativeValue (PoolManager.sol:356). Withdrawals (take/burn) are not affected.
contract SharedTxNativeDoSTest is Test {
    function test_staleSyncBlocksNativeSettleInSameTx() public {
        IPoolManager pm = IPoolManager(address(new PoolManager(address(this))));
        HToken t = new HToken("T");
        NativeDepositor honest = new NativeDepositor(pm);
        vm.deal(address(honest), 10 ether);

        // without a preceding sync, the deposit works
        uint256 snap = vm.snapshotState();
        honest.deposit(1 ether);
        assertEq(pm.balanceOf(address(honest), 0), 1 ether);
        vm.revertToState(snap);

        // an earlier operation in the same transaction (any account) syncs an ERC-20 outside any unlock
        vm.prank(address(0xA77AC4));
        pm.sync(Currency.wrap(address(t)));
        vm.expectRevert(IPoolManager.NonzeroNativeValue.selector);
        honest.deposit(1 ether);
        // the honest user's funds stay with the honest user
        assertEq(address(honest).balance, 10 ether);
    }
}
