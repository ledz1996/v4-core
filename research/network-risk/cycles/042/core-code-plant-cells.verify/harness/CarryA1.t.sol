// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cell "unlock-close" under A1. Run WITHOUT --isolate: each test function is then one transaction and
// every caller in it shares one transient storage (unlock flag, deltas, delta count, synced currency, reserves).

import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {Step, Puppet, EvilToken} from "./Kit.sol";
import {Arena} from "./Arena.sol";

contract CarryA1Test is Arena {
    using TransientStateLibrary for IPoolManager;

    MockERC20 internal t0;
    MockERC20 internal t1;
    Currency internal NATIVE = Currency.wrap(address(0));
    uint256 internal hLiqOps;

    function setUp() public {
        pm = new PoolManager(address(0xA11CE));
        MockERC20 a = new MockERC20("A", "A", 18);
        MockERC20 b = new MockERC20("B", "B", 18);
        (t0, t1) = address(a) < address(b) ? (a, b) : (b, a);
        evil = new EvilToken();
        X1 = new Puppet(IPoolManager(address(pm)));
        X2 = new Puppet(IPoolManager(address(pm)));
        H = new Puppet(IPoolManager(address(pm)));
        X1.befriend(address(X2));
        X2.befriend(address(X1));

        cur.push(NATIVE);
        cls.push(0);
        unitW.push(1);
        cur.push(Currency.wrap(address(t0)));
        cls.push(1);
        unitW.push(1);
        cur.push(Currency.wrap(address(t1)));
        cls.push(2);
        unitW.push(1);
        cur.push(Currency.wrap(address(evil)));
        cls.push(IGNORED);
        unitW.push(1);
        clsTok[0] = address(0);
        clsTok[1] = address(t0);
        clsTok[2] = address(t1);

        keys.push(PoolKey(NATIVE, Currency.wrap(address(t1)), 3000, 60, IHooks(address(0))));
        keys.push(PoolKey(Currency.wrap(address(t0)), Currency.wrap(address(t1)), 3000, 60, IHooks(address(0))));
        pm.initialize(keys[0], SQRT_1_1);
        pm.initialize(keys[1], SQRT_1_1);

        _fund(address(X1), 100 ether);
        _fund(address(X2), 10 ether);
        _fund(address(H), 100 ether);
        for (uint256 c = 0; c < NCLS; c++) {
            x0[c] = _xWealth(c);
            h0[c] = _wallet(address(H), c);
        }

        // the honest account: two positions and three kinds of claims
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, 500e18, bytes32(0), 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, 1000e18, bytes32(0), 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[0], 3 ether, 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[1], 5e18, 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[2], 2e18, 1))));
        // the attacker also has ordinary holdings, so burn and liquidity removal are available to it
        assertTrue(_one(X1, abi.encodeCall(Puppet.liq, (keys[1], -60, 60, 10e18, bytes32(uint256(1)), 1))));
        assertTrue(_one(X1, abi.encodeCall(Puppet.depositClaims, (cur[0], 1 ether, 1))));
        assertTrue(_one(X1, abi.encodeCall(Puppet.depositClaims, (cur[1], 1e18, 1))));
    }

    function _fund(address a, uint256 v) internal {
        vm.deal(a, v);
        t0.mint(a, v);
        t1.mint(a, v);
    }

    function _honestOp() internal override {
        uint256 k = _r(8);
        if (k == 0) {
            assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[1 + _r(2)], 1 + _r(1e18), 0))), "h dep erc20");
        } else if (k == 1) {
            uint256 i = _r(3);
            uint256 bal = pm.balanceOf(address(H), cur[i].toId());
            if (bal > 0) {
                assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (cur[i], 1 + _r(bal)))), "h withdraw");
            }
        } else if (k == 2 || k == 3) {
            // native deposit in the repository's CurrencySettler order: no sync before settle{value}
            uint256 v = 1 + _r(1e18);
            if (!_one(H, abi.encodeCall(Puppet.depositClaims, (cur[0], v, 0)))) {
                blocked++;
                // the same deposit with sync(address(0)) first must go through
                assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[0], v, 1))), "h native dep after sync");
            }
        } else if (k == 4) {
            hLiqOps++;
            assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, int256(1 + _r(1e18)), bytes32(0), 0))), "h add T");
        } else if (k == 5) {
            hLiqOps++;
            assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, -int256(1 + _r(1e18)), bytes32(0), 0))), "h rem T");
        } else if (k == 6) {
            hLiqOps++;
            // removing liquidity from the native pool pays out only, so no sync is needed
            assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, -int256(1 + _r(1e18)), bytes32(0), 0))), "h rem N");
        } else {
            hLiqOps++;
            if (!_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, int256(1 + _r(1e18)), bytes32(0), 0)))) {
                blocked++;
                assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, int256(1 + _r(1e18)), bytes32(0), 1))), "h add N after sync");
            }
        }
    }

    /// Random interleaving of attacker unlocks, attacker calls outside a lock and honest operations,
    /// all in one transaction. Then everyone exits.
    function testFuzz_carry(uint256 seed) public {
        rng = seed;
        uint256 n = 4 + _r(10);
        for (uint256 j = 0; j < n; j++) {
            uint256 k = _r(8);
            if (k < 3) _attackerLocked();
            else if (k < 5) _attackerTopLevel();
            else _honestOp();
            _custody();
            assertFalse(IPoolManager(address(pm)).isUnlocked(), "lock left open");
            assertEq(IPoolManager(address(pm)).getNonzeroDeltaCount(), 0, "delta count carried");
        }
        _exits(-120, 120);
        for (uint256 c = 0; c < NCLS; c++) {
            assertLe(_xWealth(c), x0[c], "attacker ends with more than it started with");
            assertGe(_wallet(address(H), c) + 4 * (hLiqOps + 4), h0[c], "honest account ends with less");
        }
    }
}
