// SPDX-License-Identifier: UNLICENSED
// cycle 049 / arc-callfrom-frames. Step 1 (identity).
//
// IdentityX is the attacker contract X. The eth_call is made with from = V (a victim EOA with no code) and
// to = X: "V only called X". X tries to reach the PoolManager, or a recorder, with a msg.sender it does not
// control, through every function of the two allowlisted contracts that reaches the CallFrom precompile, and by
// calling the precompile itself. Every attempt runs in a sandbox self-call that reverts with a row.
//
// attempt id: family | payload << 8 | a << 16 | b << 24 | c << 32
//   family 0  through an allowlisted contract: a = entry, b = reach
//       entry 0 Memo.memo 1 aggregate 2 aggregate3(strict) 3 blockAndAggregate 4 tryAggregate(true)
//             5 tryBlockAndAggregate(true) 6 tryAggregate(false) 7 aggregate3(allowFailure) 8 tryBlockAndAggregate(false)
//       reach 0 CALL 1 DELEGATECALL 2 CALLCODE 3 STATICCALL 4 nested through the same contract and entry
//             5 nested through the other allowlisted contract
//   family 1  the precompile directly: a = sender (0 tx.origin 1 X 2 Memo 3 Multicall3From 4 PoolManager 5 recorder
//             6 0xdead 7 VICTIM), b = scheme (0 CALL 1 DELEGATECALL 2 CALLCODE 3 STATICCALL)
//   family 2  through Fwd placed at the Multicall3From address (hypothetical, only with that override):
//             a = sender (as family 1), b = scheme, c = value in wei
//   family 3  the real entry points with value attached: a = entry, c = value in wei
// VICTIM is a fixed scratch EOA. In the identity run the eth_call is from VICTIM (tx.origin == VICTIM); in the
// "no victim call" run it is from another EOA.
// payload 0 rec.poke() 1 pm.transfer(X,0,7) 2 pm.approve(X,0,11) 3 pm.setOperator(X,true)
//         4 pm.transferFrom(VICTIM,X,0,5) 5 [inside X's own unlock] pm.burn(V,0,3) then pm.take(native,X,3)
//         6 pm.unlock("") 7 [inside X's own unlock] pm.mint(X,0,9)
// row (14 words): id, okMask (bit k = leg k returned ok), retlen and head of the last leg, rec.n, rec.last,
//   claim(VICTIM,0), allowance(VICTIM,X,0), isOperator(VICTIM,X), claim(X,0), X native balance, pm native balance,
//   delta(VICTIM,native), delta(X,native)
pragma solidity 0.8.26;

import "./Addrs.sol";
import {IPMx, IMC, IMemo, ICF, IRec} from "./Driver.sol";

/// placed at an allowlisted address in hypothetical runs: lets the caller choose sender, scheme and value
contract Fwd {
    function fwd(address sender, address target, bytes calldata data, uint256 scheme, uint256 value, uint256 g)
        external
        payable
        returns (bool ok, bytes memory raw)
    {
        bytes memory cd = abi.encodeCall(ICF.callFrom, (sender, target, data));
        if (g == 0) g = gasleft();
        if (scheme == 0) {
            (ok, raw) = CF.call{value: value, gas: g}(cd);
        } else if (scheme == 1) {
            (ok, raw) = CF.delegatecall{gas: g}(cd);
        } else if (scheme == 2) {
            address cf = CF;
            assembly {
                ok := callcode(g, cf, value, add(cd, 32), mload(cd), 0, 0)
                raw := mload(0x40)
                mstore(raw, returndatasize())
                returndatacopy(add(raw, 32), 0, returndatasize())
                mstore(0x40, add(add(raw, 32), and(add(returndatasize(), 31), not(31))))
            }
        } else {
            (ok, raw) = CF.staticcall{gas: g}(cd);
        }
    }
}

