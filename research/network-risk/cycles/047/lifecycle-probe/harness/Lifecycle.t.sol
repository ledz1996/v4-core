// SPDX-License-Identifier: UNLICENSED
// cycle 047 / lifecycle-probe, Part A (rebuilt): failure and rollback battery around the PoolManager.
// The PoolManager artifact is chosen with env PM_ARTIFACT (default: the unmodified PoolManager.sol:PoolManager).
// In the mutant tree the same file runs against PoolManagerM1a / M1b / M2 / M3.
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {PoolId} from "../src/types/PoolId.sol";
import {ModifyLiquidityParams, SwapParams} from "../src/types/PoolOperation.sol";

// failure modes
// 0 none, 1 REVERT("x"), 2 INVALID, 3 burn all gas, 4 revert-data bomb (300000 bytes),
// 5 success with return-data bomb, 6 SSTORE (fails only inside a static context),
// 7 token transfer returns false, 8 token transfer returns nothing,
// 9 hook returns a wrong selector, 10 hook returns 31 bytes,
// 11 the callee uses up all but about 200 gas and then returns successfully (the PoolManager is left with only
//    what the engine kept back from the call); for CbFailer the same is mode 12
library F {
    function eat() internal view {
        assembly { for {} gt(gas(), 200) {} {} }
    }

    function fail(uint8 m) internal {
        if (m == 1) revert("x");
        if (m == 2) assembly { invalid() }
        if (m == 3) assembly { for {} 1 {} { mstore(0, gas()) } }
        if (m == 4) assembly { revert(0, 300000) }
        if (m == 6) assembly { sstore(0xdead, gas()) }
    }
}

struct Ctx {
    address self;
    address other;
    address recv;
    Currency t0;
    PoolKey hk; // hooked pool t0/t1
    PoolKey pk; // hookless native/t0
    PoolKey ik; // not yet initialized hooked pool
}

interface ISquare {
    function squareAll() external;
}

contract FToken {
    mapping(address => uint256) public bal; // slot 0
    uint8 public tMode; // transfer mode, applies only to transfers sent by pm
    uint8 public bMode; // balanceOf mode, applies only to balanceOf(pm)
    address public pm;

    function setPm(address p) external { pm = p; }
    function setModes(uint8 t, uint8 b) external { tMode = t; bMode = b; }
    function mint(address to, uint256 a) external { bal[to] += a; }

    function bals(address[] calldata a) external view returns (uint256[] memory r) {
        r = new uint256[](a.length);
        for (uint256 i; i < a.length; i++) r[i] = bal[a[i]];
    }

    // not view on purpose: mode 6 writes storage, which must fail because the PoolManager uses STATICCALL
    function balanceOf(address a) external returns (uint256) {
        uint256 b = bal[a];
        if (a == pm && bMode != 0) {
            F.fail(bMode);
            // honest first word followed by junk
            if (bMode == 5) assembly { mstore(0, b) return(0, 300000) }
            if (bMode == 11) F.eat();
        }
        return b;
    }

    function transfer(address to, uint256 amt) external returns (bool) {
        bal[msg.sender] -= amt;
        bal[to] += amt;
        if (msg.sender == pm && tMode != 0) {
            F.fail(tMode);
            if (tMode == 5) assembly { mstore(0, 1) return(0, 300000) }
            if (tMode == 7) return false;
            if (tMode == 8) assembly { return(0, 0) }
            if (tMode == 11) F.eat();
        }
        return true;
    }
}

library Ops {
    uint8 constant N = 22;

    function data(uint8 op, Ctx memory c) internal pure returns (bytes memory d, uint256 value) {
        uint256 id0 = uint256(uint160(Currency.unwrap(c.t0)));
        Currency nat = Currency.wrap(address(0));
        if (op == 0) d = abi.encodeCall(IPoolManager.sync, (c.t0));
        else if (op == 1) d = abi.encodeCall(IPoolManager.settle, ());
        else if (op == 2) { d = abi.encodeCall(IPoolManager.settle, ()); value = 10; }
        else if (op == 3) { d = abi.encodeCall(IPoolManager.settleFor, (c.other)); value = 10; }
        else if (op == 4) d = abi.encodeCall(IPoolManager.take, (c.t0, c.self, 10));
        else if (op == 5) d = abi.encodeCall(IPoolManager.take, (nat, c.recv, 10));
        else if (op == 6) d = abi.encodeCall(IPoolManager.clear, (nat, 10));
        else if (op == 7) d = abi.encodeCall(IPoolManager.mint, (c.self, id0, 10));
        else if (op == 8) d = abi.encodeCall(IPoolManager.burn, (c.self, id0, 10));
        else if (op == 9) d = abi.encodeCall(IPoolManager.swap, (c.hk, SwapParams(true, -1000, 4295128740), ""));
        else if (op == 10) d = abi.encodeCall(IPoolManager.swap, (c.pk, SwapParams(false, -1000, 1461446703485210103287273052203988822378723970341), ""));
        else if (op == 11) d = abi.encodeCall(IPoolManager.modifyLiquidity, (c.hk, ModifyLiquidityParams(-600, 600, 1e9, 0), ""));
        else if (op == 12) d = abi.encodeCall(IPoolManager.modifyLiquidity, (c.hk, ModifyLiquidityParams(-600, 600, -1e9, 0), ""));
        else if (op == 13) d = abi.encodeCall(IPoolManager.donate, (c.hk, 100, 100, ""));
        else if (op == 14) d = abi.encodeCall(IPoolManager.unlock, (""));
        else if (op == 15) d = abi.encodeCall(IPoolManager.initialize, (c.ik, 79228162514264337593543950336));
        else if (op == 16) d = abi.encodeCall(IPoolManager.take, (c.t0, c.self, 0));
        else if (op == 17) d = abi.encodeCall(IPoolManager.settle, ());
        else if (op == 18) d = abi.encodeCall(IPoolManager.mint, (c.self, id0, 0));
        else if (op == 19) d = abi.encodeCall(IPoolManager.burn, (c.other, id0, 10));
        else if (op == 20) d = abi.encodeCall(IPoolManager.settleFor, (c.other));
        else d = abi.encodeCall(IPoolManager.clear, (nat, 11)); // open delta is 10: must be refused
    }

    function isPoolOp(uint8 op) internal pure returns (bool) {
        return op >= 9 && op <= 13;
    }

    // ops that the PoolManager refuses whatever the gas
    function never(uint8 op) internal pure returns (bool) {
        return op == 14 || op == 21;
    }

    // ops after which the caller (or `other`) holds a nonzero delta
    function leavesDelta(uint8 op) internal pure returns (bool) {
        return !(op == 0 || op == 6 || op == 14 || op == 15 || op == 16 || op == 17 || op == 18);
    }
}

