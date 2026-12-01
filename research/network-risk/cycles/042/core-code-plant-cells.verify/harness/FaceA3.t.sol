// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cell "settle-subtraction" under A3: the native asset has a second face, an ERC-20 address whose
// balanceOf reads the native balance. Three faces, none of them src/test/NativeERC20.sol:
//   kind 0  UnitFace(1)     same unit, moved by a precompile-like transfer
//   kind 1  UnitFace(1e12)  a 6 decimal face of an 18 decimal native asset, balanceOf rounds down
//   kind 2  ValueFace       transfer must carry its value and pays by a plain send
// The manager's native balance can also be raised by a forced transfer (SELFDESTRUCT beneficiary).
// Run WITHOUT --isolate.

import {console2} from "forge-std/console2.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {Step, Puppet, EvilToken, UnitFace, ValueFace, Bomb} from "./Kit.sol";
import {Arena} from "./Arena.sol";

abstract contract FaceArena is Arena {
    using TransientStateLibrary for IPoolManager;

    MockERC20 internal tA;
    MockERC20 internal tB;
    Currency internal NATIVE = Currency.wrap(address(0));
    Currency internal FACE;
    uint256 internal u; // native wei per face unit
    uint256 internal faceOne; // face units in one whole native coin
    uint256 internal hLiqOps;
    IPoolManager internal m;

    // probes written by probe()
    int256[8] internal pNative;
    int256[8] internal pFace;
    uint256[8] internal pHeld;

    function kind() internal pure virtual returns (uint256);

    function setUp() public {
        pm = new PoolManager(address(0xA11CE));
        m = IPoolManager(address(pm));
        tA = new MockERC20("A", "A", 18);
        tB = new MockERC20("B", "B", 18);
        evil = new EvilToken();
        if (kind() == 2) {
            FACE = Currency.wrap(address(new ValueFace()));
            u = 1;
        } else {
            u = kind() == 0 ? 1 : 1e12;
            FACE = Currency.wrap(address(new UnitFace(u)));
        }
        faceOne = 1e18 / u;
        X1 = new Puppet(m);
        X2 = new Puppet(m);
        H = new Puppet(m);
        X1.befriend(address(X2));
        X2.befriend(address(X1));
        X1.setFace(FACE, u, kind() == 2);
        X2.setFace(FACE, u, kind() == 2);
        H.setFace(FACE, u, kind() == 2);

        cur.push(NATIVE);
        cls.push(0);
        unitW.push(1);
        cur.push(FACE);
        cls.push(0);
        unitW.push(u);
        cur.push(Currency.wrap(address(tA)));
        cls.push(1);
        unitW.push(1);
        cur.push(Currency.wrap(address(tB)));
        cls.push(2);
        unitW.push(1);
        cur.push(Currency.wrap(address(evil)));
        cls.push(IGNORED);
        unitW.push(1);
        clsTok[0] = address(0);
        clsTok[1] = address(tA);
        clsTok[2] = address(tB);

        keys.push(PoolKey(NATIVE, cur[2], 3000, 60, IHooks(address(0))));
        keys.push(_sorted(FACE, cur[2]));
        keys.push(_sorted(cur[2], cur[3]));
        for (uint256 q = 0; q < keys.length; q++) {
            pm.initialize(keys[q], SQRT_1_1);
        }

        _fund(address(X1), 100 ether);
        _fund(address(X2), 10 ether);
        _fund(address(H), 100 ether);
        for (uint256 c = 0; c < NCLS; c++) {
            x0[c] = _xWealth(c);
            h0[c] = _wallet(address(H), c);
        }

        // the honest account deposits through both faces: positions and claims on each
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, 500e18, bytes32(0), 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[2], -120, 120, 500e18, bytes32(0), 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (NATIVE, 3 ether, 1))));
        assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[2], 2e18, 1))));
        if (kind() != 2) {
            assertTrue(
                _one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, int256(500 * faceOne), bytes32(0), 1)))
            );
            assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (FACE, 5 * faceOne, 1))));
        }
        assertTrue(_one(X1, abi.encodeCall(Puppet.depositClaims, (NATIVE, 1 ether, 1))));
        if (kind() != 2) {
            assertTrue(_one(X1, abi.encodeCall(Puppet.depositClaims, (FACE, faceOne, 1))));
            assertTrue(
                _one(X1, abi.encodeCall(Puppet.liq, (keys[1], -60, 60, int256(10 * faceOne), bytes32(uint256(1)), 1)))
            );
        }
    }

    function _sorted(Currency a, Currency b) internal pure returns (PoolKey memory) {
        return a < b ? PoolKey(a, b, 3000, 60, IHooks(address(0))) : PoolKey(b, a, 3000, 60, IHooks(address(0)));
    }

    function _fund(address a, uint256 v) internal {
        vm.deal(a, v);
        tA.mint(a, v);
        tB.mint(a, v);
    }

    function _amtFor(uint256 i) internal override returns (uint256) {
        if (i != 1 || u == 1) return _amt(i);
        uint256 k = _r(14);
        if (k == 0) return 0;
        if (k == 1) return 1;
        if (k == 2) return 2;
        if (k == 3) return 3;
        if (k == 4) return 1e6;
        if (k == 5) return 5e6;
        if (k == 6) return _held(i);
        if (k == 7) return _held(i) + 1;
        if (k == 8) return _claims(i);
        if (k == 9) return m.getSyncedReserves();
        if (k == 10) return type(uint256).max;
        if (k == 11) return (uint256(1) << 127) - 1;
        return _r(1e7);
    }

    function _skipHonestExit(uint256 i) internal view override returns (bool) {
        return kind() == 2 && i == 1;
    }

    function _honestOp() internal override {
        uint256 k = _r(8);
        if (k == 0) {
            uint256 v = 1 + _r(1e18);
            if (!_one(H, abi.encodeCall(Puppet.depositClaims, (NATIVE, v, 0)))) {
                blocked++;
                assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (NATIVE, v, 1))), "h native dep after sync");
            }
        } else if (k == 1) {
            uint256 bal = pm.balanceOf(address(H), 0);
            if (bal > 0) assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (NATIVE, 1 + _r(bal)))), "h wd native");
        } else if (k == 2 && kind() != 2) {
            assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (FACE, 1 + _r(faceOne), 1))), "h dep face");
        } else if (k == 3 && kind() != 2) {
            uint256 bal = pm.balanceOf(address(H), FACE.toId());
            if (bal > 0) assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (FACE, 1 + _r(bal)))), "h wd face");
        } else if (k == 4) {
            hLiqOps++;
            assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, -int256(1 + _r(1e18)), bytes32(0), 0))), "h rem N");
        } else if (k == 5) {
            hLiqOps++;
            int256 dl = int256(1 + _r(1e18));
            if (!_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, dl, bytes32(0), 0)))) {
                blocked++;
                assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[0], -120, 120, dl, bytes32(0), 1))), "h add N after sync");
            }
        } else if (k == 6 && kind() != 2) {
            hLiqOps++;
            int256 dl = int256(1 + _r(faceOne));
            if (_r(2) == 0) dl = -dl;
            assertTrue(_one(H, abi.encodeCall(Puppet.liq, (keys[1], -120, 120, dl, bytes32(0), 1))), "h liq F");
        } else {
            assertTrue(_one(H, abi.encodeCall(Puppet.depositClaims, (cur[2 + _r(2)], 1 + _r(1e18), 0))), "h dep erc20");
        }
    }

    function _fuzz(uint256 seed, uint256 buffer, uint256 perSettleSlack) internal {
        rng = seed;
        if (buffer > 0) vm.deal(address(pm), address(pm).balance + buffer);
        uint256 n = 4 + _r(10);
        for (uint256 j = 0; j < n; j++) {
            uint256 k = _r(8);
            if (k < 4) _attackerLocked();
            else if (k < 5) _attackerTopLevel();
            else _honestOp();
            _custody();
            assertFalse(m.isUnlocked(), "lock left open");
        }
        _exits(-120, 120);
        assertLe(_xWealth(0), x0[0] + nSettle * perSettleSlack, "attacker ends with more native asset");
        assertLe(_xWealth(1), x0[1], "attacker ends with more A");
        assertLe(_xWealth(2), x0[2], "attacker ends with more B");
        assertGe(_wallet(address(H), 0) + 4 * (hLiqOps + 4) * u, h0[0], "honest account ends with less native asset");
        assertGe(_wallet(address(H), 1) + 4 * (hLiqOps + 4), h0[1], "honest account ends with less A");
        assertGe(_wallet(address(H), 2) + 4 * (hLiqOps + 4), h0[2], "honest account ends with less B");
    }

    /// Replays one seed and, after every segment, tries the full exit on a snapshot to find the
    /// first segment after which the honest account can no longer leave.
    function _debug(uint256 seed) internal {
        rng = seed;
        uint256 n = 4 + _r(10);
        for (uint256 j = 0; j < n; j++) {
            uint256 k = _r(8);
            uint256 bal0 = address(pm).balance;
            uint256 xw0 = _xWealth(0);
            uint256 hw0 = _wallet(address(H), 0);
            if (k < 4) _attackerLocked();
            else if (k < 5) _attackerTopLevel();
            else _honestOp();
            console2.log("segment", j, k < 4 ? "attacker unlock" : k < 5 ? "attacker outside lock" : "honest");
            console2.log("  manager native before/after", bal0, address(pm).balance);
            console2.log("  attacker native before/after", xw0, _xWealth(0));
            console2.log("  honest native before/after", hw0, _wallet(address(H), 0));
            uint256 saveRng = rng;
            uint256 snap = vm.snapshotState();
            bool ok = this.tryExits();
            vm.revertToState(snap);
            rng = saveRng;
            console2.log("  full exit possible:", ok);
        }
    }

    function tryExits() external returns (bool) {
        try this.doExits() {
            return true;
        } catch {
            return false;
        }
    }

    function doExits() external {
        _exits(-120, 120);
    }

    // ---- directed probes ----

    function probe(uint256 tag) external {
        pNative[tag] = m.currencyDelta(address(X1), NATIVE);
        pFace[tag] = m.currencyDelta(address(X1), FACE);
        pHeld[tag] = address(pm).balance;
    }

    function _p(uint256 tag) internal view returns (Step memory) {
        return Step(address(this), 0, abi.encodeCall(this.probe, (tag)), 0);
    }

    function _pmStep(bytes memory data, uint256 value, uint8 mode) internal view returns (Step memory) {
        return Step(address(pm), value, data, mode);
    }
}

