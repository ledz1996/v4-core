// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell settle-subtraction under A3, second method. Exhaustive enumeration of attacker call orderings
// inside one unlock, up to a stated length, against the real PoolManager. This file shares no code with
// Actor.sol, World.sol, Faces.sol or A3NativeFace.t.sol: it has its own driver, its own honest user, its own
// faces (the unit-equal face is the repository's src/test/NativeERC20.sol) and its own checks.
// Run WITHOUT --isolate and with the block gas limit disabled.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {BalanceDelta} from "../../src/types/BalanceDelta.sol";
import {ModifyLiquidityParams} from "../../src/types/PoolOperation.sol";
import {NativeERC20} from "../../src/test/NativeERC20.sol";
import {LegacyFaceCode} from "./LegacyFaceCode.sol";

interface IFaceLike {
    function transfer(address to, uint256 amount) external payable returns (bool);
    function balanceOf(address a) external view returns (uint256);
}

/// truncating face: one face unit is `unit` wei
contract TruncFace is Test {
    uint256 immutable unit;

    constructor(uint256 u) {
        unit = u;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / unit;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        uint256 w = amount * unit;
        address from = msg.sender;
        require(from.balance >= w);
        vm.deal(from, from.balance - w);
        vm.deal(to, to.balance + w);
        return true;
    }
}

/// face that wants the amount attached and forwards it in a 5,000 gas call that runs the recipient
/// (Polygon 0x1010 as the established-l1 unit reports it)
contract AttachFace {
    function balanceOf(address a) external view returns (uint256) {
        return a.balance;
    }

    function transfer(address to, uint256 amount) external payable returns (bool) {
        if (msg.value != amount) return false;
        require(to != address(this));
        (bool ok,) = to.call{value: amount, gas: 5000}("");
        require(ok);
        return true;
    }
}

contract Boom {
    constructor(address payable to) payable {
        selfdestruct(to);
    }
}

/// honest user: one position in the native/X pool, claims of id 0, and claims of the face id when the face accepts deposits
contract Hon {
    PoolManager immutable m;
    MockERC20 immutable x;
    address immutable face;
    bool immutable faceOk;
    uint256 immutable c0;
    uint256 immutable cf;
    uint8 mode;
    PoolKey key;

    constructor(PoolManager _m, MockERC20 _x, address _face, bool _faceOk, uint256 _c0, uint256 _cf) payable {
        m = _m;
        x = _x;
        face = _face;
        faceOk = _faceOk;
        c0 = _c0;
        cf = _cf;
        key = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(_x)), 3000, 60, IHooks(address(0)));
    }

    receive() external payable {}

    function deposit() external {
        mode = 1;
        m.unlock("");
    }

    function withdraw() external {
        mode = 2;
        m.unlock("");
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(m));
        if (mode == 1) {
            (BalanceDelta d,) = m.modifyLiquidity(key, ModifyLiquidityParams(-60, 60, 50 ether, 0), "");
            m.settle{value: uint256(uint128(-d.amount0()))}();
            m.sync(Currency.wrap(address(x)));
            x.transfer(address(m), uint256(uint128(-d.amount1())));
            m.settle();
            m.settle{value: c0}();
            m.mint(address(this), 0, c0);
            if (faceOk) {
                m.sync(Currency.wrap(face));
                IFaceLike(face).transfer(address(m), cf);
                m.settle();
                m.mint(address(this), uint256(uint160(face)), cf);
            }
        } else {
            (BalanceDelta d,) = m.modifyLiquidity(key, ModifyLiquidityParams(-60, 60, -50 ether, 0), "");
            m.take(Currency.wrap(address(0)), address(this), uint256(uint128(d.amount0())));
            m.take(Currency.wrap(address(x)), address(this), uint256(uint128(d.amount1())));
            m.burn(address(this), 0, c0);
            m.take(Currency.wrap(address(0)), address(this), c0);
            if (faceOk) {
                m.burn(address(this), uint256(uint160(face)), cf);
                m.take(Currency.wrap(face), address(this), cf);
            }
        }
        return "";
    }
}