abstract contract Actor {
    IPoolManager public pm;
    FToken public t0;
    FToken public t1;

    // steps that make `op` meaningful for the caller at the current state
    function _prelude(uint8 op) internal {
        Currency c0 = Currency.wrap(address(t0));
        if (op == 1 || op == 20) { pm.sync(c0); t0.transfer(address(pm), 10); }
        if (op == 2 || op == 3) pm.sync(Currency.wrap(address(0)));
        if (op == 6 || op == 21) { _sq(Currency.wrap(address(0))); pm.sync(Currency.wrap(address(0))); pm.settle{value: 10}(); }
        if (op == 17) pm.sync(c0);
    }

    function _sq(Currency c) internal {
        int256 d = int256(uint256(pm.exttload(keccak256(abi.encode(address(this), c)))));
        if (d > 0) {
            pm.take(c, address(this), uint256(d));
        } else if (d < 0) {
            pm.sync(c);
            if (Currency.unwrap(c) == address(0)) {
                pm.settle{value: uint256(-d)}();
            } else {
                FToken(Currency.unwrap(c)).transfer(address(pm), uint256(-d));
                pm.settle();
            }
        }
    }

    function _squareSelf() internal {
        _sq(Currency.wrap(address(0)));
        _sq(Currency.wrap(address(t0)));
        _sq(Currency.wrap(address(t1)));
    }
}

/// does `op` in its own frame and then fails in `mode`
contract Sub is Actor {
    constructor(IPoolManager p, FToken a, FToken b) { pm = p; t0 = a; t1 = b; }
    receive() external payable {}

    function run(uint8 op, uint8 mode, Ctx calldata c) external payable {
        _prelude(op);
        (bytes memory d, uint256 v) = Ops.data(op, c);
        (bool ok, bytes memory r) = address(pm).call{value: v}(d);
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        F.fail(mode);
        if (mode != 0) revert("unreached");
    }

    function squareAll() external { _squareSelf(); }
    function approveClaims(address sp, uint256 id) external { pm.approve(sp, id, type(uint256).max); }
}

contract Recv {
    uint8 public mode;
    uint8 public action; // 1: reenter take(t0), 2: reenter mint, only when this frame is going to fail
    IPoolManager pm;
    address t0;
    function set(IPoolManager p, address t, uint8 m, uint8 a) external { pm = p; t0 = t; mode = m; action = a; }
    receive() external payable {
        uint8 m = mode;
        if (m == 0) return;
        if (m >= 1 && m <= 4) {
            if (action == 1) pm.take(Currency.wrap(t0), address(this), 5);
            if (action == 2) pm.mint(address(this), uint256(uint160(t0)), 5);
        }
        F.fail(m);
        if (m == 5) assembly { return(0, 300000) }
        if (m == 11) F.eat();
    }
}

contract Hook {
    uint8 public mode;
    uint8 public action; // 1 take, 2 mint, 3 sync(t0), only when this frame is going to fail
    bytes4 public target;
    IPoolManager pm;
    address t0;
    function set(IPoolManager p, address t, bytes4 tg, uint8 m, uint8 a) external { pm = p; t0 = t; target = tg; mode = m; action = a; }
    fallback() external payable {
        bytes4 sel = msg.sig;
        uint8 m = mode;
        if (sel == target && m != 0) {
            if (m >= 1 && m <= 4) {
                if (action == 1) pm.take(Currency.wrap(t0), address(this), 5);
                if (action == 2) pm.mint(address(this), uint256(uint160(t0)), 5);
                if (action == 3) pm.sync(Currency.wrap(t0));
            }
            F.fail(m);
            if (m == 5) assembly { mstore(0, sel) return(0, 300000) }
            if (m == 9) assembly { mstore(0, not(sel)) mstore(32, 0) mstore(64, 0) return(0, 96) }
            if (m == 10) assembly { mstore(0, sel) return(0, 31) }
            if (m == 11) F.eat();
        }
        assembly {
            mstore(0, sel)
            mstore(32, 0)
            mstore(64, 0)
            return(0, 96)
        }
    }
}

/// unlock caller whose callback does `op` and then ends in `mode`
/// mode 0: return "" without squaring; 10: square and return ""; 11: square and return non-empty bytes;
/// 12: square, use up all but about 60 gas, return "";
/// 1..5: fail as in F
contract CbFailer is Actor {
    constructor(IPoolManager p, FToken a, FToken b) { pm = p; t0 = a; t1 = b; }
    receive() external payable {}
    function go(bytes calldata d) external payable returns (bytes memory) { return pm.unlock(d); }
    function approveClaims(address sp, uint256 id) external { pm.approve(sp, id, type(uint256).max); }

    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        require(msg.sender == address(pm));
        (uint8 op, uint8 mode, bool strict, Ctx memory c) = abi.decode(d, (uint8, uint8, bool, Ctx));
        _prelude(op);
        (bytes memory cd, uint256 v) = Ops.data(op, c);
        (bool ok,) = address(pm).call{value: v}(cd);
        if (strict && !ok && !Ops.never(op)) revert("op failed in callback");
        if (mode == 10 || mode == 11 || mode == 12) {
            if (op == 3 || op == 20) ISquare(c.other).squareAll();
            _squareSelf();
        }
        // use up all but about 60 gas, then return abi-encoded empty bytes directly
        if (mode == 12) assembly { for {} gt(gas(), 60) {} {} mstore(0, 0x20) mstore(0x20, 0) return(0, 0x40) }
        F.fail(mode);
        if (mode == 5) assembly { return(0, 300000) }
        if (mode == 11) return hex"01";
        return "";
    }
}