contract FaceSameUnitTest is FaceArena {
    using TransientStateLibrary for IPoolManager;

    function kind() internal pure override returns (uint256) {
        return 0;
    }

    function testFuzz_face(uint256 seed) public {
        _fuzz(seed, 0, 0);
    }

    function test_debugSeed() public {
        _debug(322621612819779590251381551373374236973403760974110152441934620080);
    }

    /// One inflow, two faces: can it be credited on both?
    function test_oneInflowTwoFaces() public {
        uint256 x1Before = address(X1).balance;
        uint256 pmBefore = address(pm).balance;
        Step[] memory s = new Step[](12);
        s[0] = _pmStep(abi.encodeCall(m.sync, (FACE)), 0, 0);
        s[1] = _pmStep(abi.encodeCall(m.settle, ()), 1 ether, 1); // native value while the face is synced
        s[2] = _p(0);
        s[3] = Step(address(X1), 0, abi.encodeCall(Puppet.force, (address(pm), 1 ether)), 0); // forced inflow
        s[4] = _pmStep(abi.encodeCall(m.settle, ()), 0, 0); // credited on the face
        s[5] = _p(1);
        s[6] = _pmStep(abi.encodeCall(m.settle, ()), 0, 0); // a second settle: nothing synced, no value
        s[7] = _pmStep(abi.encodeCall(m.sync, (FACE)), 0, 0);
        s[8] = _pmStep(abi.encodeCall(m.settle, ()), 0, 0); // a re-sync sees no new inflow
        s[9] = _p(2);
        s[10] = _pmStep(abi.encodeCall(m.take, (FACE, address(X1), 1 ether)), 0, 0);
        s[11] = _p(3);
        assertTrue(X1.locked(s), "unlock");
        assertEq(bytes4(X1.lastErr()), IPoolManager.NonzeroNativeValue.selector);
        assertEq(pNative[0], 0);
        assertEq(pFace[0], 0);
        assertEq(pFace[1], 1 ether);
        assertEq(pNative[1], 0);
        assertEq(pFace[2], 1 ether);
        assertEq(pNative[2], 0);
        assertEq(pFace[3], 0);
        assertEq(address(X1).balance, x1Before);
        assertEq(address(pm).balance, pmBefore);
        console2.log("X1 native before/after", x1Before, address(X1).balance);
        console2.log("PM native before/after", pmBefore, address(pm).balance);
    }

    /// A fall of the face balance between sync and settle (a native take) and then a settle.
    function test_fallBetweenSyncAndSettle() public {
        uint256 x1Before = address(X1).balance;
        uint256 pmBefore = address(pm).balance;
        // (a) fall only: settle must revert, the swallowed error is the arithmetic panic
        Step[] memory s = new Step[](5);
        s[0] = _pmStep(abi.encodeCall(m.sync, (FACE)), 0, 0);
        s[1] = _pmStep(abi.encodeCall(m.take, (NATIVE, address(X1), 1 ether)), 0, 0);
        s[2] = _pmStep(abi.encodeCall(m.settle, ()), 0, 1);
        s[3] = _p(0);
        s[4] = Step(address(X1), 0, abi.encodeCall(Puppet.squareUp, (NATIVE, 1)), 0);
        assertTrue(X1.locked(s), "unlock a");
        assertEq(X1.lastErr(), abi.encodeWithSignature("Panic(uint256)", 0x11));
        assertEq(pNative[0], -1 ether);
        assertEq(pFace[0], 0);
        assertEq(address(X1).balance, x1Before);
        // (b) fall of 1 ether, then 3 ether pushed back through the face: credit is 2 ether, not 3
        s = new Step[](6);
        s[0] = _pmStep(abi.encodeCall(m.sync, (FACE)), 0, 0);
        s[1] = _pmStep(abi.encodeCall(m.take, (NATIVE, address(X1), 1 ether)), 0, 0);
        s[2] = Step(Currency.unwrap(FACE), 0, abi.encodeWithSignature("transfer(address,uint256)", address(pm), 3 ether), 0);
        s[3] = _pmStep(abi.encodeCall(m.settle, ()), 0, 0);
        s[4] = _p(1);
        s[5] = _pmStep(abi.encodeCall(m.mint, (address(X1), FACE.toId(), 2 ether)), 0, 0);
        Step[] memory t = new Step[](1);
        t[0] = Step(address(X1), 0, abi.encodeCall(Puppet.squareUp, (NATIVE, 1)), 0);
        assertTrue(X1.locked(_concat(s, t)), "unlock b");
        assertEq(pNative[1], -1 ether);
        assertEq(pFace[1], 2 ether);
        // X1 paid 3 (face) + 1 (native settle), received 1 (take) and 2 ether of face claims: net -1 ether
        assertEq(address(X1).balance + 3 ether, x1Before);
        assertEq(address(pm).balance, pmBefore + 3 ether);
        console2.log("X1 native before/after", x1Before, address(X1).balance);
        console2.log("PM native before/after", pmBefore, address(pm).balance);
    }
}