/// attacker: runs one byte string of steps inside one unlock, each step a raw call whose failure is ignored,
/// then closes its deltas: takes or mints what it is owed, pays what it owes.
contract Drv {
    PoolManager immutable m;
    address immutable face;
    uint256 immutable unit;
    bool immutable faceAttach; // the face wants msg.value == amount
    bool immutable allowForce; // may the attacker force native in with a selfdestruct

    constructor(PoolManager _m, address _face, uint256 _unit, bool _attach, bool _force) payable {
        m = _m;
        face = _face;
        unit = _unit;
        faceAttach = _attach;
        allowForce = _force;
    }

    receive() external payable {}

    function go(bytes calldata seq) external returns (bool ok) {
        (ok,) = address(m).call(abi.encodeWithSelector(IPoolManager.unlock.selector, seq));
    }

    function delta(address c) public view returns (int256) {
        return int256(uint256(m.exttload(keccak256(abi.encode(address(this), c)))));
    }

    function unlockCallback(bytes calldata seq) external returns (bytes memory) {
        require(msg.sender == address(m));
        for (uint256 i = 0; i < seq.length; i++) {
            _step(uint8(seq[i]));
        }
        _close(address(0));
        _close(face);
        return "";
    }

    function _mc(bytes memory data, uint256 value) internal returns (bool ok) {
        (ok,) = address(m).call{value: value}(data);
    }

    function _faceIn(uint256 units) internal returns (bool ok) {
        bytes memory r;
        (ok, r) = face.call{value: faceAttach ? units : 0}(abi.encodeWithSelector(IFaceLike.transfer.selector, address(m), units));
        ok = ok && (r.length == 0 || abi.decode(r, (bool)));
    }

    // amounts: u is one face unit in wei. With u = 1 the "residue" amounts collapse to small whole amounts.
    function _step(uint8 b) internal {
        uint256 u = unit;
        uint256 res = u > 1 ? u - 1 : 3; // an amount just below one face unit
        address self = address(this);
        uint256 fid = uint256(uint160(face));
        if (b == 0) _mc(abi.encodeWithSelector(IPoolManager.sync.selector, face), 0);
        else if (b == 1) _mc(abi.encodeWithSelector(IPoolManager.sync.selector, address(0)), 0);
        else if (b == 2) _mc(abi.encodeWithSelector(IPoolManager.settle.selector), 0);
        else if (b == 3) _mc(abi.encodeWithSelector(IPoolManager.settle.selector), 2 * u + res);
        else if (b == 4) _mc(abi.encodeWithSelector(IPoolManager.settle.selector), res);
        else if (b == 5) _faceIn(2);
        else if (b == 6) _mc(abi.encodeWithSelector(IPoolManager.take.selector, address(0), self, 1), 0);
        else if (b == 7) _mc(abi.encodeWithSelector(IPoolManager.take.selector, address(0), self, 2 * u + res), 0);
        else if (b == 8) _mc(abi.encodeWithSelector(IPoolManager.take.selector, face, self, 1), 0);
        else if (b == 9) _mc(abi.encodeWithSelector(IPoolManager.mint.selector, self, 0, u + 1), 0);
        else if (b == 10) _mc(abi.encodeWithSelector(IPoolManager.mint.selector, self, fid, 1), 0);
        else if (b == 11) _mc(abi.encodeWithSelector(IPoolManager.burn.selector, self, 0, u + 1), 0);
        else if (b == 12) _mc(abi.encodeWithSelector(IPoolManager.burn.selector, self, fid, 1), 0);
        else if (b == 13) { if (allowForce) new Boom{value: 1}(payable(address(m))); }
        else if (b == 14) { if (allowForce) new Boom{value: res}(payable(address(m))); }
        else if (b == 15) _mc(abi.encodeWithSelector(IPoolManager.settleFor.selector, self), 1);
    }

    function _close(address c) internal {
        int256 d = delta(c);
        uint256 id = uint256(uint160(c));
        if (d > 0) {
            if (!_mc(abi.encodeWithSelector(IPoolManager.take.selector, c, address(this), uint256(d)), 0)) {
                m.mint(address(this), id, uint256(d));
            }
        } else if (d < 0) {
            uint256 owe = uint256(-d);
            if (c == address(0)) {
                m.sync(Currency.wrap(address(0)));
                m.settle{value: owe}();
            } else if (m.balanceOf(address(this), id) >= owe) {
                m.burn(address(this), id, owe);
            } else {
                m.sync(Currency.wrap(c));
                require(_faceIn(owe), "cannot pay the face debt");
                m.settle();
            }
        }
    }
}

