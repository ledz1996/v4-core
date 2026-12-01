// SPDX-License-Identifier: UNLICENSED
// cycle 047 / lifecycle-probe, Part B: scripted lifecycle sequences against this checkout's PoolManager,
// run in one eth_call with state override on each network. Returns a digest of transient slots,
// deltas, balances and gas at marked points.
pragma solidity 0.8.26;

import {Currency} from "../src/types/Currency.sol";

interface IPMx {
    function unlock(bytes calldata) external returns (bytes memory);
    function sync(Currency) external;
    function settle() external payable returns (uint256);
    function take(Currency, address, uint256) external;
    function mint(address, uint256, uint256) external;
    function burn(address, uint256, uint256) external;
    function exttload(bytes32) external view returns (bytes32);
    function balanceOf(address, uint256) external view returns (uint256);
}

/// minimal token: balances at slot 0 (set by state override)
contract MiniToken {
    mapping(address => uint256) public balanceOf;

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract Driver {
    IPMx public immutable pm;
    address public immutable tok;

    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    Currency constant NATIVE = Currency.wrap(address(0));

    // digest kept in memory via a storage-free buffer: we use a storage array for simplicity (eth_call discards it)
    uint256[] dg;
    // gas words are recorded separately so state fields can be compared exactly
    uint256[] gs;
    uint256 public broken; // 1: emulate a broken engine where a reverted subcall's delta write survives

    constructor(address p, address t) {
        pm = IPMx(p);
        tok = t;
    }

    receive() external payable {}

    function _d(Currency c) internal view returns (uint256) {
        return uint256(pm.exttload(keccak256(abi.encode(address(this), c))));
    }

    function mark(uint256 tag) public {
        uint256 g = gasleft();
        dg.push(0xF0000000 + tag);
        dg.push(uint256(pm.exttload(LOCK)));
        dg.push(uint256(pm.exttload(COUNT)));
        dg.push(uint256(pm.exttload(RES)));
        dg.push(uint256(pm.exttload(CUR)));
        dg.push(_d(NATIVE));
        dg.push(_d(Currency.wrap(tok)));
        dg.push(address(pm).balance);
        dg.push(MiniToken(tok).balanceOf(address(pm)));
        dg.push(address(this).balance);
        dg.push(MiniToken(tok).balanceOf(address(this)));
        dg.push(pm.balanceOf(address(this), uint256(uint160(tok))));
        gs.push(0xF0000000 + tag);
        gs.push(g);
    }

    // ------------------------------------------------------------------ entry
    function runAll() external payable returns (uint256[] memory state, uint256[] memory gas) {
        mark(0);
        pm.unlock(abi.encode(uint256(1)));
        mark(90); // after first unlock (tx-internal boundary)
        // second unlock: synced slots left by the first unlock are still visible (transient, same tx)
        pm.unlock(abi.encode(uint256(2)));
        mark(99);
        // gas forwarding probe outside unlock
        _gasProbe(100);
        state = dg;
        gas = gs;
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm), "pm");
        uint256 which = abi.decode(data, (uint256));
        if (which == 1) _seq1();
        else _seq2();
        return "";
    }

    function _try(bytes memory c, uint256 g) internal returns (bool ok) {
        (ok,) = address(this).call{gas: g}(c);
    }

    function _seq1() internal {
        mark(1);
        // A: settle with value succeeds inside a subcall that then reverts
        _try(abi.encodeCall(this.subSettleNative, (10, 0)), gasleft() - 50_000);
        mark(2);
        // B: same, the subcall runs out of gas at several allowances
        uint256[6] memory al = [uint256(3_000), 8_000, 15_000, 30_000, 60_000, 200_000];
        for (uint256 i; i < 6; i++) {
            _try(abi.encodeCall(this.subSettleNative, (10, 1)), al[i]);
            mark(10 + i);
        }
        // C: take that reverts after the delta write (token and native)
        _try(abi.encodeCall(this.subTake, (Currency.wrap(tok), 10)), gasleft() - 50_000);
        mark(20);
        _try(abi.encodeCall(this.subTake, (NATIVE, 10)), gasleft() - 50_000);
        mark(21);
        // D: sync, reverted settle, real settle
        pm.sync(Currency.wrap(tok));
        mark(30);
        _try(abi.encodeCall(this.subPaySettle, (7)), gasleft() - 50_000);
        mark(31);
        MiniToken(tok).transfer(address(pm), 7);
        pm.settle();
        mark(32);
        pm.take(Currency.wrap(tok), address(this), 7);
        mark(33);
        // E: mint then reverted burn, then real burn
        pm.mint(address(this), uint256(uint160(tok)), 10);
        mark(40);
        _try(abi.encodeCall(this.subBurn, (10)), gasleft() - 50_000);
        mark(41);
        pm.burn(address(this), uint256(uint160(tok)), 10);
        mark(42);
        // F: nested frames each reverting independently (mask selects which levels revert)
        uint256[4] memory masks = [uint256(0x0), 0x5, 0xA, 0xF];
        for (uint256 i; i < 4; i++) {
            _try(abi.encodeCall(this.nest, (0, 4, masks[i])), gasleft() - 50_000);
            mark(50 + i);
            _squareNative();
            mark(60 + i);
        }
        // G: all-but-one-64th to a subcall that burns it, then continue with pm steps
        _gasProbe(70);
        pm.sync(NATIVE);
        pm.settle{value: 3}();
        pm.take(NATIVE, address(this), 3);
        mark(75);
        // leave a token sync pending on purpose (no settle) so the second unlock sees it
        pm.sync(Currency.wrap(tok));
        mark(80);
    }

    function _seq2() internal {
        mark(91);
        // stale synced reserves from the first unlock: settle without a new sync
        (bool ok, bytes memory r) = address(pm).call(abi.encodeCall(IPMx.settle, ()));
        dg.push(ok ? 1 : 0);
        dg.push(ok ? abi.decode(r, (uint256)) : uint256(bytes32(r.length >= 4 ? bytes4(r) : bytes4(0))));
        mark(92);
        (ok,) = address(pm).call{value: 1}(abi.encodeCall(IPMx.settle, ()));
        dg.push(ok ? 1 : 0);
        mark(93);
        _squareNative();
        int256 dt = int256(_d(Currency.wrap(tok)));
        if (dt > 0) pm.take(Currency.wrap(tok), address(this), uint256(dt));
        mark(94);
    }

    function _squareNative() internal {
        int256 dn = int256(_d(NATIVE));
        if (dn > 0) pm.take(NATIVE, address(this), uint256(dn));
        if (dn < 0) {
            pm.sync(NATIVE);
            pm.settle{value: uint256(-dn)}();
        }
    }

    function _gasProbe(uint256 tag) internal {
        uint256 g0 = gasleft();
        (bool ok,) = address(this).call(abi.encodeCall(this.burn, ()));
        uint256 g1 = gasleft();
        gs.push(0xE0000000 + tag);
        gs.push(g0);
        gs.push(g1);
        dg.push(ok ? 1 : 0);
        mark(tag + 1);
    }

    // ------------------------------------------------------------------ sub frames (self-calls)
    function subSettleNative(uint256 v, uint256 burnAfter) external {
        require(msg.sender == address(this));
        pm.sync(NATIVE);
        pm.settle{value: v}();
        if (burnAfter == 1) {
            assembly { for {} 1 {} { mstore(0, gas()) } }
        }
        revert("sub");
    }

    function subTake(Currency c, uint256 a) external {
        require(msg.sender == address(this));
        pm.take(c, address(this), a);
        revert("sub");
    }

    function subPaySettle(uint256 a) external {
        require(msg.sender == address(this));
        MiniToken(tok).transfer(address(pm), a);
        pm.settle();
        revert("sub");
    }

    function subBurn(uint256 a) external {
        require(msg.sender == address(this));
        pm.burn(address(this), uint256(uint160(tok)), a);
        revert("sub");
    }

    function nest(uint256 lvl, uint256 depth, uint256 mask) external {
        require(msg.sender == address(this));
        pm.sync(NATIVE);
        pm.settle{value: 1 + lvl}();
        if (lvl + 1 < depth) {
            (bool ok,) = address(this).call(abi.encodeCall(this.nest, (lvl + 1, depth, mask)));
            ok;
        }
        if ((mask >> lvl) & 1 == 1) revert("lvl");
    }

    function burn() external pure {
        assembly { invalid() }
    }
}