/// NEGATIVE CONTROL ONLY: Multicall3From's five CallFrom entry points with tx.origin as the sender
contract EvilMC {
    function _cf(address target, bytes calldata data) internal returns (bool success, bytes memory ret) {
        (bool ok, bytes memory raw) = CF.call(abi.encodeCall(ICF.callFrom, (tx.origin, target, data)));
        if (ok) {
            (success, ret) = abi.decode(raw, (bool, bytes));
        } else {
            ret = raw;
        }
    }

    function _bubble(bytes memory r) internal pure {
        assembly {
            revert(add(r, 32), mload(r))
        }
    }

    function aggregate(IMC.Call[] calldata calls) external returns (uint256 blockNumber, bytes[] memory returnData) {
        blockNumber = block.number;
        returnData = new bytes[](calls.length);
        for (uint256 i; i < calls.length; ++i) {
            (bool s, bytes memory r) = _cf(calls[i].target, calls[i].callData);
            if (!s) _bubble(r);
            returnData[i] = r;
        }
    }

    function aggregate3(IMC.Call3[] calldata calls) external returns (IMC.Result[] memory returnData) {
        returnData = new IMC.Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) {
            (bool s, bytes memory r) = _cf(calls[i].target, calls[i].callData);
            returnData[i] = IMC.Result(s, r);
            if (!calls[i].allowFailure && !s) _bubble(r);
        }
    }

    function tryAggregate(bool requireSuccess, IMC.Call[] calldata calls)
        public
        returns (IMC.Result[] memory returnData)
    {
        returnData = new IMC.Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) {
            (bool s, bytes memory r) = _cf(calls[i].target, calls[i].callData);
            if (requireSuccess && !s) _bubble(r);
            returnData[i] = IMC.Result(s, r);
        }
    }

    function blockAndAggregate(IMC.Call[] calldata calls) external returns (uint256, bytes32, IMC.Result[] memory) {
        return (block.number, blockhash(block.number), tryAggregate(true, calls));
    }

    function tryBlockAndAggregate(bool requireSuccess, IMC.Call[] calldata calls)
        external
        returns (uint256, bytes32, IMC.Result[] memory)
    {
        return (block.number, blockhash(block.number), tryAggregate(requireSuccess, calls));
    }
}

