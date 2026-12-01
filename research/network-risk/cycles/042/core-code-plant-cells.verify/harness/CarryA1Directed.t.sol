// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Directed cases for "unlock-close" under A1, with the balances printed. Run WITHOUT --isolate.

import {console2} from "forge-std/console2.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {Currency} from "../src/types/Currency.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {Step, Puppet} from "./Kit.sol";
import {CarryA1Test} from "./CarryA1.t.sol";

contract CarryA1DirectedTest is CarryA1Test {
    using TransientStateLibrary for IPoolManager;

    IPoolManager internal m;
    int256 internal seenDelta;

    function _m() internal view returns (IPoolManager) {
        return IPoolManager(address(pm));
    }

    function see(address who, Currency c) external {
        seenDelta = _m().currencyDelta(who, c);
    }

    function _pmS(bytes memory data, uint256 value, uint8 mode) internal view returns (Step memory) {
        return Step(address(pm), value, data, mode);
    }

    function _arr(Step memory a) internal pure returns (Step[] memory s) {
        s = new Step[](1);
        s[0] = a;
    }

    function _arr(Step memory a, Step memory b) internal pure returns (Step[] memory s) {
        s = new Step[](2);
        s[0] = a;
        s[1] = b;
    }

    function _arr(Step memory a, Step memory b, Step memory c) internal pure returns (Step[] memory s) {
        s = new Step[](3);
        s[0] = a;
        s[1] = b;
        s[2] = c;
    }

    /// Unlock by `p` whose failure is swallowed so that the revert data can be read from p.lastErr().
    function _unlockErr(Puppet p, Step[] memory inner) internal returns (bytes memory) {
        uint256 before = p.swallowed();
        p.run(_arr(_pmS(abi.encodeCall(_m().unlock, (abi.encode(inner))), 0, 1)));
        if (p.swallowed() == before) return "";
        return p.lastErr();
    }

    function _log(string memory tag) internal view {
        console2.log(tag);
        console2.log("  manager  native / T0:", address(pm).balance, t0.balanceOf(address(pm)));
        console2.log("  attacker native / T0:", _xWealth(0), _xWealth(1));
        console2.log("  honest   native / T0:", address(H).balance, t0.balanceOf(address(H)));
        console2.log("  honest claims native / T0:", pm.balanceOf(address(H), 0), pm.balanceOf(address(H), cur[1].toId()));
    }

    /// A sync left behind by the first caller blocks a later native deposit that does not sync first.
    /// It blocks nothing else, and anyone lifts it with sync(address(0)).
    function test_staleSync_blocksOnlyUnsyncedNativeDeposit() public {
        _log("start");
        X1.run(_arr(_pmS(abi.encodeCall(_m().sync, (cur[1])), 0, 0))); // first caller: sync(T0), no settle
        assertEq(Currency.unwrap(_m().getSyncedCurrency()), address(t0));

        // second caller, same transient storage: native deposit in CurrencySettler order
        bytes memory err = _unlockErr(H, _arr(Step(address(H), 0, abi.encodeCall(Puppet.depositClaims, (cur[0], 1 ether, 0)), 0)));
        assertEq(bytes4(err), IPoolManager.NonzeroNativeValue.selector, "blocked by NonzeroNativeValue");
        _log("after the blocked deposit (nothing moved)");

        // withdrawals of every kind still work while the stale sync is in place
        assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (cur[0], 1 ether))), "native claims out");
        assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (cur[1], 1e18))), "T0 claims out");
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, -100e18, bytes32(0), 0))), "native liquidity out");
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, -100e18, bytes32(0), 0))), "T0/T1 liquidity out");
        assertEq(Currency.unwrap(_m().getSyncedCurrency()), address(t0), "still stale");
        // an ERC-20 deposit in CurrencySettler order (sync first) also works and clears the stale sync
        // a third party lifts the block for native deposits
        vm.prank(address(0xBEEF));
        pm.sync(cur[0]);
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[0], 1 ether, 0))), "native deposit after lift");
        _log("end");
    }

    /// Stale reserves never credit the first caller with someone else's payment.
    function test_staleReserves_creditNobodyElse() public {
        uint256 xT0 = _xWealth(1);
        uint256 hT0 = t0.balanceOf(address(H));
        _log("start");
        X1.run(_arr(_pmS(abi.encodeCall(_m().sync, (cur[1])), 0, 0))); // stale sync(T0) at R
        // honest deposit of 1e18 T0 in CurrencySettler order (it syncs again)
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[1], 1e18, 0))));
        // the first caller now settles: nothing is synced any more, so it is a native settle of 0
        assertTrue(
            X1.locked(
                _arr(_pmS(abi.encodeCall(_m().settle, ()), 0, 0), Step(address(this), 0, abi.encodeCall(this.see, (address(X1), cur[1])), 0))
            )
        );
        assertEq(seenDelta, 0, "no credit from the honest deposit");

        // stale sync again, then the balance falls because the honest account withdraws
        X1.run(_arr(_pmS(abi.encodeCall(_m().sync, (cur[1])), 0, 0)));
        assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (cur[1], 1e18))));
        // the first caller pushes 0.4e18 and settles against the stale reserves: line 360 reverts
        bytes memory err = _unlockErr(
            X1,
            _arr(
                Step(address(t0), 0, abi.encodeWithSignature("transfer(address,uint256)", address(pm), 0.4e18), 0),
                _pmS(abi.encodeCall(_m().settle, ()), 0, 0)
            )
        );
        assertEq(err, abi.encodeWithSignature("Panic(uint256)", 0x11), "line 360 underflow");
        // a careless honest deposit that does not sync first (transfer, then settle) against the same stale
        // reserves: credited 1e18 for 2e18 paid, so its mint of 2e18 leaves a delta and the unlock reverts
        err = _unlockErr(H, _arr(Step(address(H), 0, abi.encodeCall(Puppet.depositClaims, (cur[1], 2e18, 3)), 0)));
        assertEq(bytes4(err), IPoolManager.CurrencyNotSettled.selector, "under-credit reverts the careless deposit");
        assertEq(_xWealth(1), xT0, "attacker T0 unchanged");
        assertEq(t0.balanceOf(address(H)), hT0, "honest T0 wallet unchanged after deposit and withdrawal");
        _log("end");
    }

    /// A second caller inside the first caller's lock, the lock after the unlock returns, and a reverted inner call.
    function test_secondCaller_lock_revertedInner() public {
        uint256 xT0 = _xWealth(1);
        uint256 pmT0 = t0.balanceOf(address(pm));
        // X2 takes 1e18 T0 inside X1's lock and nobody pays
        Step[] memory inner = _arr(_pmS(abi.encodeCall(_m().take, (cur[1], address(X2), 1e18)), 0, 0));
        bytes memory err = _unlockErr(X1, _arr(Step(address(X2), 0, abi.encodeCall(Puppet.run, (inner)), 0)));
        assertEq(bytes4(err), IPoolManager.CurrencyNotSettled.selector);
        assertEq(_xWealth(1), xT0);
        assertEq(t0.balanceOf(address(pm)), pmT0);

        // an unlock that returns leaves the lock closed for the next caller in the same transient storage
        assertTrue(X1.locked(new Step[](0)));
        assertFalse(_m().isUnlocked());
        bytes[5] memory calls = [
            abi.encodeCall(_m().take, (cur[1], address(X2), 1)),
            abi.encodeCall(_m().settle, ()),
            abi.encodeCall(_m().mint, (address(X2), cur[1].toId(), 1)),
            abi.encodeCall(_m().burn, (address(X1), cur[1].toId(), 1)),
            abi.encodeCall(_m().clear, (cur[1], 0))
        ];
        for (uint256 j = 0; j < calls.length; j++) {
            X2.run(_arr(_pmS(calls[j], 0, 1)));
            assertEq(bytes4(X2.lastErr()), IPoolManager.ManagerLocked.selector);
        }

        // a take inside a frame that reverts leaves no delta and moves nothing
        assertTrue(
            X1.locked(_arr(Step(address(0), 0, abi.encode(inner), 2), Step(address(this), 0, abi.encodeCall(this.see, (address(X1), cur[1])), 0)))
        );
        assertEq(seenDelta, 0);
        assertEq(_xWealth(1), xT0);
        assertEq(t0.balanceOf(address(pm)), pmT0);
        console2.log("attacker T0 before/after", xT0, _xWealth(1));
        console2.log("manager  T0 before/after", pmT0, t0.balanceOf(address(pm)));
    }

    /// How much of the generator's output actually executes: counts over 60 seeds.
    function test_generatorCoverage() public {
        uint256 runs = 60;
        uint256 unlockOk;
        uint256 blockedDeposits;
        uint256 staleCheckpoints;
        uint256 checkpoints;
        uint256 attackerLost;
        for (uint256 sd = 1; sd <= runs; sd++) {
            uint256 snap = vm.snapshotState();
            rng = uint256(keccak256(abi.encode("coverage", sd)));
            xLockedOk = 0;
            blocked = 0;
            uint256 n = 4 + _r(10);
            for (uint256 j = 0; j < n; j++) {
                uint256 k = _r(8);
                if (k < 3) _attackerLocked();
                else if (k < 5) _attackerTopLevel();
                else _honestOp();
                checkpoints++;
                if (Currency.unwrap(_m().getSyncedCurrency()) != address(0)) staleCheckpoints++;
            }
            _exits(-120, 120);
            uint256 lost;
            for (uint256 c = 0; c < NCLS; c++) {
                assertLe(_xWealth(c), x0[c]);
                if (_xWealth(c) < x0[c]) lost = 1;
            }
            (uint256 a, uint256 b) = (xLockedOk, blocked);
            vm.revertToState(snap);
            unlockOk += a;
            blockedDeposits += b;
            attackerLost += lost;
        }
        console2.log("seeds", runs);
        console2.log("checkpoints (segments)", checkpoints);
        console2.log("checkpoints with a synced currency left behind", staleCheckpoints);
        console2.log("attacker unlocks that returned", unlockOk);
        console2.log("honest native deposits blocked, then passed after sync(address(0))", blockedDeposits);
        console2.log("seeds where the attacker ended with less than it started with", attackerLost);
    }
}