contract FaceUnit1e12Test is FaceArena {
    using TransientStateLibrary for IPoolManager;

    function kind() internal pure override returns (uint256) {
        return 1;
    }

    /// The manager gets an unowned buffer of 1000 face units so that a rounding skim shows up in the
    /// attacker's wealth instead of as a failed honest withdrawal. The attacker may end with at most
    /// (unit - 1) wei more per settle it attempted.
    function testFuzz_face(uint256 seed) public {
        _fuzz(seed, 1000 * u, u - 1);
    }

    /// Same fuzz with no buffer and no slack: fails if the rounding skim is reachable by the generator.
    function testFuzz_face_strict(uint256 seed) public {
        _fuzz(seed, 0, 0);
    }

    /// The rounding skim, spelled out. Each round: take r+1 wei of native so the face balance drops by
    /// one unit, sync the face, force the wei back, settle (credit: one face unit), take that unit.
    function test_roundingSkim() public {
        uint256 rounds = 50;
        uint256 x1Before = address(X1).balance;
        uint256 pmBefore = address(pm).balance;
        Pusher pusher = new Pusher();
        vm.deal(address(pusher), 0);
        Step[] memory s = new Step[](rounds * 6);
        for (uint256 j = 0; j < rounds; j++) {
            uint256 dip = (pmBefore - j * (u - 1)) % u + 1; // wei needed to cross one face unit downwards
            s[6 * j] = _pmStep(abi.encodeCall(m.take, (NATIVE, address(X1), dip)), 0, 0);
            s[6 * j + 1] = _pmStep(abi.encodeCall(m.sync, (FACE)), 0, 0);
            s[6 * j + 2] = Step(address(pusher), 1, abi.encodeCall(Pusher.push, (address(pm))), 0);
            s[6 * j + 3] = _pmStep(abi.encodeCall(m.settle, ()), 0, 0);
            s[6 * j + 4] = _pmStep(abi.encodeCall(m.take, (FACE, address(X1), 1)), 0, 0);
            s[6 * j + 5] = _pmStep(abi.encodeCall(m.settle, ()), dip, 0);
        }
        uint256 g0 = gasleft();
        bool ok = X1.locked(s);
        uint256 used = g0 - gasleft();
        assertTrue(ok, "unlock");
        console2.log("rounds", rounds);
        console2.log("X1 native before", x1Before);
        console2.log("X1 native after ", address(X1).balance);
        console2.log("PM native before", pmBefore);
        console2.log("PM native after ", address(pm).balance);
        console2.log("X1 gain wei", address(X1).balance - x1Before);
        console2.log("gas for the whole unlock", used);
        console2.log("gas per round", used / rounds);
        assertEq(address(X1).balance - x1Before, rounds * (u - 1));
        assertEq(pmBefore - address(pm).balance, rounds * (u - 1));
    }
}

