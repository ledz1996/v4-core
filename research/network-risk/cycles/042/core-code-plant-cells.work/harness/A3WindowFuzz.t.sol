// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell settle-subtraction under A3, second method, part two: fuzzed amounts and orders inside one
// window between sync(face) and settle, against the real PoolManager. Uses the faces and the honest user of
// A3Enum.t.sol and its own window driver. Shares no code with Actor.sol, World.sol, Faces.sol or A3NativeFace.t.sol.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {NativeERC20} from "../../src/test/NativeERC20.sol";
import {TruncFace, Hon, Boom, IFaceLike} from "./A3Enum.t.sol";

struct Win {
    uint256 pre; // native settle with this value before the window (the attacker's own residue)
    uint256 faceIn; // face units transferred to the manager inside the window
    uint256 force; // wei forced in inside the window
    uint256 natTake; // wei taken through address(0) inside the window
    uint256 faceTake; // face units taken through the face inside the window
    uint8 order; // permutation of the four moves
}

contract WinDrv {
    PoolManager immutable m;
    address immutable face;
    bool public settleReverted;
    uint256 public credited;

    constructor(PoolManager _m, address _face) payable {
        m = _m;
        face = _face;
    }

    receive() external payable {}

    function go(Win calldata w) external returns (bool ok) {
        settleReverted = false;
        credited = 0;
        (ok,) = address(m).call(abi.encodeWithSelector(IPoolManager.unlock.selector, abi.encode(w)));
    }

    function delta(address c) public view returns (int256) {
        return int256(uint256(m.exttload(keccak256(abi.encode(address(this), c)))));
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(m));
        Win memory w = abi.decode(data, (Win));
        if (w.pre > 0) m.settle{value: w.pre}();
        m.sync(Currency.wrap(face));
        uint256 base = uint256(w.order % 24) * 4;
        for (uint256 i = 0; i < 4; i++) {
            uint8 k = uint8(PERMS[base + i]);
            if (k == 0 && w.faceIn > 0) IFaceLike(face).transfer(address(m), w.faceIn);
            if (k == 1 && w.force > 0) new Boom{value: w.force}(payable(address(m)));
            if (k == 2 && w.natTake > 0) m.take(Currency.wrap(address(0)), address(this), w.natTake);
            if (k == 3 && w.faceTake > 0) m.take(Currency.wrap(face), address(this), w.faceTake);
        }
        (bool sok, bytes memory sret) = address(m).call(abi.encodeWithSelector(IPoolManager.settle.selector));
        if (sok) {
            credited = abi.decode(sret, (uint256));
        } else {
            settleReverted = true;
            m.sync(Currency.wrap(address(0)));
        }
        _close(address(0));
        _close(face);
        return "";
    }

    function _close(address c) internal {
        int256 d = delta(c);
        if (d > 0) {
            m.take(Currency.wrap(c), address(this), uint256(d));
        } else if (d < 0) {
            if (c == address(0)) {
                m.sync(Currency.wrap(address(0)));
                m.settle{value: uint256(-d)}();
            } else {
                m.sync(Currency.wrap(c));
                IFaceLike(face).transfer(address(m), uint256(-d));
                m.settle();
            }
        }
    }

    // the 24 orders of the four moves, four bytes each
    bytes constant PERMS = hex"000102030001030200020103000203010003010200030201010002030100030201020003010203000103000201030200020001030200030102010003020103000203000102030100030001020300020103010002030102000302000103020100";
}

abstract contract A3WindowBase is Test {
    PoolManager m;
    MockERC20 x;
    address face;
    Hon hon;
    WinDrv drv;

    function _unit() internal pure virtual returns (uint256);
    function _mkFace() internal virtual returns (address);

    function setUp() public {
        m = new PoolManager(address(this));
        x = new MockERC20("X", "X", 18);
        face = _mkFace();
        uint256 u = _unit();
        hon = new Hon{value: 100 ether}(m, x, face, true, 3 ether + (u > 1 ? u / 3 : 0), 2 ether / u);
        x.mint(address(hon), 100 ether);
        drv = new WinDrv{value: 1000 ether}(m, face);
        m.initialize(PoolKey(Currency.wrap(address(0)), Currency.wrap(address(x)), 3000, 60, IHooks(address(0))), 79228162514264337593543950336);
        hon.deposit();
    }

    /// attacker value = wallet only: the driver takes every credit and pays every debt before unlock returns
    function testFuzz_window(uint256 pre, uint256 faceIn, uint256 force, uint256 natTake, uint256 faceTake, uint8 order) public {
        uint256 u = _unit();
        Win memory w;
        w.pre = bound(pre, 0, 3 * u + 7);
        w.faceIn = bound(faceIn, 0, 5);
        w.force = bound(force, 0, 3 * u + 7);
        w.natTake = bound(natTake, 0, 3 * u + 7);
        w.faceTake = bound(faceTake, 0, 5);
        w.order = order;
        uint256 before = address(drv).balance;
        uint256 mgrBefore = address(m).balance;
        uint256 r = (mgrBefore + w.pre) % u; // residue below one face unit when the face is synced
        uint256 snap = vm.snapshotState();
        bool ok = drv.go(w);
        if (!ok) {
            vm.revertToStateAndDelete(snap); // a reverted unlock changes nothing on a chain; undo the vm.deal moves
            return;
        }
        uint256 afterBal = address(drv).balance;
        assertEq(drv.delta(address(0)), 0);
        assertEq(drv.delta(face), 0);
        // native is conserved between the attacker and the manager
        assertEq(afterBal + address(m).balance, before + mgrBefore, "native not conserved");
        if (afterBal > before) {
            uint256 gain = afterBal - before;
            assertLe(gain, r, "gain above the residue that sat below one face unit");
            assertLt(gain, u, "gain of a whole face unit or more");
            assertGt(w.force, 0, "gain without a forced native inflow");
            assertGt(u, 1, "gain with equal units");
        }
        if (drv.settleReverted()) {
            // line 360: the face balance at settle was below the synced balance
            assertTrue(w.natTake > 0 || w.faceTake > 0, "settle reverted although nothing left the manager");
        }
    }
}

contract A3WindowSameUnit is A3WindowBase {
    function _unit() internal pure override returns (uint256) { return 1; }
    function _mkFace() internal override returns (address) { return address(new NativeERC20()); }
}

contract A3WindowTrunc is A3WindowBase {
    function _unit() internal pure override returns (uint256) { return 1e12; }
    function _mkFace() internal override returns (address) { return address(new TruncFace(1e12)); }
}