abstract contract A3EnumBase is Test {
    uint256 constant NSYM = 16;
    PoolManager m;
    MockERC20 x;
    address face;
    Hon hon;
    Drv drv;
    uint256 attStart;
    uint256 honEndNative; // honest wallet after a full withdrawal in the untouched world
    uint256 honEndX;

    struct Res {
        uint256 completed;
        uint256 reverted;
        uint256 gainers;
        uint256 maxGain;
        bytes best;
        uint256 honestShort;
        uint256 maxLoss;
    }

    function _unit() internal pure virtual returns (uint256);
    function _mkFace() internal virtual returns (address);
    function _faceOk() internal pure virtual returns (bool);
    function _attach() internal pure virtual returns (bool);
    function _force() internal pure virtual returns (bool) {
        return true;
    }

    function setUp() public {
        m = new PoolManager(address(this));
        x = new MockERC20("X", "X", 18);
        face = _mkFace();
        uint256 u = _unit();
        hon = new Hon{value: 100 ether}(m, x, face, _faceOk(), 3 ether + (u > 1 ? u / 3 : 0), 2 ether / u);
        x.mint(address(hon), 100 ether);
        drv = new Drv{value: 100 ether}(m, face, u, _attach(), _force());
        m.initialize(PoolKey(Currency.wrap(address(0)), Currency.wrap(address(x)), 3000, 60, IHooks(address(0))), 79228162514264337593543950336);
        hon.deposit();
        attStart = _val(address(drv));
        uint256 snap = vm.snapshotState();
        hon.withdraw();
        uint256 n = address(hon).balance;
        uint256 xx = x.balanceOf(address(hon));
        vm.revertToStateAndDelete(snap); // this also rolls back the test contract's storage, so store afterwards
        honEndNative = n;
        honEndX = xx;
    }

    function _val(address who) internal view returns (uint256) {
        return who.balance + m.balanceOf(who, 0) + m.balanceOf(who, uint256(uint160(face))) * _unit();
    }

    /// all sequences of length len that start with the given prefix
    function chunk(bytes memory pre, uint256 len) external returns (Res memory r) {
        require(msg.sender == address(this));
        bytes memory seq = new bytes(len);
        for (uint256 i = 0; i < pre.length; i++) {
            seq[i] = pre[i];
        }
        uint256 n = NSYM ** (len - pre.length);
        for (uint256 k = 0; k < n; k++) {
            uint256 t = k;
            for (uint256 i = pre.length; i < len; i++) {
                seq[i] = bytes1(uint8(t % NSYM));
                t /= NSYM;
            }
            _one(seq, r);
        }
    }

    function _one(bytes memory seq, Res memory r) internal {
        uint256 snap = vm.snapshotState();
        m.sync(Currency.wrap(address(0))); // start every sequence with no synced currency
        bool ok = drv.go(seq);
        if (!ok) {
            r.reverted++;
        } else {
            r.completed++;
            require(drv.delta(address(0)) == 0 && drv.delta(face) == 0, "delta left");
            uint256 v = _val(address(drv));
            uint256 gain = v > attStart ? v - attStart : 0;
            if (attStart > v && attStart - v > r.maxLoss) r.maxLoss = attStart - v;
            if (gain > 0) {
                r.gainers++;
                if (gain > r.maxGain) {
                    r.maxGain = gain;
                    r.best = abi.encodePacked(seq);
                }
            }
            // the honest user takes everything it is owed
            (bool w,) = address(hon).call(abi.encodeWithSelector(Hon.withdraw.selector));
            if (!w) {
                r.honestShort++;
                require(gain > 0, "FREEZE: honest withdrawal reverted although the attacker gained nothing");
            } else {
                require(address(hon).balance == honEndNative, "honest native differs from the untouched world");
                require(x.balanceOf(address(hon)) == honEndX, "honest X differs from the untouched world");
            }
        }
        vm.revertToStateAndDelete(snap);
    }

    function _first(uint8 a, uint256 len) internal returns (Res memory tot) {
        // ENUM_PREFIX fixes one more leading symbol, so that a longer length can be split over several forge runs
        // (forge slows down when one test function holds many snapshots)
        int256 p = vm.envOr("ENUM_PREFIX", int256(-1));
        for (uint8 b = 0; b < NSYM; b++) {
            Res memory r = this.chunk(p >= 0 ? abi.encodePacked(uint8(uint256(p)), a, b) : abi.encodePacked(a, b), len);
            tot.completed += r.completed;
            tot.reverted += r.reverted;
            tot.gainers += r.gainers;
            tot.honestShort += r.honestShort;
            if (r.maxLoss > tot.maxLoss) tot.maxLoss = r.maxLoss;
            if (r.maxGain > tot.maxGain) {
                tot.maxGain = r.maxGain;
                tot.best = r.best;
            }
        }
        emit log_named_uint("sequences whose unlock completed", tot.completed);
        emit log_named_uint("sequences whose unlock reverted", tot.reverted);
        emit log_named_uint("sequences in which the attacker ended with more native value", tot.gainers);
        emit log_named_uint("largest attacker gain (wei)", tot.maxGain);
        emit log_named_bytes("sequence with the largest gain", tot.best);
        emit log_named_uint("largest attacker loss (wei)", tot.maxLoss);
        emit log_named_uint("sequences after which the honest full withdrawal reverted", tot.honestShort);
        _judge(tot, len);
    }

    function _judge(Res memory tot, uint256 len) internal virtual {
        len;
        assertEq(tot.maxGain, 0, "attacker gained");
        assertEq(tot.honestShort, 0, "honest user could not withdraw");
    }

    function _len() internal view returns (uint256) {
        return vm.envOr("ENUM_LEN", uint256(4));
    }

    function test_enum_00() public { _first(0, _len()); }
    function test_enum_01() public { _first(1, _len()); }
    function test_enum_02() public { _first(2, _len()); }
    function test_enum_03() public { _first(3, _len()); }
    function test_enum_04() public { _first(4, _len()); }
    function test_enum_05() public { _first(5, _len()); }
    function test_enum_06() public { _first(6, _len()); }
    function test_enum_07() public { _first(7, _len()); }
    function test_enum_08() public { _first(8, _len()); }
    function test_enum_09() public { _first(9, _len()); }
    function test_enum_10() public { _first(10, _len()); }
    function test_enum_11() public { _first(11, _len()); }
    function test_enum_12() public { _first(12, _len()); }
    function test_enum_13() public { _first(13, _len()); }
    function test_enum_14() public { _first(14, _len()); }
    function test_enum_15() public { _first(15, _len()); }
}