/// A contract that forwards the value it is called with by naming the manager as SELFDESTRUCT beneficiary.
contract Pusher {
    function push(address to) external payable {
        selfdestruct(payable(to));
    }
}

contract FaceValueAttachedTest is FaceArena {
    using TransientStateLibrary for IPoolManager;

    function kind() internal pure override returns (uint256) {
        return 2;
    }

    function testFuzz_face(uint256 seed) public {
        _fuzz(seed, 0, 0);
    }

    /// Deposits through this face cannot reach the manager; a forced transfer can be credited on the
    /// face but can never be taken back out through it.
    function test_valueFace_paths() public {
        uint256 x1Before = address(X1).balance;
        uint256 pmBefore = address(pm).balance;
        // (a) the ordinary deposit route reverts: the manager has no receive function
        assertFalse(_one(X1, abi.encodeCall(Puppet.depositClaims, (FACE, 1 ether, 1))), "face deposit must fail");
        // (b) forced inflow credited on the face and kept as claims
        assertTrue(_one(X1, abi.encodeCall(Puppet.depositClaims, (FACE, 1 ether, 2))), "forced deposit");
        assertEq(pm.balanceOf(address(X1), FACE.toId()), 1 ether);
        // (c) taking through the face fails
        assertFalse(_one(X1, abi.encodeCall(Puppet.withdrawClaims, (FACE, 1 ether))), "face take must fail");
        // (d) the honest account's native funds are unaffected
        assertTrue(_one(H, abi.encodeCall(Puppet.withdrawClaims, (NATIVE, 3 ether))), "honest native withdrawal");
        console2.log("X1 native before/after", x1Before, address(X1).balance);
        console2.log("PM native before/after", pmBefore, address(pm).balance);
        assertEq(address(X1).balance + 1 ether, x1Before);
    }
}
