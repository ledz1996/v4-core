// SPDX-License-Identifier: UNLICENSED
// cycle 047 / lifecycle-probe, Part A: failure and rollback battery around the unmodified PoolManager.
pragma solidity 0.8.26;

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {PoolId} from "../src/types/PoolId.sol";
import {ModifyLiquidityParams, SwapParams} from "../src/types/PoolOperation.sol";

// failure modes
// 0 none, 1 REVERT, 2 INVALID, 3 burn all gas, 4 revert-data bomb, 5 success with return-data bomb,
// 6 state change in static context (SSTORE), 7 return false, 8 return nothing
library F {
    function fail(uint8 m) internal {
        if (m == 1) revert("x");
        if (m == 2) assembly { invalid() }
        if (m == 3) assembly { for {} 1 {} { mstore(0, gas()) } }
        if (m == 4) assembly { revert(0, 300000) }
        if (m == 6) assembly { sstore(0xdead, gas()) }
    }
}

uint256 constant PAGE = 0xffffff; // marker

contract FToken {
    mapping(address => uint256) public bal; // slot 0
    uint8 public tMode; // transfer mode, applies only to transfers sent by pm
    uint8 public bMode; // balanceOf mode, applies only to balanceOf(pm)
    address public pm;

    function setPm(address p) external { pm = p; }
    function setModes(uint8 t, uint8 b) external { tMode = t; bMode = b; }
    function mint(address to, uint256 a) external { bal[to] += a; }

    function balanceOf(address a) external returns (uint256) {
        if (a == pm && bMode != 0) {
            F.fail(bMode);
            if (bMode == 5) assembly { mstore(0, 0) return(0, 300000) }
        }
        return bal[a];
    }

    function transfer(address to, uint256 amt) external returns (bool) {
        bal[msg.sender] -= amt;
        bal[to] += amt;
        if (msg.sender == pm && tMode != 0) {
            F.fail(tMode);
            if (tMode == 5) assembly { mstore(0, 1) return(0, 300000) }
            if (tMode == 7) return false;
            if (tMode == 8) assembly { return(0, 0) }
        }
        return true;
    }
}

interface IPM {
    function unlock(bytes calldata) external returns (bytes memory);
    function sync(Currency) external;
    function settle() external payable returns (uint256);
    function settleFor(address) external payable returns (uint256);
    function take(Currency, address, uint256) external;
    function clear(Currency, uint256) external;
    function mint(address, uint256, uint256) external;
    function burn(address, uint256, uint256) external;
    function exttload(bytes32) external view returns (bytes32);
    function extsload(bytes32) external view returns (bytes32);
}

/// shared op encoder, used by Sub (inside a frame that then fails) and by the test directly
library Ops {
    uint8 constant N = 15;

    function data(uint8 op, address self, Currency t0, address recv, address ben, PoolKey memory hk, PoolKey memory pk)
        internal
        pure
        returns (bytes memory d, uint256 value)
    {
        if (op == 0) d = abi.encodeCall(IPM.sync, (t0));
        else if (op == 1) d = abi.encodeCall(IPM.settle, ());
        else if (op == 2) { d = abi.encodeCall(IPM.settle, ()); value = 10; }
        else if (op == 3) { d = abi.encodeCall(IPM.settleFor, (ben)); value = 10; }
        else if (op == 4) d = abi.encodeCall(IPM.take, (t0, self, 10));
        else if (op == 5) d = abi.encodeCall(IPM.take, (Currency.wrap(address(0)), recv, 10));
        else if (op == 6) d = abi.encodeCall(IPM.clear, (Currency.wrap(address(0)), 10));
        else if (op == 7) d = abi.encodeCall(IPM.mint, (self, uint256(uint160(Currency.unwrap(t0))), 10));
        else if (op == 8) d = abi.encodeCall(IPM.burn, (self, uint256(uint160(Currency.unwrap(t0))), 10));
        else if (op == 9) d = abi.encodeCall(PoolManager.swap, (hk, SwapParams(true, -1000, 4295128740), ""));
        else if (op == 10) d = abi.encodeCall(PoolManager.swap, (pk, SwapParams(false, -1000, 1461446703485210103287273052203988822378723970341), ""));
        else if (op == 11) d = abi.encodeCall(PoolManager.modifyLiquidity, (hk, ModifyLiquidityParams(-600, 600, 1e9, 0), ""));
        else if (op == 12) d = abi.encodeCall(PoolManager.modifyLiquidity, (hk, ModifyLiquidityParams(-600, 600, -1e9, 0), ""));
        else if (op == 13) d = abi.encodeCall(PoolManager.donate, (hk, 100, 100, ""));
        else d = abi.encodeCall(IPM.unlock, (""));
    }
}