contract Canary {
    uint256 public x;
    function writeAndRevert(uint256 v) external { x = v; if (v != 0) revert("c"); }
}

contract LifecycleTest is Test, Actor {
    Sub sub;
    Recv recv;
    Hook hook;
    CbFailer cbf;
    PoolKey hk;
    PoolKey pk;
    PoolKey ik;
    int24 ikNonce;
    Currency constant NATIVE = Currency.wrap(address(0));

    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    uint256 constant POOLS_SLOT = 6;

    uint256 constant COARSE = 61;
    uint256 constant WIN = 2500;
    uint256 constant AMPLE = 20_000_000;

    error Res(bool ok, uint256 aux);

    bytes32[] tSlots; // transient slots in the snapshot
    bytes32[] sSlots; // PoolManager storage slots in the snapshot
    mapping(bytes32 => bool) known;
    address[] who; // balance holders in the snapshot (last one is the PoolManager)
    bool learning;
    uint8 _phase;
    bytes _job;
    bool _opOk;

    modifier onlySelf() {
        require(msg.sender == address(this), "self");
        _;
    }

    receive() external payable {}

    function squareAll() external { _squareSelf(); }

    // ---------------------------------------------------------------- setup
    function setUp() public {
        string memory art = vm.envOr("PM_ARTIFACT", string("PoolManager.sol:PoolManager"));
        pm = IPoolManager(deployCode(art, abi.encode(address(this))));
        FToken a = new FToken();
        FToken b = new FToken();
        (t0, t1) = address(a) < address(b) ? (a, b) : (b, a);
        t0.setPm(address(pm));
        t1.setPm(address(pm));
        sub = new Sub(pm, t0, t1);
        recv = new Recv();
        cbf = new CbFailer(pm, t0, t1);
        // all ten callback flags, no return-delta flags
        uint160 flags = 0x3FF0;
        address ha = address(uint160(0x4444000000000000000000000000000000000000) | flags);
        deployCodeTo("Lifecycle.t.sol:Hook", ha);
        hook = Hook(payable(ha));
        hk = PoolKey(Currency.wrap(address(t0)), Currency.wrap(address(t1)), 3000, 60, IHooks(ha));
        pk = PoolKey(NATIVE, Currency.wrap(address(t0)), 3000, 60, IHooks(address(0)));
        ik = PoolKey(Currency.wrap(address(t0)), Currency.wrap(address(t1)), 500, 1, IHooks(ha));
        ikNonce = 1;

        who.push(address(this));
        who.push(address(sub));
        who.push(ha);
        who.push(address(recv));
        who.push(address(cbf));
        who.push(address(pm));
        for (uint256 i; i < 5; i++) {
            t0.mint(who[i], 1e30);
            t1.mint(who[i], 1e30);
            vm.deal(who[i], 1e30);
        }
        tSlots.push(LOCK);
        tSlots.push(COUNT);
        tSlots.push(RES);
        tSlots.push(CUR);
        Currency[3] memory cs = [NATIVE, Currency.wrap(address(t0)), Currency.wrap(address(t1))];
        for (uint256 i; i < 5; i++) {
            for (uint256 j; j < 3; j++) tSlots.push(keccak256(abi.encode(who[i], cs[j])));
        }

        // everything below records every PoolManager storage write and adds the slot to the snapshot set
        learning = true;
        vm.record();
        pm.initialize(hk, 79228162514264337593543950336);
        pm.initialize(pk, 79228162514264337593543950336);
        uint256 id0 = uint256(uint160(address(t0)));
        pm.approve(address(sub), id0, type(uint256).max);
        pm.approve(address(cbf), id0, type(uint256).max);
        sub.approveClaims(address(this), id0);
        sub.approveClaims(address(cbf), id0);
        _learnWrites();
        _trackIk();

        // seed liquidity and claims (test), then run every op once successfully: direct, through Sub, through CbFailer
        _phase = 1;
        vm.record();
        pm.unlock("");
        _learnWrites();
        _phase = 0;
        // cbf: liquidity and claims first, then every op in a squared callback
        _cbReal(11, 10);
        _cbReal(7, 10);
        _cbReal(7, 10);
        for (uint8 op; op < Ops.N; op++) _cbReal(op, 10);
        // failing frames with reentrant actions touch the claim slots of hook and recv
        for (uint8 act = 1; act < 4; act++) {
            _runJob(abi.encodeCall(this.jobExt, (9, 5, 1, act, AMPLE)));
            if (act < 3) _runJob(abi.encodeCall(this.jobExt, (5, 2, 1, act, AMPLE)));
        }
        learning = false;
    }

    function _cbReal(uint8 op, uint8 mode) internal {
        vm.record();
        cbf.go(abi.encode(op, mode, true, _ctx(address(cbf), address(sub))));
        _learnWrites();
        _bumpIk();
    }

    function _ctx(address self, address other) internal view returns (Ctx memory c) {
        c = Ctx(self, other, address(recv), Currency.wrap(address(t0)), hk, pk, ik);
    }

    function _ikSlot() internal view returns (bytes32) {
        return keccak256(abi.encode(PoolId.unwrap(ik.toId()), POOLS_SLOT));
    }

    function _track(bytes32 s) internal {
        if (!known[s]) {
            known[s] = true;
            sSlots.push(s);
        }
    }

    function _trackIk() internal {
        _track(_ikSlot());
    }

    // a successful initialize consumes the key: move to a fresh one
    function _bumpIk() internal {
        if (pm.extsload(_ikSlot()) != 0) {
            ikNonce++;
            ik.tickSpacing = ikNonce;
            _trackIk();
        }
    }

    function _learnWrites() internal {
        (, bytes32[] memory w) = vm.accesses(address(pm));
        for (uint256 i; i < w.length; i++) _track(w[i]);
    }

    /// every PoolManager storage slot written since vm.record() must be in the snapshot set
    function _checkWrites() internal {
        (, bytes32[] memory w) = vm.accesses(address(pm));
        for (uint256 i; i < w.length; i++) {
            if (!known[w[i]]) {
                if (learning) _track(w[i]);
                else revert(string.concat("write to untracked PoolManager slot ", vm.toString(w[i])));
            }
        }
    }

    // ---------------------------------------------------------------- snapshot
    function _snap() internal view returns (bytes memory blob) {
        bytes32[] memory tv = pm.exttload(tSlots);
        bytes32[] memory sv = pm.extsload(sSlots);
        address[] memory ws = who;
        uint256[] memory b0 = t0.bals(ws);
        uint256[] memory b1 = t1.bals(ws);
        uint256[] memory nb = new uint256[](ws.length);
        for (uint256 i; i < ws.length; i++) nb[i] = ws[i].balance;
        uint256 nz;
        for (uint256 i = 4; i < tv.length; i++) {
            if (tv[i] != 0) nz++;
        }
        if (uint256(tv[1]) != nz) revert("COUNT differs from the number of nonzero deltas");
        blob = abi.encode(tv, sv, nb, b0, b1);
    }

    function _same(bytes memory a, bytes memory b, string memory tag) internal view {
        if (keccak256(a) == keccak256(b)) return;
        if (learning) return; // the slot set grows while learning (setUp only)
        if (a.length != b.length) revert(string.concat("ROLLBACK BROKEN (length) ", tag));
        for (uint256 i; i < a.length; i += 32) {
            bytes32 x;
            bytes32 y;
            assembly {
                x := mload(add(add(a, 32), i))
                y := mload(add(add(b, 32), i))
            }
            if (x != y) revert(string.concat("ROLLBACK BROKEN ", tag, " word ", vm.toString(i / 32)));
        }
    }

    function _tag(string memory k, uint256 a, uint256 b, uint256 c) internal pure returns (string memory) {
        return string.concat(k, " op ", vm.toString(a), " mode ", vm.toString(b), " g ", vm.toString(c));
    }

    // value held by attacker-controlled accounts, per currency (wallet + claims)
    function worth() public view returns (uint256[3] memory w) {
        Currency[3] memory c = [NATIVE, Currency.wrap(address(t0)), Currency.wrap(address(t1))];
        for (uint256 j; j < 3; j++) {
            for (uint256 i; i < 5; i++) {
                uint256 b = j == 0 ? who[i].balance : FToken(Currency.unwrap(c[j])).bal(who[i]);
                w[j] += b + pm.balanceOf(who[i], uint256(uint160(Currency.unwrap(c[j]))));
            }
        }
    }

    function _pmBal() internal view returns (uint256[3] memory b) {
        b = [address(pm).balance, t0.bal(address(pm)), t1.bal(address(pm))];
    }

    /// lock closed, count zero, every tracked delta zero, and the lock really refuses a take
    function _assertClean() internal {
        bytes32[] memory tv = pm.exttload(tSlots);
        require(tv[0] == 0, "lock left open");
        require(tv[1] == 0, "nonzero-delta count left nonzero");
        for (uint256 i = 4; i < tv.length; i++) require(tv[i] == 0, "delta left nonzero after unlock");
        (bool ok, bytes memory r) = address(pm).call(abi.encodeCall(IPoolManager.take, (NATIVE, address(this), 1)));
        require(!ok && bytes4(r) == IPoolManager.ManagerLocked.selector, "take outside unlock did not revert with ManagerLocked");
    }

    // ---------------------------------------------------------------- unlock plumbing (test is the unlock caller)
    function _square() internal {
        t0.setModes(0, 0);
        t1.setModes(0, 0);
        recv.set(pm, address(t0), 0, 0);
        hook.set(pm, address(t0), bytes4(0), 0, 0);
        sub.squareAll();
        _squareSelf();
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(pm));
        if (_phase == 1) {
            pm.modifyLiquidity(hk, ModifyLiquidityParams(-6000, 6000, 1e18, 0), "");
            pm.modifyLiquidity(hk, ModifyLiquidityParams(-600, 600, 1e18, 0), "");
            pm.modifyLiquidity(pk, ModifyLiquidityParams(-6000, 6000, 1e18, 0), "");
            pm.mint(address(this), uint256(uint160(address(t0))), 1e6);
            pm.mint(address(sub), uint256(uint160(address(t0))), 1e6);
            _squareSelf(); // pay in, so that the takes below are funded
            // every op once, successfully: direct and through Sub (mode 0)
            sub.run(11, 0, _ctx(address(sub), address(this))); // so that Sub can remove liquidity later
            for (uint8 op; op < Ops.N; op++) {
                if (Ops.never(op)) continue;
                _prelude(op);
                (bytes memory d, uint256 v) = Ops.data(op, _ctx(address(this), address(sub)));
                (bool ok, bytes memory r) = address(pm).call{value: v}(d);
                if (!ok) revert(string.concat("seed op failed ", vm.toString(op), " ", vm.toString(r)));
                _bumpIk();
                sub.run(op, 0, _ctx(address(sub), address(this)));
                _bumpIk();
            }
            _square();
            return "";
        }
        (bool ok2, bytes memory r2) = address(this).call(_job);
        if (!ok2) assembly { revert(add(r2, 32), mload(r2)) }
        _square();
        return "";
    }

    /// runs `job` inside a real unlock that must end clean; attacker value may not rise
    function _runJob(bytes memory job) internal {
        uint256[3] memory w0 = worth();
        uint256[3] memory p0 = _pmBal();
        _job = job;
        _opOk = false;
        if (learning) vm.record();
        pm.unlock("");
        if (learning) _learnWrites();
        _job = "";
        _assertClean();
        _bumpIk();
        uint256[3] memory w1 = worth();
        uint256[3] memory p1 = _pmBal();
        if (_opOk && Ops.isPoolOp(_jobOp)) return;
        for (uint256 j; j < 3; j++) {
            if (w1[j] > w0[j]) revert(string.concat("ATTACKER GAINED cur ", vm.toString(j)));
            // when the subject failed, the PoolManager may not hold less than before either
            if (!_opOk && p1[j] < p0[j]) revert(string.concat("POOLMANAGER LOST cur ", vm.toString(j)));
        }
    }

    uint8 _jobOp;

    // state inside the unlock before the subject: an open debt in t1 and a pending sync of t1
    function _baseline() internal {
        pm.take(Currency.wrap(address(t1)), address(this), 5);
        pm.sync(Currency.wrap(address(t1)));
    }

    function _attempt(bytes memory cd) internal returns (bool ok, uint256 aux) {
        (bool s, bytes memory r) = address(this).call(cd);
        require(!s, "attempt wrapper must revert");
        if (r.length == 68 && bytes4(r) == Res.selector) {
            assembly {
                ok := mload(add(r, 36))
                aux := mload(add(r, 68))
            }
        } else {
            assembly { revert(add(r, 32), mload(r)) }
        }
    }

    // ================================================================= kind A: a sub frame does op and then fails
    // mode 6: (a) the op itself inside STATICCALL, (b) Sub.run inside STATICCALL
    function _subCore(uint8 op, uint8 mode, uint256 g) internal returns (bool endTag) {
        bytes memory pre;
        bool ok;
        bytes memory r;
        if (mode == 6) {
            _prelude(op);
            pre = _snap();
            (bytes memory sd,) = Ops.data(op, _ctx(address(this), address(sub)));
            vm.record();
            (ok,) = address(pm).staticcall{gas: g}(sd);
            _checkWrites();
            // a STATICCALL may succeed only if it changed nothing; checked by the comparison
            _same(pre, _snap(), _tag("static pm", op, mode, g));
            vm.record();
            (ok,) = address(sub).staticcall{gas: g}(abi.encodeCall(Sub.run, (op, 0, _ctx(address(sub), address(this)))));
            _checkWrites();
            _same(pre, _snap(), _tag("static sub", op, mode, g));
            return false;
        }
        pre = _snap();
        vm.record();
        (ok, r) = address(sub).call{gas: g}(abi.encodeCall(Sub.run, (op, mode, _ctx(address(sub), address(this)))));
        _checkWrites();
        require(!ok, _tag("failing sub frame returned success", op, mode, g));
        _same(pre, _snap(), _tag("sub", op, mode, g));
        endTag = keccak256(r) == keccak256(abi.encodeWithSignature("Error(string)", "x"));
    }

    function jobSub(uint8 op, uint8 mode, uint256 g) external onlySelf {
        _baseline();
        _subCore(op, mode, g);
    }

    function attemptSub(uint8 op, uint8 mode, uint256 g) external onlySelf {
        bool e = _subCore(op, mode, g);
        revert Res(false, e ? 1 : 0);
    }

    /// gas sweep: coarse over [0, first allowance that reaches the sub frame's own revert], then every allowance
    /// in the last WIN before it
    function jobSubSweep(uint8 op) external onlySelf {
        _baseline();
        uint256 g1 = type(uint256).max;
        uint256 n;
        if (Ops.never(op)) {
            // the pm refuses the op: the sub frame can only fail, at every allowance
            for (uint256 g; g < 60_000; g += 7) {
                uint256 fmp;
                assembly ("memory-safe") { fmp := mload(0x40) }
                _attempt(abi.encodeCall(this.attemptSub, (op, 1, g)));
                assembly ("memory-safe") { mstore(0x40, fmp) }
                n++;
            }
            _sweepFirst = 0;
            _sweepN = n;
            return;
        }
        for (uint256 g; g < 3_000_000; g += COARSE) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (, uint256 e) = _attempt(abi.encodeCall(this.attemptSub, (op, 1, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (e == 1) { g1 = g; break; }
        }
        require(g1 != type(uint256).max, "sub never reached its own revert");
        uint256 lo = g1 > WIN + COARSE ? g1 - WIN - COARSE : 0;
        uint256 exact;
        for (uint256 g = lo; g <= g1; g++) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (, uint256 e) = _attempt(abi.encodeCall(this.attemptSub, (op, 1, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (e == 1 && exact == 0) exact = g;
        }
        _sweepFirst = exact;
        _sweepN = n;
    }

    uint256 _sweepFirst;
    uint256 _sweepN;

    // ================================================================= kind B: an external call made by the pm fails
    // tgt: 0 token transfer, 1 token balanceOf, 2 native receiver, 3..12 hook callback
    function _hookSel(uint8 i) internal pure returns (bytes4) {
        if (i == 0) return IHooks.beforeInitialize.selector;
        if (i == 1) return IHooks.afterInitialize.selector;
        if (i == 2) return IHooks.beforeSwap.selector;
        if (i == 3) return IHooks.afterSwap.selector;
        if (i == 4) return IHooks.beforeAddLiquidity.selector;
        if (i == 5) return IHooks.afterAddLiquidity.selector;
        if (i == 6) return IHooks.beforeRemoveLiquidity.selector;
        if (i == 7) return IHooks.afterRemoveLiquidity.selector;
        if (i == 8) return IHooks.beforeDonate.selector;
        return IHooks.afterDonate.selector;
    }

    // does op reach the external call `tgt`
    function _reached(uint8 op, uint8 tgt) internal pure returns (bool) {
        if (tgt == 0) return op == 4 || op == 16;
        if (tgt == 1) return op == 0 || op == 1 || op == 17 || op == 20;
        if (tgt == 2) return op == 5;
        uint8 h = tgt - 3;
        if (op == 15) return h == 0 || h == 1;
        if (op == 9) return h == 2 || h == 3;
        if (op == 11) return h == 4 || h == 5;
        if (op == 12) return h == 6 || h == 7;
        if (op == 13) return h == 8 || h == 9;
        return false;
    }

    function _mustFail(uint8 op, uint8 tgt, uint8 mode) internal pure returns (bool) {
        if (!_reached(op, tgt)) return false;
        if (mode >= 1 && mode <= 4) return true;
        if (tgt == 0) return mode == 7;
        if (tgt == 1) return mode == 6;
        if (tgt == 2) return false;
        if (mode == 9 || mode == 10) return true;
        return mode == 5 && tgt == 5; // beforeSwap must return exactly 96 bytes
    }

    function _extCore(uint8 op, uint8 tgt, uint8 mode, uint8 action, uint256 g) internal returns (bool ok) {
        _prelude(op);
        if (tgt == 0) t0.setModes(mode, 0);
        else if (tgt == 1) t0.setModes(0, mode);
        else if (tgt == 2) recv.set(pm, address(t0), mode, action);
        else hook.set(pm, address(t0), _hookSel(tgt - 3), mode, action);
        bytes memory pre = _snap();
        (bytes memory d, uint256 v) = Ops.data(op, _ctx(address(this), address(sub)));
        vm.record();
        (ok,) = address(pm).call{gas: g, value: v}(d);
        _checkWrites();
        if (_mustFail(op, tgt, mode)) {
            require(!ok, string.concat(_tag("pm op succeeded although its external call failed", op, mode, g), " tgt ", vm.toString(tgt)));
        }
        if (!ok) _same(pre, _snap(), string.concat(_tag("ext", op, mode, g), " tgt ", vm.toString(tgt)));
        t0.setModes(0, 0);
        recv.set(pm, address(t0), 0, 0);
        hook.set(pm, address(t0), bytes4(0), 0, 0);
    }

    function jobExt(uint8 op, uint8 tgt, uint8 mode, uint8 action, uint256 g) external onlySelf {
        _jobOp = op;
        _baseline();
        _opOk = _extCore(op, tgt, mode, action, g);
    }

    function attemptExt(uint8 op, uint8 tgt, uint8 mode, uint8 action, uint256 g) external onlySelf {
        bool ok = _extCore(op, tgt, mode, action, g);
        revert Res(ok, 0);
    }

    // ================================================================= kind C: the pm op itself runs out of gas
    function attemptDirect(uint8 op, uint256 g) external onlySelf {
        bool ok = _extCore(op, 0, 0, 0, g);
        revert Res(ok, 0);
    }

    function jobDirectSweep(uint8 op) external onlySelf {
        _baseline();
        uint256 g1 = type(uint256).max;
        uint256 n;
        uint256 top = Ops.never(op) ? 30_000 : 3_000_000;
        for (uint256 g; g < top; g += (Ops.never(op) ? 1 : COARSE)) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (bool ok,) = _attempt(abi.encodeCall(this.attemptDirect, (op, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (ok) { g1 = g; break; }
        }
        _sweepN = n;
        _sweepFirst = 0;
        if (Ops.never(op)) {
            require(g1 == type(uint256).max, "an op that must be refused succeeded");
            return;
        }
        require(g1 != type(uint256).max, "direct op never succeeded");
        uint256 lo = g1 > WIN + COARSE ? g1 - WIN - COARSE : 0;
        bool found;
        for (uint256 g = lo; g <= g1; g++) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (bool ok,) = _attempt(abi.encodeCall(this.attemptDirect, (op, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (ok && !found) { found = true; _sweepFirst = g; }
        }
        _sweepN = n;
    }

    // ================================================================= kind D: the unlock callback fails or the unlock runs dry
    function _cbCore(uint8 op, uint8 mode, uint256 g) internal returns (bool ok) {
        bytes memory pre = _snap();
        uint256[3] memory w0 = worth();
        bool strict = g >= AMPLE;
        bytes memory r;
        vm.record();
        (ok, r) = address(cbf).call{gas: g}(
            abi.encodeCall(CbFailer.go, (abi.encode(op, mode, strict, _ctx(address(cbf), address(sub)))))
        );
        _checkWrites();
        if (!ok) {
            _same(pre, _snap(), _tag("cb", op, mode, g));
            if (strict && mode == 0 && Ops.leavesDelta(op)) {
                require(bytes4(r) == IPoolManager.CurrencyNotSettled.selector, _tag("unlock with open delta did not fail with CurrencyNotSettled", op, mode, g));
            }
            if (strict && (mode == 10 || mode == 11 || mode == 12)) revert(_tag("squared callback failed", op, mode, g));
        } else {
            require(mode == 0 || mode == 5 || mode >= 10, _tag("failing callback produced a successful unlock", op, mode, g));
            if (strict && mode == 0 && Ops.leavesDelta(op)) revert(_tag("UNLOCK ENDED WITH AN OPEN DELTA", op, mode, g));
            if (!Ops.isPoolOp(op)) {
                uint256[3] memory w1 = worth();
                for (uint256 j; j < 3; j++) require(w1[j] <= w0[j], _tag("ATTACKER GAINED (cb)", op, mode, g));
            }
        }
        _assertClean();
    }

    function attemptCb(uint8 op, uint8 mode, uint256 g) external onlySelf {
        bool ok = _cbCore(op, mode, g);
        revert Res(ok, 0);
    }

    function _unlockSweep(uint8 op) internal {
        uint256 g1 = type(uint256).max;
        uint256 n;
        for (uint256 g; g < 4_000_000; g += COARSE) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (bool ok,) = _attempt(abi.encodeCall(this.attemptCb, (op, 10, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (ok) { g1 = g; break; }
        }
        require(g1 != type(uint256).max, "unlock never succeeded");
        uint256 lo = g1 > WIN + COARSE ? g1 - WIN - COARSE : 0;
        bool found;
        _sweepFirst = 0;
        for (uint256 g = lo; g <= g1; g++) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (bool ok,) = _attempt(abi.encodeCall(this.attemptCb, (op, 10, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (ok && !found) { found = true; _sweepFirst = g; }
        }
        _sweepN = n;
    }

    // ================================================================= tests
    function test_canary_recorderAndSlots() public {
        Canary c = new Canary();
        vm.record();
        (bool ok,) = address(c).call(abi.encodeCall(Canary.writeAndRevert, (7)));
        (, bytes32[] memory w) = vm.accesses(address(c));
        require(!ok && w.length == 1 && w[0] == bytes32(0), "recorder does not see reverted writes");
        vm.record();
        (, w) = vm.accesses(address(c));
        require(w.length == 0, "record() does not reset");
        // pool slot0 slots are where the snapshot expects them
        require(pm.extsload(keccak256(abi.encode(PoolId.unwrap(hk.toId()), POOLS_SLOT))) != 0, "hk slot0");
        require(pm.extsload(_ikSlot()) == 0, "ik must be fresh");
        require(known[keccak256(abi.encode(PoolId.unwrap(hk.toId()), POOLS_SLOT))], "hk slot0 not tracked");
        emit log_named_uint("tracked PoolManager storage slots", sSlots.length);
        emit log_named_uint("tracked transient slots", tSlots.length);
        _assertClean();
    }

    function _modesA() internal pure returns (uint8[5] memory) {
        return [1, 2, 3, 4, 6];
    }

    function test_A_subFrame_matrix() public {
        uint8[5] memory ms = _modesA();
        uint256 n;
        for (uint8 op; op < Ops.N; op++) {
            for (uint256 m; m < 5; m++) {
                _runJob(abi.encodeCall(this.jobSub, (op, ms[m], ms[m] == 3 ? 2_000_000 : 10_000_000)));
                n++;
            }
        }
        emit log_named_uint("cases", n);
    }

    function testFuzz_A_subFrame(uint8 op, uint8 mode, uint32 g) public {
        op = op % Ops.N;
        mode = _modesA()[mode % 5];
        _runJob(abi.encodeCall(this.jobSub, (op, mode, bound(uint256(g), 0, 1_000_000))));
    }

    function _subSweep(uint8 lo, uint8 hi) internal {
        for (uint8 op = lo; op < hi; op++) {
            _runJob(abi.encodeCall(this.jobSubSweep, (op)));
            emit log_named_uint(string.concat("A sweep op ", vm.toString(op), " attempts ", vm.toString(_sweepN), " least allowance reaching the sub frame's own revert"), _sweepFirst);
        }
    }

    function test_A_subFrame_gasSweep_0() public { _subSweep(0, 9); }
    function test_A_subFrame_gasSweep_1() public { _subSweep(9, 12); }
    function test_A_subFrame_gasSweep_2() public { _subSweep(12, 15); }
    function test_A_subFrame_gasSweep_3() public { _subSweep(15, Ops.N); }

    function _modesB() internal pure returns (uint8[11] memory) {
        return [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    }

    function test_B_external_matrix() public {
        uint8[11] memory ms = _modesB();
        uint256 n;
        for (uint8 op; op < Ops.N; op++) {
            for (uint8 tgt; tgt < 13; tgt++) {
                if (!_reached(op, tgt)) continue;
                for (uint256 m; m < 11; m++) {
                    for (uint8 a; a < 4; a++) {
                        if (tgt < 2 && a > 0) continue;
                        if (tgt == 2 && a > 2) continue;
                        // callee burns everything: also with allowances that leave the pm almost nothing
                        _runJob(abi.encodeCall(this.jobExt, (op, tgt, ms[m], a, AMPLE)));
                        n++;
                        if (ms[m] == 3 || ms[m] == 11) {
                            _runJob(abi.encodeCall(this.jobExt, (op, tgt, ms[m], a, 400_000)));
                            _runJob(abi.encodeCall(this.jobExt, (op, tgt, ms[m], a, 3_000_000)));
                            n += 2;
                        }
                    }
                }
            }
        }
        emit log_named_uint("cases", n);
    }

    function testFuzz_B_external(uint8 op, uint8 tgt, uint8 mode, uint8 action, uint32 g, bool ample) public {
        op = op % Ops.N;
        tgt = tgt % 13;
        mode = uint8(1 + (mode % 11));
        action = action % 4;
        if (tgt == 2 && action > 2) action = 0;
        if (tgt < 2) action = 0;
        _runJob(abi.encodeCall(this.jobExt, (op, tgt, mode, action, ample ? AMPLE : bound(uint256(g), 0, 3_000_000))));
    }

    function _directSweep(uint8 lo, uint8 hi) internal {
        for (uint8 op = lo; op < hi; op++) {
            _runJob(abi.encodeCall(this.jobDirectSweep, (op)));
            emit log_named_uint(string.concat("C sweep op ", vm.toString(op), " attempts ", vm.toString(_sweepN), " least allowance with which the pm call succeeds"), _sweepFirst);
        }
    }

    function test_C_directSweep_0() public { _directSweep(0, 9); }
    function test_C_directSweep_1() public { _directSweep(9, 12); }
    function test_C_directSweep_2() public { _directSweep(12, 15); }
    function test_C_directSweep_3() public { _directSweep(15, Ops.N); }

    function testFuzz_C_direct(uint8 op, uint32 g) public {
        op = op % Ops.N;
        _runJob(abi.encodeCall(this.jobExt, (op, 0, 0, 0, bound(uint256(g), 0, 400_000))));
    }

    function test_D_callback_matrix() public {
        uint8[9] memory ms = [0, 1, 2, 3, 4, 5, 10, 11, 12];
        uint256 n;
        for (uint8 op; op < Ops.N; op++) {
            for (uint256 m; m < 9; m++) {
                _attempt(abi.encodeCall(this.attemptCb, (op, ms[m], AMPLE)));
                n++;
            }
        }
        // the same without the wrapper for the modes that end the unlock for real
        for (uint8 op; op < Ops.N; op++) {
            _cbCore(op, 0, AMPLE);
            _bumpIk();
            _cbCore(op, 11, AMPLE);
            _bumpIk();
            n += 2;
        }
        emit log_named_uint("cases", n);
    }

    function _unlockSweepRange(uint8 lo, uint8 hi) internal {
        for (uint8 op = lo; op < hi; op++) {
            _unlockSweep(op);
            emit log_named_uint(string.concat("D sweep op ", vm.toString(op), " attempts ", vm.toString(_sweepN), " least allowance with which the whole unlock succeeds"), _sweepFirst);
        }
    }

    function test_D_unlockSweep_0() public { _unlockSweepRange(0, 9); }
    function test_D_unlockSweep_1() public { _unlockSweepRange(9, 12); }
    function test_D_unlockSweep_2() public { _unlockSweepRange(12, 15); }
    function test_D_unlockSweep_3() public { _unlockSweepRange(15, Ops.N); }

    function testFuzz_D_callbackGas(uint8 op, uint8 mode, uint32 g) public {
        op = op % Ops.N;
        uint8[9] memory ms = [0, 1, 2, 3, 4, 5, 10, 11, 12];
        _attempt(abi.encodeCall(this.attemptCb, (op, ms[mode % 9], bound(uint256(g), 0, 1_500_000))));
    }

    /// a token whose balanceOf fails during sync: nothing may be left that a later settle turns into a credit
    function test_E_syncFailingBalanceOfThenSettle() public {
        for (uint8 m = 1; m <= 6; m++) {
            if (m == 5) continue;
            _runJob(abi.encodeCall(this.jobSyncCredit, (m)));
        }
    }

    function jobSyncCredit(uint8 m) external onlySelf {
        bytes memory pre = _snap();
        t0.setModes(0, m);
        (bool ok,) = address(pm).call{gas: 30_000_000}(abi.encodeCall(IPoolManager.sync, (Currency.wrap(address(t0)))));
        t0.setModes(0, 0);
        require(!ok, "sync succeeded with a failing balanceOf");
        _same(pre, _snap(), "sync failing balanceOf");
        (bool ok2, bytes memory r) = address(pm).call(abi.encodeCall(IPoolManager.settle, ()));
        if (ok2) {
            uint256 paid = abi.decode(r, (uint256));
            require(paid == 0, "settle after failed sync reported a payment");
        }
    }

    // ================================================================= kind H: the external call returns successfully
    // with nothing left, so the PoolManager continues on what the engine kept back and runs dry after the return
    function jobEatSweep(uint8 op, uint8 tgt) external onlySelf {
        _baseline();
        uint256 n;
        uint256 fails;
        uint256 first = type(uint256).max;
        for (uint256 g; g < 2_000_000; g += (g < 60_000 ? COARSE : 1999)) {
            uint256 fmp;
            assembly ("memory-safe") { fmp := mload(0x40) }
            (bool ok,) = _attempt(abi.encodeCall(this.attemptExt, (op, tgt, 11, 0, g)));
            assembly ("memory-safe") { mstore(0x40, fmp) }
            n++;
            if (!ok) fails++;
            if (ok && first == type(uint256).max) first = g;
        }
        _sweepN = n;
        _sweepFirst = first;
        _sweepFails = fails;
    }

    uint256 _sweepFails;

    function _eatSweep(uint8 lo, uint8 hi) internal {
        for (uint8 op = lo; op < hi; op++) {
            for (uint8 tgt; tgt < 13; tgt++) {
                if (!_reached(op, tgt)) continue;
                _runJob(abi.encodeCall(this.jobEatSweep, (op, tgt)));
                emit log_named_uint(string.concat("H sweep op ", vm.toString(op), " tgt ", vm.toString(tgt), " attempts ", vm.toString(_sweepN), " failed ", vm.toString(_sweepFails), " first allowance with which the pm call succeeds"), _sweepFirst);
            }
        }
    }

    function test_H_eatSweep_0() public { _eatSweep(0, 9); }
    function test_H_eatSweep_1() public { _eatSweep(9, 12); }
    function test_H_eatSweep_2() public { _eatSweep(12, 15); }
    function test_H_eatSweep_3() public { _eatSweep(15, Ops.N); }

    function _unlockEatSweep(uint8 lo, uint8 hi) internal {
        for (uint8 op = lo; op < hi; op++) {
            uint256 n;
            uint256 fails;
            uint256 first = type(uint256).max;
            for (uint256 g; g < 400_000; g += (g < 150_000 ? COARSE : 997)) {
                uint256 fmp;
                assembly ("memory-safe") { fmp := mload(0x40) }
                (bool ok,) = _attempt(abi.encodeCall(this.attemptCb, (op, 12, g)));
                assembly ("memory-safe") { mstore(0x40, fmp) }
                n++;
                if (!ok) fails++;
                if (ok && first == type(uint256).max) first = g;
            }
            emit log_named_uint(string.concat("H unlock sweep op ", vm.toString(op), " attempts ", vm.toString(n), " failed ", vm.toString(fails), " first allowance with which the whole unlock succeeds"), first);
        }
    }

    function test_H_unlockEatSweep_0() public { _unlockEatSweep(0, 11); }
    function test_H_unlockEatSweep_1() public { _unlockEatSweep(11, Ops.N); }

    /// trace witness (run with -vvvv): single attempts at chosen allowances, to show in the call trace that the
    /// PoolManager frame runs out of gas after its external call has returned. Env: G_KIND (0 direct pm call,
    /// 1 whole unlock through CbFailer), G_OP, G_FROM, G_TO, G_STEP.
    function test_G_traceWitness() public {
        uint256 kind = vm.envOr("G_KIND", uint256(0));
        uint8 op = uint8(vm.envOr("G_OP", uint256(0)));
        uint256 from = vm.envOr("G_FROM", uint256(0));
        uint256 to = vm.envOr("G_TO", uint256(0));
        uint256 step = vm.envOr("G_STEP", uint256(1));
        if (to == 0) return;
        uint8 mode = uint8(vm.envOr("G_MODE", uint256(0)));
        uint8 tgt = uint8(vm.envOr("G_TGT", uint256(0)));
        if (kind == 0) {
            _runJob(abi.encodeCall(this.jobTrace, (op, tgt, mode, from, to, step)));
        } else {
            for (uint256 g = from; g <= to; g += step) {
                (bool ok,) = _attempt(abi.encodeCall(this.attemptCb, (op, mode == 0 ? 10 : mode, g)));
                emit log_named_uint(ok ? "unlock ok at" : "unlock failed at", g);
            }
        }
    }

    function jobTrace(uint8 op, uint8 tgt, uint8 mode, uint256 from, uint256 to, uint256 step) external onlySelf {
        _baseline();
        for (uint256 g = from; g <= to; g += step) {
            (bool ok,) = _attempt(abi.encodeCall(this.attemptExt, (op, tgt, mode, 0, g)));
            emit log_named_uint(ok ? "pm call ok at" : "pm call failed at", g);
        }
    }

    /// observation, not an assertion about src: least gas with which settle{value}() succeeds (stipend included)
    function test_F_settleUnderStipend() public {
        _runJob(abi.encodeCall(this.jobStipend, ()));
        emit log_named_uint("settle{value:10} succeeded with explicit gas", _sweepFirst);
    }

    function jobStipend() external onlySelf {
        pm.sync(NATIVE);
        for (uint256 g; g < 5000; g += 50) {
            (bool ok,) = address(pm).call{gas: g, value: 10}(abi.encodeCall(IPoolManager.settle, ()));
            if (ok) { _sweepFirst = g; return; }
        }
        revert("settle never succeeded");
    }
}
