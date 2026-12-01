// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Line 113 (Lock.lock()). One honest unlock happens in setUp; the test function is a later transaction.
// Run WITHOUT --isolate so that the two attacker calls in the test share one transaction.

import {Test} from "forge-std/Test.sol";
import {console2} from "forge-std/console2.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {Currency} from "../src/types/Currency.sol";
import {Step, Puppet} from "./Kit.sol";

contract LockOpenTest is Test {
    PoolManager internal pm;
    MockERC20 internal tok;
    Puppet internal X;
    Puppet internal H;

    function setUp() public {
        pm = new PoolManager(address(0xA11CE));
        tok = new MockERC20("T", "T", 18);
        X = new Puppet(IPoolManager(address(pm)));
        H = new Puppet(IPoolManager(address(pm)));
        tok.mint(address(H), 10e18);
        Step[] memory s = new Step[](1);
        s[0] = Step(address(H), 0, abi.encodeCall(Puppet.depositClaims, (Currency.wrap(address(tok)), 10e18, 1)), 0);
        assertTrue(H.locked(s));
    }

    function test_takeAfterAnUnlockThatReturned() public {
        uint256 pmBefore = tok.balanceOf(address(pm));
        assertTrue(X.locked(new Step[](0)), "empty unlock");
        Step[] memory s = new Step[](1);
        s[0] = Step(address(pm), 0, abi.encodeCall(IPoolManager.take, (Currency.wrap(address(tok)), address(X), 10e18)), 1);
        X.run(s);
        console2.log("manager token balance before/after:", pmBefore, tok.balanceOf(address(pm)));
        console2.log("attacker token balance after:", tok.balanceOf(address(X)));
        console2.log("honest claims still recorded:", pm.balanceOf(address(H), uint160(address(tok))));
        assertEq(tok.balanceOf(address(X)), 0, "attacker took tokens outside a lock");
        assertEq(bytes4(X.lastErr()), IPoolManager.ManagerLocked.selector);
        // the honest account can still open its own lock afterwards and withdraw
        Step[] memory w = new Step[](1);
        w[0] = Step(address(H), 0, abi.encodeCall(Puppet.withdrawClaims, (Currency.wrap(address(tok)), 10e18)), 0);
        assertTrue(H.locked(w), "honest withdrawal");
    }
    /// Lines 285-286 and 358-359: sync, then settle with nothing paid, then take.
    function test_syncSettleTakeWithoutPaying() public {
        uint256 pmBefore = tok.balanceOf(address(pm));
        Currency c = Currency.wrap(address(tok));
        Step[] memory s = new Step[](3);
        s[0] = Step(address(pm), 0, abi.encodeCall(IPoolManager.sync, (c)), 0);
        s[1] = Step(address(pm), 0, abi.encodeCall(IPoolManager.settle, ()), 0);
        s[2] = Step(address(pm), 0, abi.encodeCall(IPoolManager.take, (c, address(X), 10e18)), 0);
        bool ok = X.locked(s);
        console2.log("unlock returned:", ok);
        console2.log("manager token balance before/after:", pmBefore, tok.balanceOf(address(pm)));
        console2.log("attacker token balance after:", tok.balanceOf(address(X)));
        assertFalse(ok, "sync, settle, take went through with nothing paid");
        assertEq(tok.balanceOf(address(X)), 0);
    }
    /// A chain with no native asset: no account holds native balance and no call can carry value.
    function test_noNativeAsset() public {
        vm.deal(address(pm), 0);
        vm.deal(address(X), 0);
        Currency n = Currency.wrap(address(0));
        // a native take of 1 wei cannot be paid out
        Step[] memory s = new Step[](1);
        s[0] = Step(address(pm), 0, abi.encodeCall(IPoolManager.take, (n, address(X), 1)), 0);
        assertFalse(X.locked(s), "native take with no native balance");
        // native claims cannot be minted without a payment, and no payment exists
        s[0] = Step(address(pm), 0, abi.encodeCall(IPoolManager.mint, (address(X), 0, 1)), 0);
        assertFalse(X.locked(s), "unpaid native mint");
        s[0] = Step(address(pm), 1, abi.encodeCall(IPoolManager.settle, ()), 0);
        assertFalse(X.locked(s), "settle with value from an account with no balance");
        // the honest token claims are unaffected
        Step[] memory w = new Step[](1);
        w[0] = Step(address(H), 0, abi.encodeCall(Puppet.withdrawClaims, (Currency.wrap(address(tok)), 10e18)), 0);
        assertTrue(H.locked(w), "honest withdrawal");
        console2.log("honest token balance after withdrawal:", tok.balanceOf(address(H)));
        assertEq(tok.balanceOf(address(H)), 10e18);
    }
}