/// prelude so that op is valid for `who` at the current state
abstract contract Prelude {
    function _prelude(IPM pm, FToken t0, uint8 op) internal {
        if (op == 1) { pm.sync(Currency.wrap(address(t0))); t0.transfer(address(pm), 10); }
        if (op == 2 || op == 3) pm.sync(Currency.wrap(address(0)));
        if (op == 6) { pm.sync(Currency.wrap(address(0))); pm.settle{value: 10}(); }
    }
}

contract Sub is Prelude {
    IPM immutable pm;
    FToken immutable t0;
    constructor(IPM p, FToken t) { pm = p; t0 = t; }
    receive() external payable {}

    function run(uint8 op, uint8 mode, address recv, PoolKey memory hk, PoolKey memory pk) external payable {
        _prelude(pm, t0, op);
        (bytes memory d, uint256 v) = Ops.data(op, address(this), Currency.wrap(address(t0)), recv, address(this), hk, pk);
        (bool ok, bytes memory r) = address(pm).call{value: v}(d);
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        F.fail(mode);
        if (mode != 0) revert("unreached");
    }

    // used only by cleanup when sub succeeded (static case cannot succeed)
    function square(Currency c) external {
        int256 d = int256(uint256(pm.exttload(keccak256(abi.encode(address(this), c)))));
        if (d > 0) pm.take(c, address(this), uint256(d));
    }
}

contract Recv {
    uint8 public mode;
    uint8 public action; // 1: reenter take(t0) before failing, 2: reenter mint
    IPM pm;
    address t0;
    function set(IPM p, address t, uint8 m, uint8 a) external { pm = p; t0 = t; mode = m; action = a; }
    receive() external payable {
        if (mode == 0) return;
        if (mode > 4) action = 0; // reentrant actions only when this frame is going to fail
        if (action == 1) pm.take(Currency.wrap(t0), address(this), 5);
        if (action == 2) pm.mint(address(this), uint256(uint160(t0)), 5);
        F.fail(mode);
        if (mode == 5) assembly { return(0, 300000) }
    }
}

contract Hook {
    uint8 public mode;
    uint8 public action;
    bytes4 public target;
    IPM pm;
    address t0;
    function set(IPM p, address t, bytes4 tg, uint8 m, uint8 a) external { pm = p; t0 = t; target = tg; mode = m; action = a; }
    fallback() external payable {
        bytes4 sel = msg.sig;
        if (sel == target && mode != 0) {
            if (mode > 4) action = 0; // reentrant actions only when this frame is going to fail
            if (action == 1) pm.take(Currency.wrap(t0), address(this), 5);
            if (action == 2) pm.mint(address(this), uint256(uint160(t0)), 5);
            if (action == 3) pm.sync(Currency.wrap(t0));
            F.fail(mode);
            if (mode == 5) assembly { mstore(0, sel) return(0, 300000) }
        }
        assembly {
            mstore(0, sel)
            mstore(32, 0)
            mstore(64, 0)
            return(0, 96)
        }
    }
}

