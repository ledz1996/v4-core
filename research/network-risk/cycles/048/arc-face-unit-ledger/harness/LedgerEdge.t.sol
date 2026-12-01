// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Cycle 48, arc-face-unit-ledger. Targeted edges of sync / settle / mint / burn that the random
// differential does not generate (ids with dirty upper bytes, repeated settles, value with a synced face).

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../src/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "../src/types/Currency.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {FaceModel} from "./V1ArcFace.t.sol";
import {Pusher} from "./V1Actors.sol";

contract LedgerEdgeTest is Test, IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    address internal constant FACE = 0x3600000000000000000000000000000000000000;
    Currency internal constant NATIVE = Currency.wrap(address(0));
    Currency internal constant FACEC = Currency.wrap(FACE);
    IPoolManager internal pm;

    receive() external payable {}

    function setUp() public {
        FaceModel model = new FaceModel(1);
        vm.etch(FACE, address(model).code);
        pm = IPoolManager(address(new PoolManager(address(0xdead0001))));
        vm.deal(address(this), 100 ether);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm));
        (bool ok, bytes memory ret) = address(this).call(data);
        if (!ok) {
            assembly {
                revert(add(ret, 0x20), mload(ret))
            }
        }
        return "";
    }

    function _d(Currency c) internal view returns (int256) {
        return pm.currencyDelta(address(this), c);
    }

    function inDirtyIds() external {
        pm.sync(NATIVE);
        pm.settle{value: 100}();
        uint256 dirty0 = uint256(0xabc) << 160; // currency 0 with dirty upper bytes
        pm.mint(address(this), dirty0, 100);
        assertEq(_d(NATIVE), 0, "debited under the native id");
        assertEq(pm.balanceOf(address(this), 0), 100, "claim minted under the clean id");
        assertEq(pm.balanceOf(address(this), dirty0), 0, "nothing under the dirty id");
        pm.burn(address(this), (uint256(1) << 255) | 0, 40);
        assertEq(_d(NATIVE), 40);
        assertEq(pm.balanceOf(address(this), 0), 60);
        pm.take(NATIVE, address(this), 40);

        pm.sync(FACEC);
        new Pusher{value: 5}(payable(address(pm)));
        assertEq(pm.settle(), 5);
        uint256 dirtyF = (uint256(7) << 160) | uint160(FACE);
        pm.mint(address(this), dirtyF, 5);
        assertEq(_d(FACEC), 0);
        assertEq(_d(NATIVE), 0);
        assertEq(pm.balanceOf(address(this), uint160(FACE)), 5);
        assertEq(pm.balanceOf(address(this), dirtyF), 0);
        assertEq(pm.balanceOf(address(this), 0), 60, "native claims untouched by the face mint");
    }

    function test_dirty_ids() public {
        pm.unlock(abi.encodeCall(this.inDirtyIds, ()));
        assertEq(address(pm).balance, 65);
    }

    function inRepeatedSettle() external {
        pm.sync(FACEC);
        new Pusher{value: 3}(payable(address(pm)));
        assertEq(pm.settle(), 3, "first settle credits the inflow");
        assertEq(pm.settle(), 0, "second settle credits nothing");
        new Pusher{value: 5}(payable(address(pm)));
        assertEq(pm.settle(), 0, "an inflow after the settle is not credited without a sync");
        assertEq(_d(FACEC), 3);
        assertEq(_d(NATIVE), 0);
        // value with a synced face is refused and changes nothing
        pm.sync(FACEC);
        vm.expectRevert(IPoolManager.NonzeroNativeValue.selector);
        pm.settle{value: 1}();
        assertEq(Currency.unwrap(pm.getSyncedCurrency()), FACE);
        // sync(native) cancels the pending face sync; the native settle credits exactly msg.value
        new Pusher{value: 2}(payable(address(pm)));
        pm.sync(NATIVE);
        assertEq(pm.settle{value: 7}(), 7);
        assertEq(_d(NATIVE), 7);
        assertEq(_d(FACEC), 3, "the 2 wei pushed under the cancelled sync are credited to nobody");
        pm.take(NATIVE, address(this), 7);
        pm.take(FACEC, address(this), 3);
        // amounts of 2**127 and above are refused
        vm.expectRevert();
        pm.take(NATIVE, address(this), uint256(1) << 127);
        vm.expectRevert();
        pm.mint(address(this), 0, uint256(1) << 127);
    }

    function test_repeated_settle_and_value_with_synced_face() public {
        pm.unlock(abi.encodeCall(this.inRepeatedSettle, ()));
        assertEq(address(pm).balance, 7, "5 + 2 wei donated, nothing else left");
        assertEq(pm.getNonzeroDeltaCount(), 0);
        assertFalse(pm.isUnlocked());
    }
}