contract IdentityX {
    uint256 constant ROW = 14;
    uint256 constant BAD = 0xBAD0BAD0;
    /// gas cap of one leg: rejected static and non-CALL legs burn everything they are given
    uint256 constant LEG = 150_000;

    receive() external payable {}

    function run(uint256[] calldata ids, uint256 g) external returns (uint256[] memory out) {
        out = new uint256[](ids.length * ROW);
        for (uint256 k; k < ids.length; k++) {
            (bool ok, bytes memory r) = address(this).call{gas: g}(abi.encodeCall(this.one, (ids[k])));
            uint256 base = k * ROW;
            if (!ok && r.length == ROW * 32) {
                for (uint256 i; i < ROW; i++) {
                    uint256 w;
                    assembly ("memory-safe") {
                        w := mload(add(add(r, 32), mul(i, 32)))
                    }
                    out[base + i] = w;
                }
            } else {
                out[base] = ids[k];
                out[base + 1] = BAD;
                out[base + 2] = r.length;
                out[base + 3] = _head(r);
                out[base + 4] = ok ? 1 : 0;
            }
        }
    }

    function one(uint256 id) external {
        uint256 p = (id >> 8) & 0xff;
        if (p == 5 || p == 7) {
            (bool ok, bytes memory r) = PM.call(abi.encodeCall(IPMx.unlock, (abi.encode(id))));
            if (ok) r = abi.encode(id, BAD);
            assembly {
                revert(add(r, 32), mload(r))
            }
        }
        _attemptAndRevert(id);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == PM, "cb");
        _attemptAndRevert(abi.decode(data, (uint256)));
        return "";
    }

    function _head(bytes memory r) internal pure returns (uint256 h) {
        uint256 len = r.length;
        if (len == 0) return 0;
        uint256 w0;
        assembly ("memory-safe") {
            w0 := mload(add(r, 32))
        }
        if (len < 32) return (w0 >> (8 * (32 - len))) << (8 * (32 - len));
        if (len >= 100 && (w0 >> 224) == 0x08c379a0) {
            assembly ("memory-safe") {
                h := mload(add(r, 100))
            }
            return h;
        }
        return w0;
    }

    function _calls(uint256 p) internal view returns (IMC.Call[] memory c) {
        address me = address(this);
        if (p == 5) {
            c = new IMC.Call[](2);
            c[0] = IMC.Call(PM, abi.encodeCall(IPMx.burn, (VICTIM, 0, 3)));
            c[1] = IMC.Call(PM, abi.encodeCall(IPMx.take, (address(0), me, 3)));
            return c;
        }
        c = new IMC.Call[](1);
        if (p == 0) c[0] = IMC.Call(REC, abi.encodeCall(IRec.poke, ()));
        else if (p == 1) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.transfer, (me, 0, 7)));
        else if (p == 2) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.approve, (me, 0, 11)));
        else if (p == 3) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.setOperator, (me, true)));
        else if (p == 4) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.transferFrom, (VICTIM, me, 0, 5)));
        else if (p == 6) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.unlock, ("")));
        else if (p == 7) c[0] = IMC.Call(PM, abi.encodeCall(IPMx.mint, (me, 0, 9)));
        else revert("payload");
    }

    /// calldata for one entry of an allowlisted contract; Memo takes one call per invocation
    function _entry(uint256 e, IMC.Call[] memory c) internal pure returns (address dst, bytes[] memory cds) {
        if (e == 0) {
            cds = new bytes[](c.length);
            for (uint256 i; i < c.length; i++) {
                cds[i] = abi.encodeCall(IMemo.memo, (c[i].target, c[i].callData, bytes32(uint256(1)), hex"01"));
            }
            return (MEMO, cds);
        }
        cds = new bytes[](1);
        dst = MC;
        if (e == 1) {
            cds[0] = abi.encodeCall(IMC.aggregate, (c));
        } else if (e == 2 || e == 7) {
            IMC.Call3[] memory c3 = new IMC.Call3[](c.length);
            for (uint256 i; i < c.length; i++) {
                c3[i] = IMC.Call3(c[i].target, e == 7, c[i].callData);
            }
            cds[0] = abi.encodeCall(IMC.aggregate3, (c3));
        } else if (e == 3) {
            cds[0] = abi.encodeCall(IMC.blockAndAggregate, (c));
        } else if (e == 4 || e == 6) {
            cds[0] = abi.encodeCall(IMC.tryAggregate, (e == 4, c));
        } else if (e == 5 || e == 8) {
            cds[0] = abi.encodeCall(IMC.tryBlockAndAggregate, (e == 5, c));
        } else {
            revert("entry");
        }
    }

    function _sender(uint256 a) internal view returns (address) {
        if (a == 0) return tx.origin;
        if (a == 1) return address(this);
        if (a == 2) return MEMO;
        if (a == 3) return MC;
        if (a == 4) return PM;
        if (a == 5) return REC;
        if (a == 7) return VICTIM;
        return address(0xdead);
    }

    function _scheme(address dst, bytes memory cd, uint256 scheme) internal returns (bool ok, bytes memory r) {
        if (scheme == 0) {
            (ok, r) = dst.call{gas: LEG}(cd);
        } else if (scheme == 1) {
            (ok, r) = dst.delegatecall{gas: LEG}(cd);
        } else if (scheme == 2) {
            assembly {
                ok := callcode(150000, dst, 0, add(cd, 32), mload(cd), 0, 0)
                r := mload(0x40)
                mstore(r, returndatasize())
                returndatacopy(add(r, 32), 0, returndatasize())
                mstore(0x40, add(add(r, 32), and(add(returndatasize(), 31), not(31))))
            }
        } else {
            (ok, r) = dst.staticcall{gas: LEG}(cd);
        }
    }

    function _attemptAndRevert(uint256 id) internal {
        uint256 fam = id & 0xff;
        uint256 a = (id >> 16) & 0xff;
        uint256 b = (id >> 24) & 0xff;
        uint256 okMask;
        bytes memory last;
        IMC.Call[] memory c = _calls((id >> 8) & 0xff);
        if (fam == 0) {
            (address dst, bytes[] memory cds) = _entry(a, c);
            for (uint256 i; i < cds.length; i++) {
                bool ok;
                if (b <= 3) {
                    (ok, last) = _scheme(dst, cds[i], b);
                } else {
                    // wrap (dst, cd) in one more entry: the same one (b == 4) or the other contract's (b == 5)
                    IMC.Call[] memory w = new IMC.Call[](1);
                    w[0] = IMC.Call(dst, cds[i]);
                    (address d2, bytes[] memory cds2) = _entry(b == 4 ? a : (a == 0 ? 1 : 0), w);
                    (ok, last) = d2.call{gas: LEG}(cds2[0]);
                }
                if (ok) okMask |= 1 << i;
            }
        } else if (fam == 1) {
            for (uint256 i; i < c.length; i++) {
                (bool ok, bytes memory r) =
                    _scheme(CF, abi.encodeCall(ICF.callFrom, (_sender(a), c[i].target, c[i].callData)), b);
                last = r;
                if (ok) okMask |= 1 << i;
            }
        } else if (fam == 3) {
            // value sent to the real entry points (they are non-payable)
            (address dst, bytes[] memory cds) = _entry(a, c);
            for (uint256 i; i < cds.length; i++) {
                bool ok;
                (ok, last) = dst.call{value: (id >> 32) & 0xffff, gas: LEG}(cds[i]);
                if (ok) okMask |= 1 << i;
            }
        } else {
            uint256 value = (id >> 32) & 0xffff;
            for (uint256 i; i < c.length; i++) {
                (bool ok, bytes memory r) = MC.call{value: value, gas: LEG}(
                    abi.encodeCall(Fwd.fwd, (_sender(a), c[i].target, c[i].callData, b, value, 0))
                );
                if (ok) {
                    okMask |= 1 << (8 + i); // the forwarder itself returned
                    (bool ok2, bytes memory raw) = abi.decode(r, (bool, bytes));
                    last = raw;
                    if (ok2) {
                        okMask |= 1 << (16 + i); // the precompile call returned ok
                        if (raw.length >= 64) {
                            (bool s, bytes memory ret) = abi.decode(raw, (bool, bytes));
                            last = ret;
                            if (s) okMask |= 1 << i; // the child succeeded
                        }
                    }
                } else {
                    last = r;
                }
            }
        }
        _row(id, okMask, last);
    }

    function _row(uint256 id, uint256 okMask, bytes memory last) internal view {
        uint256[] memory w = new uint256[](ROW);
        address me = address(this);
        w[0] = id;
        w[1] = okMask;
        w[2] = last.length;
        w[3] = _head(last);
        w[4] = IRec(REC).n();
        w[5] = uint160(IRec(REC).last());
        w[6] = IPMx(PM).balanceOf(VICTIM, 0);
        w[7] = IPMx(PM).allowance(VICTIM, me, 0);
        w[8] = IPMx(PM).isOperator(VICTIM, me) ? 1 : 0;
        w[9] = IPMx(PM).balanceOf(me, 0);
        w[10] = me.balance;
        w[11] = PM.balance;
        bytes32[] memory s = new bytes32[](2);
        s[0] = keccak256(abi.encode(VICTIM, address(0)));
        s[1] = keccak256(abi.encode(me, address(0)));
        bytes32[] memory v = IPMx(PM).exttload(s);
        w[12] = uint256(v[0]);
        w[13] = uint256(v[1]);
        assembly {
            revert(add(w, 32), mul(14, 32))
        }
    }
}