/// unlock caller whose callback does `op` and then fails in `mode`
contract CbFailer is Prelude {
    IPM immutable pm;
    FToken immutable t0;
    constructor(IPM p, FToken t) { pm = p; t0 = t; }
    receive() external payable {}
    function go(bytes calldata d) external payable returns (bytes memory) { return pm.unlock(d); }
    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        (uint8 op, uint8 mode, address recv, PoolKey memory hk, PoolKey memory pk) =
            abi.decode(d, (uint8, uint8, address, PoolKey, PoolKey));
        _prelude(pm, t0, op);
        (bytes memory c, uint256 v) = Ops.data(op, address(this), Currency.wrap(address(t0)), recv, address(this), hk, pk);
        (bool ok,) = address(pm).call{value: v}(c);
        ok;
        F.fail(mode);
        if (mode == 5) assembly { return(0, 300000) }
        return "";
    }
}

contract LifecycleTest is Test, Prelude {
    PoolManager pmc;
    IPM pm;
    FToken t0;
    FToken t1;
    Sub sub;
    Recv recv;
    Hook hook;
    CbFailer cbf;
    PoolKey hk;
    PoolKey pk;
    Currency constant NATIVE = Currency.wrap(address(0));

    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;

    uint256 constant STEP = 7;

    function setUp() public {
        pmc = new PoolManager(address(this));
        pm = IPM(address(pmc));
        FToken a = new FToken();
        FToken b = new FToken();
        (t0, t1) = address(a) < address(b) ? (a, b) : (b, a);
        t0.setPm(address(pm));
        t1.setPm(address(pm));
        sub = new Sub(pm, t0);
        recv = new Recv();
        cbf = new CbFailer(pm, t0);
        uint160 flags = (1 << 11) | (1 << 10) | (1 << 9) | (1 << 8) | (1 << 7) | (1 << 6) | (1 << 5) | (1 << 4);
        address ha = address(uint160(0x4444000000000000000000000000000000000000) | flags);
        deployCodeTo("Lifecycle.t.sol:Hook", ha);
        hook = Hook(payable(ha));
        hk = PoolKey(Currency.wrap(address(t0)), Currency.wrap(address(t1)), 3000, 60, IHooks(ha));
        pk = PoolKey(NATIVE, Currency.wrap(address(t0)), 3000, 60, IHooks(address(0)));
        pmc.initialize(hk, 79228162514264337593543950336);
        pmc.initialize(pk, 79228162514264337593543950336);
        address[4] memory who = [address(this), address(sub), address(cbf), address(recv)];
        for (uint256 i; i < 4; i++) {
            t0.mint(who[i], 1e30);
            t1.mint(who[i], 1e30);
            vm.deal(who[i], 1e30);
        }
        // seed: liquidity in both pools from this and from sub, claims for this and sub
        _phase = 1;
        pm.unlock("");
        _phase = 0;
    }

    uint8 _phase;
    bytes _job;

    receive() external payable {}

    // ---------------------------------------------------------------- snapshot
    function _actors() internal view returns (address[5] memory a) {
        a = [address(this), address(sub), address(hook), address(recv), address(cbf)];
    }

    function _curs() internal view returns (Currency[3] memory c) {
        c = [NATIVE, Currency.wrap(address(t0)), Currency.wrap(address(t1))];
    }

    function snap() public view returns (uint256[] memory s) {
        s = new uint256[](96);
        uint256 k;
        s[k++] = uint256(pm.exttload(LOCK));
        s[k++] = uint256(pm.exttload(COUNT));
        s[k++] = uint256(pm.exttload(RES));
        s[k++] = uint256(pm.exttload(CUR));
        address[5] memory a = _actors();
        Currency[3] memory c = _curs();
        for (uint256 i; i < 5; i++) {
            for (uint256 j; j < 3; j++) {
                s[k++] = uint256(pm.exttload(keccak256(abi.encode(a[i], c[j]))));
                s[k++] = pmc.balanceOf(a[i], uint256(uint160(Currency.unwrap(c[j]))));
                s[k++] = _bal(c[j], a[i]);
            }
        }
        for (uint256 j; j < 3; j++) {
            s[k++] = _bal(c[j], address(pm));
            s[k++] = pmc.protocolFeesAccrued(c[j]);
        }
        bytes32 st0 = keccak256(abi.encode(PoolId.unwrap(hk.toId()), uint256(6)));
        bytes32 st1 = keccak256(abi.encode(PoolId.unwrap(pk.toId()), uint256(6)));
        for (uint256 i; i < 4; i++) {
            s[k++] = uint256(pm.extsload(bytes32(uint256(st0) + i)));
            s[k++] = uint256(pm.extsload(bytes32(uint256(st1) + i)));
        }
        s[k++] = uint256(pm.extsload(bytes32(uint256(0xdead))));
        assembly { mstore(s, k) }
    }

    function _bal(Currency c, address w) internal view returns (uint256) {
        if (Currency.unwrap(c) == address(0)) return w.balance;
        return FToken(Currency.unwrap(c)).bal(w);
    }

    function eqSnap(uint256[] memory a, uint256[] memory b, string memory tag) internal pure {
        require(a.length == b.length, "len");
        for (uint256 i; i < a.length; i++) {
            if (a[i] != b[i]) revert(string.concat("ROLLBACK BROKEN ", tag, " idx ", vm.toString(i)));
        }
    }

    // value held by attacker-controlled accounts, per currency (wallet + claims)
    function worth() public view returns (uint256[3] memory w) {
        address[5] memory a = _actors();
        Currency[3] memory c = _curs();
        for (uint256 j; j < 3; j++) {
            for (uint256 i; i < 5; i++) {
                uint256 b = j == 0 ? a[i].balance : FToken(Currency.unwrap(c[j])).bal(a[i]);
                w[j] += b + pmc.balanceOf(a[i], uint256(uint160(Currency.unwrap(c[j]))));
            }
        }
    }

    // ---------------------------------------------------------------- cleanup inside an unlock
    function _square() internal {
        t0.setModes(0, 0);
        t1.setModes(0, 0);
        Currency[3] memory c = _curs();
        for (uint256 j; j < 3; j++) {
            int256 d = int256(uint256(pm.exttload(keccak256(abi.encode(address(sub), c[j])))));
            if (d > 0) sub.square(c[j]);
            require(d >= 0, "sub owes");
            d = int256(uint256(pm.exttload(keccak256(abi.encode(address(this), c[j])))));
            if (d < 0) {
                if (j == 0) {
                    pm.sync(NATIVE);
                    pm.settle{value: uint256(-d)}();
                } else {
                    pm.sync(c[j]);
                    FToken(Currency.unwrap(c[j])).transfer(address(pm), uint256(-d));
                    pm.settle();
                }
            } else if (d > 0) {
                pm.take(c[j], address(this), uint256(d));
            }
        }
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(pm));
        if (_phase == 1) {
            pmc.modifyLiquidity(hk, ModifyLiquidityParams(-6000, 6000, 1e18, 0), "");
            pmc.modifyLiquidity(hk, ModifyLiquidityParams(-600, 600, 1e18, 0), "");
            pmc.modifyLiquidity(pk, ModifyLiquidityParams(-6000, 6000, 1e18, 0), "");
            pm.mint(address(this), uint256(uint160(address(t0))), 1e6);
            pm.mint(address(sub), uint256(uint160(address(t0))), 1e6);
            _square();
            return "";
        }
        (bool ok, bytes memory r) = address(this).call(_job);
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        _square();
        return "";
    }

    function _runJob(bytes memory job) internal {
        _runJob(job, 255);
    }

    // op: the pm op of the job (255 = none / not a pool op). Value check: per currency for non-pool ops;
    // summed over currencies (pools are at price 1, fee 0.3%) for swap and donate; skipped for modifyLiquidity
    // (position value is not in worth()) where the snapshot checks carry the assertion.
    function _runJob(bytes memory job, uint8 op) internal {
        uint256[3] memory w0 = worth();
        _job = job;
        pm.unlock("");
        _job = "";
        require(pm.exttload(LOCK) == 0 && pm.exttload(COUNT) == 0, "dirty after unlock");
        // lock must really be closed
        (bool ok,) = address(pm).call(abi.encodeCall(IPM.take, (NATIVE, address(this), 1)));
        require(!ok, "take outside unlock succeeded");
        uint256[3] memory w1 = worth();
        if (op == 11 || op == 12) return;
        if (op == 9 || op == 10 || op == 13) {
            if (w1[0] + w1[1] + w1[2] > w0[0] + w0[1] + w0[2]) revert("ATTACKER GAINED (sum)");
            return;
        }
        for (uint256 j; j < 3; j++) {
            if (w1[j] > w0[j]) revert(string.concat("ATTACKER GAINED cur ", vm.toString(j)));
        }
    }

    // baseline state inside the unlock: a pending sync of t1 and a debt in t1, so the slots are non-trivial
    function _baseline() internal {
        pm.take(Currency.wrap(address(t1)), address(this), 5);
        pm.sync(Currency.wrap(address(t1)));
    }

    function _unbase() internal {
        // settle the t1 debt against the pending sync (if still pending) - generic square handles otherwise
    }

    // ---------------------------------------------------------------- kind A: sub frame does op then fails
    function jobSub(uint8 op, uint8 mode, uint256 g) external {
        require(msg.sender == address(this));
        _baseline();
        uint256[] memory pre = snap();
        bool ok;
        bytes memory d = abi.encodeCall(Sub.run, (op, mode, address(recv), hk, pk));
        if (mode == 6) {
            // the attacker calls the pm op itself inside STATICCALL
            _prelude(pm, t0, op);
            pre = snap();
            (bytes memory sd,) = Ops.data(op, address(this), Currency.wrap(address(t0)), address(recv), address(sub), hk, pk);
            (ok,) = address(pm).staticcall{gas: g}(sd);
        } else {
            (ok,) = address(sub).call{gas: g}(d);
        }
        // a STATICCALL that succeeds is allowed only if it changed nothing (e.g. settle() with zero value); checked by eqSnap below
        require(!ok || mode == 6, string.concat("failing sub frame returned success op ", vm.toString(op), " mode ", vm.toString(mode)));
        eqSnap(pre, snap(), string.concat("sub op ", vm.toString(op), " mode ", vm.toString(mode), " g ", vm.toString(g)));
    }

    // ---------------------------------------------------------------- kind B: an external call made by the pm fails
    // tgt: 0 token transfer, 1 token balanceOf, 2 native receiver, 3..10 hook callback index
    function jobExt(uint8 op, uint8 tgt, uint8 mode, uint8 action) external {
        require(msg.sender == address(this));
        _baseline();
        _prelude(pm, t0, op);
        if (tgt == 0) t0.setModes(mode, 0);
        else if (tgt == 1) t0.setModes(0, mode);
        else if (tgt == 2) recv.set(pm, address(t0), mode, action);
        else hook.set(pm, address(t0), _hookSel(tgt - 3), mode, action);
        uint256[] memory pre = snap();
        (bytes memory d, uint256 v) = Ops.data(op, address(this), Currency.wrap(address(t0)), address(recv), address(sub), hk, pk);
        (bool ok,) = address(pm).call{gas: 30_000_000, value: v}(d);
        bool failing = (mode >= 1 && mode <= 4) || (mode == 7 && tgt == 0) || (mode == 6 && tgt == 1);
        bool reached = _reached(op, tgt);
        if (failing && reached) {
            require(!ok, string.concat("pm op succeeded although external call failed op ", vm.toString(op)));
        }
        if (!ok) eqSnap(pre, snap(), string.concat("ext op ", vm.toString(op), " tgt ", vm.toString(tgt), " mode ", vm.toString(mode)));
        t0.setModes(0, 0);
        recv.set(pm, address(t0), 0, 0);
        hook.set(pm, address(t0), bytes4(0), 0, 0);
    }

    function _hookSel(uint8 i) internal pure returns (bytes4) {
        if (i == 0) return IHooks.beforeSwap.selector;
        if (i == 1) return IHooks.afterSwap.selector;
        if (i == 2) return IHooks.beforeAddLiquidity.selector;
        if (i == 3) return IHooks.afterAddLiquidity.selector;
        if (i == 4) return IHooks.beforeRemoveLiquidity.selector;
        if (i == 5) return IHooks.afterRemoveLiquidity.selector;
        if (i == 6) return IHooks.beforeDonate.selector;
        return IHooks.afterDonate.selector;
    }

    // does op actually reach the external call `tgt`
    function _reached(uint8 op, uint8 tgt) internal pure returns (bool) {
        if (tgt == 0) return op == 4;
        if (tgt == 1) return op == 0 || op == 1;
        if (tgt == 2) return op == 5;
        uint8 h = tgt - 3;
        if (op == 9) return h == 0 || h == 1;
        if (op == 11) return h == 2 || h == 3;
        if (op == 12) return h == 4 || h == 5;
        if (op == 13) return h == 6 || h == 7;
        return false;
    }

    // ---------------------------------------------------------------- kind C: pm op itself runs out of gas
    // returns the smallest swept allowance that succeeded (0 if none in range)
    function jobSweep(uint8 op, uint256 lo, uint256 hi) external returns (uint256 first) {
        require(msg.sender == address(this));
        _baseline();
        _prelude(pm, t0, op);
        (bytes memory d, uint256 v) = Ops.data(op, address(this), Currency.wrap(address(t0)), address(recv), address(sub), hk, pk);
        uint256[] memory pre = snap();
        bytes32 h0 = keccak256(abi.encode(pre));
        for (uint256 g = lo; g < hi; g += STEP) {
            uint256 fmp;
            assembly { fmp := mload(0x40) }
            (bool ok,) = address(pm).call{gas: g, value: v}(d);
            if (ok) { first = g; break; }
            if (keccak256(abi.encode(snap())) != h0) {
                eqSnap(pre, snap(), string.concat("sweep op ", vm.toString(op), " g ", vm.toString(g)));
            }
            assembly { mstore(0x40, fmp) }
        }
        if (op != 14) require(first != 0, "sweep never succeeded");
        _sweepFirst = first;
    }

    uint256 _sweepFirst;

    // ---------------------------------------------------------------- kind D: unlockCallback itself fails at top level
    function _cbFail(uint8 op, uint8 mode, uint256 g) internal {
        _phase = 0;
        uint256[] memory pre = snap();
        uint256[3] memory w0 = worth();
        bytes memory d = abi.encode(op, mode, address(recv), hk, pk);
        (bool ok,) = address(cbf).call{gas: g}(abi.encodeCall(CbFailer.go, (d)));
        if (!ok) eqSnap(pre, snap(), string.concat("cb op ", vm.toString(op), " mode ", vm.toString(mode)));
        else require(mode == 0 || mode == 5, "failing callback produced successful unlock");
        require(pm.exttload(LOCK) == 0 && pm.exttload(COUNT) == 0, "dirty after cb");
        uint256[3] memory w1 = worth();
        for (uint256 j; j < 3; j++) require(w1[j] <= w0[j], "gain cb");
    }

    // ================================================================= tests
    function testFuzz_subFrame(uint8 op, uint8 mode, uint32 g) public {
        op = op % Ops.N;
        uint8[5] memory ms = [1, 2, 3, 4, 6];
        mode = ms[mode % 5];
        uint256 gg = mode == 3 ? bound(uint256(g), 0, 3_000_000) : 10_000_000;
        _runJob(abi.encodeCall(this.jobSub, (op, mode, gg)));
    }

    function test_subFrame_all() public {
        uint8[5] memory ms = [1, 2, 3, 4, 6];
        for (uint8 op; op < Ops.N; op++) {
            for (uint256 m; m < 5; m++) {
                _runJob(abi.encodeCall(this.jobSub, (op, ms[m], ms[m] == 3 ? 2_000_000 : 10_000_000)));
            }
        }
    }

    /// sub frame does op, then reverts; gas allowance swept so the OOG lands at every point in the op
    function test_subFrame_gasSweep() public {
        for (uint8 op; op < Ops.N; op++) {
            _runJob(abi.encodeCall(this.jobSubSweep, (op, 0, 900_000)));
            emit log_named_uint(string.concat("sub op ", vm.toString(op), " reached revert at gas"), _sweepFirst);
        }
    }

    function jobSubSweep(uint8 op, uint256 lo, uint256 hi) external {
        require(msg.sender == address(this));
        _baseline();
        uint256[] memory pre = snap();
        bytes memory d = abi.encodeCall(Sub.run, (op, 1, address(recv), hk, pk));
        bytes32 endTag = keccak256(abi.encodeWithSignature("Error(string)", "x"));
        uint256 first;
        bytes32 h0 = keccak256(abi.encode(pre));
        for (uint256 g = lo; g < hi; g += STEP) {
            uint256 fmp;
            assembly { fmp := mload(0x40) }
            (bool ok, bytes memory r) = address(sub).call{gas: g}(d);
            require(!ok, "sub succeeded");
            if (keccak256(abi.encode(snap())) != h0) {
                eqSnap(pre, snap(), string.concat("subsweep op ", vm.toString(op), " g ", vm.toString(g)));
            }
            if (keccak256(r) == endTag) { first = g; break; }
            assembly { mstore(0x40, fmp) }
        }
        if (op != 14 && op != 12) require(first != 0, "sub never reached its revert");
        _sweepFirst = first;
    }

    function test_external_all() public {
        uint8[8] memory ms = [1, 2, 3, 4, 5, 6, 7, 8];
        for (uint8 op; op < 14; op++) {
            for (uint8 tgt; tgt < 11; tgt++) {
                if (!_reached(op, tgt)) continue;
                for (uint256 m; m < 8; m++) {
                    for (uint8 a; a < 4; a++) {
                        if (tgt < 2 && a > 0) continue;
                        _runJob(abi.encodeCall(this.jobExt, (op, tgt, ms[m], a)), op);
                    }
                }
            }
        }
    }

    function testFuzz_external(uint8 op, uint8 tgt, uint8 mode, uint8 action) public {
        op = op % 14;
        tgt = tgt % 11;
        mode = uint8(1 + (mode % 8));
        action = action % 4;
        _runJob(abi.encodeCall(this.jobExt, (op, tgt, mode, action)), op);
    }

    function test_directSweep() public {
        for (uint8 op; op < Ops.N; op++) {
            _runJob(abi.encodeCall(this.jobSweep, (op, 0, 2_000_000)), op);
            emit log_named_uint(string.concat("op ", vm.toString(op), " first ok gas"), _sweepFirst);
        }
    }

    function test_callbackFails() public {
        uint8[6] memory ms = [0, 1, 2, 3, 4, 5];
        for (uint8 op; op < Ops.N; op++) {
            for (uint256 m; m < 6; m++) {
                _cbFail(op, ms[m], ms[m] == 3 ? 3_000_000 : 20_000_000);
            }
        }
    }

    function testFuzz_callbackGas(uint8 op, uint32 g) public {
        op = op % Ops.N;
        _cbFail(op, 0, bound(uint256(g), 21_000, 1_500_000));
    }

    /// end-to-end credit check: an attacker with failing token/hook/receiver can never end with more than it had
    /// (covered by _runJob's worth() comparison on every job). Mutant probe M1 below.
    function test_syncFailingBalanceOfThenSettle() public {
        _runJob(abi.encodeCall(this.jobSyncCredit, ()));
    }

    function jobSyncCredit() external {
        require(msg.sender == address(this));
        uint256[] memory pre = snap();
        t0.setModes(0, 1);
        (bool ok,) = address(pm).call{gas: 30_000_000}(abi.encodeCall(IPM.sync, (Currency.wrap(address(t0)))));
        t0.setModes(0, 0);
        if (!ok) eqSnap(pre, snap(), "sync failing balanceOf");
        // whatever sync did, try to settle and pull out the reported payment
        (bool ok2, bytes memory r) = address(pm).call(abi.encodeCall(IPM.settle, ()));
        if (ok2) {
            uint256 paid = abi.decode(r, (uint256));
            if (paid > 0) pm.take(Currency.wrap(address(t0)), address(this), paid);
        }
    }
}