/// unit-equal face that needs no value: the repository's own test double
contract A3EnumSameUnit is A3EnumBase {
    function _unit() internal pure override returns (uint256) { return 1; }
    function _mkFace() internal override returns (address) { return address(new NativeERC20()); }
    function _faceOk() internal pure override returns (bool) { return true; }
    function _attach() internal pure override returns (bool) { return false; }
}

/// truncating face, one unit = 1e12 wei, forced native sends possible
contract A3EnumTrunc is A3EnumBase {
    function _unit() internal pure override returns (uint256) { return 1e12; }
    function _mkFace() internal override returns (address) { return address(new TruncFace(1e12)); }
    function _faceOk() internal pure override returns (bool) { return true; }
    function _attach() internal pure override returns (bool) { return false; }

    function _judge(Res memory tot, uint256 len) internal override {
        // recorded, bounded: at most one face unit per sync/settle pair, so at most len/2 units
        assertLe(tot.maxGain, (len / 2 + 1) * 1e12, "gain above one face unit per sync and settle pair");
    }
}

/// truncating face, forced native sends not possible
contract A3EnumTruncNoForce is A3EnumBase {
    function _unit() internal pure override returns (uint256) { return 1e12; }
    function _mkFace() internal override returns (address) { return address(new TruncFace(1e12)); }
    function _faceOk() internal pure override returns (bool) { return true; }
    function _attach() internal pure override returns (bool) { return false; }
    function _force() internal pure override returns (bool) { return false; }
}

/// face whose transfer needs the amount attached as value
contract A3EnumAttach is A3EnumBase {
    function _unit() internal pure override returns (uint256) { return 1; }
    function _mkFace() internal override returns (address) { return address(new AttachFace()); }
    function _faceOk() internal pure override returns (bool) { return false; }
    function _attach() internal pure override returns (bool) { return true; }
}

/// the deployed LegacyERC20ETH bytecode of OP Mainnet and Zora: mirrors the native balance, every transfer reverts
contract A3EnumLegacy is A3EnumBase {
    function _unit() internal pure override returns (uint256) { return 1; }
    function _mkFace() internal override returns (address f) {
        f = address(0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000);
        vm.etch(f, LegacyFaceCode.CODE);
    }
    function _faceOk() internal pure override returns (bool) { return false; }
    function _attach() internal pure override returns (bool) { return false; }
}
