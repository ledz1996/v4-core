// SPDX-License-Identifier: UNLICENSED
// cycle 051 / arc-callfrom-transient-rollback: driver of cycle 050 arc-callfrom-rollback-digests (read in full), plus op 0x11
// (S3 probe: settle() then take(cur, this, credit)).
//
// The Driver's runtime is placed with an eth_call state override AT THE ATTACKER'S OWN EOA ADDRESS (ATT), which is
// also the `from` of the eth_call. That models an attacker EOA with an EIP-7702 delegation: tx.origin has code,
// so (a) tx.origin can call Multicall3From / Memo from its own frame (msg.sender == tx.origin, the only sender
// CallFrom accepts besides the allowlisted contract itself) and (b) the PoolManager's unlock callback, which goes
// to msg.sender == tx.origin, has code to run.
//
// A run is a list of byte programs. Each program runs in its own sandbox self-call that always reverts with its
// records, so programs do not see each other's state. Records travel only through return data and revert data.
//
// Program bytes (big-endian operands), "simple" ops make one low-level call and push [T_ACT, op, ok, head]:
//   01 cur:1                 pm.sync(cur)                 cur: 0 native, 1 token, 2 Arc native face, 3 this (ATT)
//   02 val:16                pm.settle{value: val}()
//   03 cur:1 to:1 amt:16     pm.take(cur, to==0 ? this : B, amt)
//   04 cur:1 amt:16          pm.mint(this, id(cur), amt)
//   05 cur:1 amt:16          pm.burn(this, id(cur), amt)
//   06 cur:1 amt:16          pm.clear(cur, amt)
//   07 amt:16                tok.transfer(pm, amt)
//   08 cur:1 amt:16          pm.transfer(B, id(cur), amt)                 (ERC-6909)
//   09 cur:1 amt:16          pm.approve(B, id(cur), amt)
//   0a flag:1                pm.setOperator(B, flag)
//   0b                       rec.poke()
//   0c len:2 prog            pm.unlock(prog)      (callback = this.unlockCallback(prog); returns records as bytes)
//   0d amt:16                tok.mint(this, amt)
//   0e slot:32 val:32        pm.poke(slot, val)   (exists only in the deliberately broken manager: negative control)
//   0f len:2 prog            this.child(prog)     (wrapper child; returns records raw)
//   10 cur:1 amt:16          pm.transferFrom(this, B, id(cur), amt)
//   11 cur:1                 S3: c = pm.settle(); pm.take(cur, this, c); pushes [T_ACT, 0x11, ok, c] (c = 2^256-1 if settle fails)
// control ops:
//   20 n:4 burnTo:4          FIN: end this frame now: pad the returned payload to n bytes, burn gas down to burnTo
//                            (0 = no burn), return
//   21                       REVP: end this frame by reverting with the records
//   22                       COMPACT: marks push keccak256(digest) instead of the 29 digest words
//   23 id:2                  MARK: push [T_MARK, id, digest...]
//   24                       INVALID (burn all gas of this frame)
//   25                       revert("x")
//   26 len:2 prog            SETSTATIC: store prog; this.balanceOf(address) runs it (used through pm.sync(this))
//   30 entry:1 gas:4 op...   VIA: route ONE simple op through an allowlisted contract and CallFrom.
//                            entry 0 Multicall3From.tryAggregate(false) 1 aggregate3(allowFailure) 2 Memo.memo
//                            3 aggregate 4 blockAndAggregate 5 tryBlockAndAggregate(false). gas 0 = all.
//                            pushes [T_VIA, entry, gas, ok, success, innerLen, head, gasAfter] and splices the child's records
//   32 gas:4 op...           LIMIT: the simple op that follows runs with a gas cap
//   31 gas:4 len:2 prog      STATICSELF: STATICCALL this.child(prog) with gas (0 = all)
pragma solidity 0.8.26;

import "./Addrs.sol";

interface IPMx {
    function unlock(bytes calldata) external returns (bytes memory);
    function sync(address) external;
    function settle() external payable returns (uint256);
    function take(address, address, uint256) external;
    function clear(address, uint256) external;
    function mint(address, uint256, uint256) external;
    function burn(address, uint256, uint256) external;
    function exttload(bytes32[] calldata) external view returns (bytes32[] memory);
    function balanceOf(address, uint256) external view returns (uint256);
    function allowance(address, address, uint256) external view returns (uint256);
    function isOperator(address, address) external view returns (bool);
    function transfer(address, uint256, uint256) external returns (bool);
    function transferFrom(address, address, uint256, uint256) external returns (bool);
    function approve(address, uint256, uint256) external returns (bool);
    function setOperator(address, bool) external returns (bool);
    function poke(bytes32, bytes32) external;
}

interface IERC20x {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
    function mint(address, uint256) external;
}

interface IMC {
    struct Call {
        address target;
        bytes callData;
    }

    struct Call3 {
        address target;
        bool allowFailure;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function aggregate(Call[] calldata calls) external returns (uint256 blockNumber, bytes[] memory returnData);
    function aggregate3(Call3[] calldata calls) external returns (Result[] memory returnData);
    function blockAndAggregate(Call[] calldata calls) external returns (uint256, bytes32, Result[] memory);
    function tryAggregate(bool requireSuccess, Call[] calldata calls) external returns (Result[] memory);
    function tryBlockAndAggregate(bool requireSuccess, Call[] calldata calls)
        external
        returns (uint256, bytes32, Result[] memory);
}

interface IMemo {
    function memo(address target, bytes calldata data, bytes32 memoId, bytes calldata memoData) external;
}

interface ICF {
    function callFrom(address sender, address target, bytes calldata data) external returns (bool, bytes memory);
}

interface IRec {
    function poke() external returns (address);
    function n() external view returns (uint256);
    function last() external view returns (address);
}

/// ordinary ERC-20 stand-in (attacker-deployed; only used to have a second currency in the digest)
contract MiniToken {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// records the msg.sender it sees
contract Rec {
    address public last;
    uint256 public n;

    function poke() external returns (address) {
        last = msg.sender;
        n++;
        return msg.sender;
    }

    function who() external view returns (address) {
        return msg.sender;
    }
}

contract Driver {
    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;

    uint256 constant MAGIC = 0x4352414d4534392d;
    uint256 constant T_MARK = 0xD16E5700000001;
    uint256 constant T_ACT = 0xAC7000000000002;
    uint256 constant T_VIA = 0x71A000000000003;
    uint256 constant T_BEG = 0xBE6000000000004;
    uint256 constant T_END = 0xE2D000000000005;
    uint256 constant T_CASE = 0xCA5E00000000006;
    uint256 constant NDIG = 29;

    bytes internal sProg; // program for the static test

    struct Buf {
        uint256[] w;
        uint256 n;
        bool compact;
    }

    receive() external payable {}

    // ------------------------------------------------------------------ buffer
    function _new(uint256 cap) internal pure returns (Buf memory b) {
        b.w = new uint256[](cap);
    }

    function _push(Buf memory b, uint256 v) internal pure {
        b.w[b.n++] = v;
    }

    function _payload(Buf memory b) internal pure returns (bytes memory) {
        uint256[] memory w = b.w;
        uint256 n = b.n;
        assembly ("memory-safe") {
            mstore(w, n)
        }
        return abi.encode(MAGIC, w);
    }

    /// r is either a raw payload or (wrapped) an abi-encoded `bytes` holding a payload. Appends its words.
    function _splice(Buf memory b, bytes memory r, bool wrapped) internal pure {
        if (wrapped) {
            if (r.length < 64) return;
            uint256 w0;
            uint256 len;
            assembly ("memory-safe") {
                w0 := mload(add(r, 32))
                len := mload(add(r, 64))
            }
            if (w0 != 32 || len > r.length - 64) return;
            r = abi.decode(r, (bytes));
        }
        if (r.length < 96) return;
        uint256 mg;
        assembly ("memory-safe") {
            mg := mload(add(r, 32))
        }
        if (mg != MAGIC) return;
        (, uint256[] memory w) = abi.decode(r, (uint256, uint256[]));
        _push(b, T_BEG);
        for (uint256 i; i < w.length; i++) _push(b, w[i]);
        _push(b, T_END);
    }

    /// first word of return data; for Error(string) the first 32 bytes of the string; short data left-aligned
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

    function _u(bytes calldata p, uint256 i, uint256 len) internal pure returns (uint256 v) {
        for (uint256 k; k < len; k++) {
            v = (v << 8) | uint8(p[i + k]);
        }
    }

    function _cur(uint256 c) internal view returns (address) {
        if (c == 0) return address(0);
        if (c == 1) return TOK;
        if (c == 2) return FACE;
        return address(this);
    }

    function _dslot(address who, address cur) internal pure returns (bytes32) {
        return keccak256(abi.encode(who, cur));
    }

    // ------------------------------------------------------------------ digest
    function _digest() internal view returns (uint256[] memory d) {
        d = new uint256[](NDIG);
        address me = address(this);
        {
            bytes32[] memory s = new bytes32[](12);
            s[0] = LOCK;
            s[1] = COUNT;
            s[2] = CUR;
            s[3] = RES;
            s[4] = _dslot(me, address(0));
            s[5] = _dslot(me, TOK);
            s[6] = _dslot(me, FACE);
            s[7] = _dslot(B, address(0));
            s[8] = _dslot(B, TOK);
            s[9] = _dslot(MC, address(0));
            s[10] = _dslot(MEMO, address(0));
            s[11] = _dslot(MC, TOK);
            bytes32[] memory v = IPMx(PM).exttload(s);
            for (uint256 i; i < 12; i++) {
                d[i] = uint256(v[i]);
            }
        }
        d[12] = PM.balance;
        d[13] = me.balance;
        d[14] = B.balance;
        d[15] = IERC20x(FACE).balanceOf(PM);
        d[16] = IERC20x(FACE).balanceOf(me);
        d[17] = IERC20x(TOK).balanceOf(PM);
        d[18] = IERC20x(TOK).balanceOf(me);
        d[19] = IERC20x(TOK).balanceOf(B);
        d[20] = IPMx(PM).balanceOf(me, 0);
        d[21] = IPMx(PM).balanceOf(me, uint160(TOK));
        d[22] = IPMx(PM).balanceOf(B, 0);
        d[23] = IPMx(PM).balanceOf(B, uint160(TOK));
        d[24] = IPMx(PM).allowance(me, B, uint160(TOK));
        d[25] = IPMx(PM).isOperator(me, B) ? 1 : 0;
        d[26] = IRec(REC).n();
        d[27] = uint160(IRec(REC).last());
        d[28] = IPMx(PM).balanceOf(me, uint160(FACE));
    }

    function _mark(Buf memory b, uint256 id) internal view {
        uint256[] memory d = _digest();
        _push(b, T_MARK);
        _push(b, id);
        if (b.compact) {
            _push(b, uint256(keccak256(abi.encodePacked(d))));
        } else {
            for (uint256 i; i < NDIG; i++) {
                _push(b, d[i]);
            }
        }
    }

    // ------------------------------------------------------------------ ops
    function _enc(bytes calldata p, uint256 i)
        internal
        view
        returns (address t, bytes memory cd, uint256 val, uint256 j)
    {
        uint256 op = uint8(p[i]);
        t = PM;
        if (op == 0x01) {
            cd = abi.encodeCall(IPMx.sync, (_cur(uint8(p[i + 1]))));
            j = i + 2;
        } else if (op == 0x02) {
            val = _u(p, i + 1, 16);
            cd = abi.encodeCall(IPMx.settle, ());
            j = i + 17;
        } else if (op == 0x03) {
            cd = abi.encodeCall(
                IPMx.take, (_cur(uint8(p[i + 1])), uint8(p[i + 2]) == 0 ? address(this) : B, _u(p, i + 3, 16))
            );
            j = i + 19;
        } else if (op == 0x04) {
            cd = abi.encodeCall(IPMx.mint, (address(this), uint160(_cur(uint8(p[i + 1]))), _u(p, i + 2, 16)));
            j = i + 18;
        } else if (op == 0x05) {
            cd = abi.encodeCall(IPMx.burn, (address(this), uint160(_cur(uint8(p[i + 1]))), _u(p, i + 2, 16)));
            j = i + 18;
        } else if (op == 0x06) {
            cd = abi.encodeCall(IPMx.clear, (_cur(uint8(p[i + 1])), _u(p, i + 2, 16)));
            j = i + 18;
        } else if (op == 0x07) {
            t = TOK;
            cd = abi.encodeCall(IERC20x.transfer, (PM, _u(p, i + 1, 16)));
            j = i + 17;
        } else if (op == 0x08) {
            cd = abi.encodeCall(IPMx.transfer, (B, uint160(_cur(uint8(p[i + 1]))), _u(p, i + 2, 16)));
            j = i + 18;
        } else if (op == 0x09) {
            cd = abi.encodeCall(IPMx.approve, (B, uint160(_cur(uint8(p[i + 1]))), _u(p, i + 2, 16)));
            j = i + 18;
        } else if (op == 0x0a) {
            cd = abi.encodeCall(IPMx.setOperator, (B, uint8(p[i + 1]) != 0));
            j = i + 2;
        } else if (op == 0x0b) {
            t = REC;
            cd = abi.encodeCall(IRec.poke, ());
            j = i + 1;
        } else if (op == 0x0c) {
            uint256 len = _u(p, i + 1, 2);
            cd = abi.encodeCall(IPMx.unlock, (p[i + 3:i + 3 + len]));
            j = i + 3 + len;
        } else if (op == 0x0d) {
            t = TOK;
            cd = abi.encodeCall(IERC20x.mint, (address(this), _u(p, i + 1, 16)));
            j = i + 17;
        } else if (op == 0x0e) {
            cd = abi.encodeCall(IPMx.poke, (bytes32(_u(p, i + 1, 32)), bytes32(_u(p, i + 33, 32))));
            j = i + 65;
        } else if (op == 0x0f) {
            uint256 len = _u(p, i + 1, 2);
            t = address(this);
            cd = abi.encodeCall(this.child, (p[i + 3:i + 3 + len]));
            j = i + 3 + len;
        } else if (op == 0x10) {
            cd = abi.encodeCall(
                IPMx.transferFrom, (address(this), B, uint160(_cur(uint8(p[i + 1]))), _u(p, i + 2, 16))
            );
            j = i + 18;
        } else {
            revert("op");
        }
    }

    function _via(bytes calldata p, uint256 i, Buf memory b) internal returns (uint256 j) {
        uint256 entry = uint8(p[i + 1]);
        uint256 g = _u(p, i + 2, 4);
        uint256 innerOp = uint8(p[i + 6]);
        address t;
        bytes memory cd;
        (t, cd,, j) = _enc(p, i + 6);
        bytes memory mcd;
        {
            IMC.Call[] memory calls = new IMC.Call[](1);
            calls[0] = IMC.Call(t, cd);
            if (entry == 0) {
                mcd = abi.encodeCall(IMC.tryAggregate, (false, calls));
            } else if (entry == 1) {
                IMC.Call3[] memory c3 = new IMC.Call3[](1);
                c3[0] = IMC.Call3(t, true, cd);
                mcd = abi.encodeCall(IMC.aggregate3, (c3));
            } else if (entry == 2) {
                mcd = abi.encodeCall(IMemo.memo, (t, cd, bytes32(uint256(49)), hex"aa55"));
            } else if (entry == 3) {
                mcd = abi.encodeCall(IMC.aggregate, (calls));
            } else if (entry == 4) {
                mcd = abi.encodeCall(IMC.blockAndAggregate, (calls));
            } else {
                mcd = abi.encodeCall(IMC.tryBlockAndAggregate, (false, calls));
            }
        }
        bool ok;
        bytes memory r;
        uint256 gAfter; // cycle 050: gas the route cost (gasleft before minus after; separates child-halted from completion-OOG)
        {
            address dst = entry == 2 ? MEMO : MC;
            uint256 gg = g == 0 ? gasleft() : g;
            uint256 gBefore = gasleft();
            (ok, r) = dst.call{gas: gg}(mcd);
            gAfter = gBefore - gasleft(); // gas the route cost, seen from this frame
        }
        uint256 success;
        bytes memory inner;
        if (!ok) {
            inner = r;
        } else if (entry == 0 || entry == 1) {
            IMC.Result[] memory rs = abi.decode(r, (IMC.Result[]));
            success = rs[0].success ? 1 : 0;
            inner = rs[0].returnData;
        } else if (entry == 4 || entry == 5) {
            (,, IMC.Result[] memory rs) = abi.decode(r, (uint256, bytes32, IMC.Result[]));
            success = rs[0].success ? 1 : 0;
            inner = rs[0].returnData;
        } else if (entry == 3) {
            (, bytes[] memory rd) = abi.decode(r, (uint256, bytes[]));
            success = 1;
            inner = rd[0];
        } else {
            success = 1;
        }
        _push(b, T_VIA);
        _push(b, entry);
        _push(b, g);
        _push(b, ok ? 1 : 0);
        _push(b, success);
        _push(b, inner.length);
        _push(b, _head(inner));
        _push(b, gAfter);
        _splice(b, inner, innerOp == 0x0c);
    }

    function _exec(bytes calldata p, Buf memory b) internal returns (uint256 end, uint256 n, uint256 burnTo) {
        uint256 i;
        while (i < p.length) {
            uint256 op = uint8(p[i]);
            if (op == 0x20) {
                return (1, _u(p, i + 1, 4), _u(p, i + 5, 4));
            } else if (op == 0x21) {
                return (2, 0, 0);
            } else if (op == 0x22) {
                b.compact = true;
                i += 1;
            } else if (op == 0x23) {
                _mark(b, _u(p, i + 1, 2));
                i += 3;
            } else if (op == 0x24) {
                assembly {
                    invalid()
                }
            } else if (op == 0x25) {
                revert("x");
            } else if (op == 0x26) {
                uint256 len = _u(p, i + 1, 2);
                sProg = p[i + 3:i + 3 + len];
                i += 3 + len;
            } else if (op == 0x11) {
                (bool ok1, bytes memory r1) = PM.call(abi.encodeCall(IPMx.settle, ()));
                uint256 credit = ok1 && r1.length >= 32 ? abi.decode(r1, (uint256)) : type(uint256).max;
                bool ok2;
                if (ok1) {
                    (ok2,) = PM.call(abi.encodeCall(IPMx.take, (_cur(uint8(p[i + 1])), address(this), credit)));
                }
                _push(b, T_ACT);
                _push(b, op);
                _push(b, ok1 && ok2 ? 1 : 0);
                _push(b, credit);
                i += 2;
            } else if (op == 0x30) {
                i = _via(p, i, b);
            } else if (op == 0x31) {
                uint256 g = _u(p, i + 1, 4);
                uint256 len = _u(p, i + 5, 2);
                (bool ok, bytes memory r) = address(this).staticcall{gas: g == 0 ? gasleft() : g}(
                    abi.encodeCall(this.child, (p[i + 7:i + 7 + len]))
                );
                _push(b, T_ACT);
                _push(b, op);
                _push(b, ok ? 1 : 0);
                _push(b, _head(r));
                _splice(b, r, false);
                i += 7 + len;
            } else {
                // simple op, optionally under a gas cap (0x32 gas:4 op...)
                uint256 gcap;
                uint256 k = i;
                if (op == 0x32) {
                    gcap = _u(p, i + 1, 4);
                    k = i + 5;
                }
                uint256 op2 = uint8(p[k]);
                (address t, bytes memory cd, uint256 val, uint256 j) = _enc(p, k);
                (bool ok, bytes memory r) = t.call{value: val, gas: gcap == 0 ? gasleft() : gcap}(cd);
                _push(b, T_ACT);
                _push(b, op2);
                _push(b, ok ? 1 : 0);
                _push(b, _head(r));
                if (op2 == 0x0c || op2 == 0x0f) _splice(b, r, op2 == 0x0c);
                i = j;
            }
        }
        return (0, 0, 0);
    }

    /// ends the frame: mode 2 reverts with the payload; otherwise returns it (wrapped as abi `bytes` for the
    /// unlock callback), zero-padded to n payload bytes, after burning gas down to burnTo.
    function _end(Buf memory b, uint256 mode, uint256 n, uint256 burnTo, bool wrap) internal view {
        bytes memory pay = _payload(b);
        if (mode == 2) {
            assembly {
                revert(add(pay, 32), mload(pay))
            }
        }
        uint256 len = pay.length;
        uint256 total = n > len ? n : len;
        assembly {
            let ptr := mload(0x40)
            let off := ptr
            if wrap {
                mstore(ptr, 0x20)
                mstore(add(ptr, 32), total)
                off := add(ptr, 64)
            }
            mcopy(off, add(pay, 32), len)
            let endp := add(off, and(add(total, 31), not(31)))
            // pay for the whole return range before the burn: write a nonzero byte at the end of the padding
            // (a store of the loaded value would be removed by the optimizer and RETURN would then pay the
            // memory expansion after the burn)
            if gt(total, len) { mstore8(add(off, sub(total, 1)), 0x5a) }
            if iszero(gt(total, len)) { mstore8(endp, 0x5a) }
            if burnTo {
                for {} gt(gas(), burnTo) {} {}
            }
            return(ptr, sub(endp, ptr))
        }
    }

    // ------------------------------------------------------------------ frames
    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == PM, "cb");
        Buf memory b = _new(400);
        (uint256 e, uint256 n, uint256 bt) = _exec(data, b);
        _end(b, e, n, bt, true);
    }

    function child(bytes calldata prog) external {
        Buf memory b = _new(400);
        (uint256 e, uint256 n, uint256 bt) = _exec(prog, b);
        _end(b, e, n, bt, false);
    }

    function sandbox(bytes calldata prog) external {
        Buf memory b = _new(3000);
        _exec(prog, b);
        _end(b, 2, 0, 0, false);
    }

    function runMany(bytes[] calldata progs, uint256 cap) external returns (uint256[] memory out) {
        Buf memory big = _new(cap);
        for (uint256 i; i < progs.length; i++) {
            (bool ok, bytes memory r) = address(this).call(abi.encodeCall(this.sandbox, (progs[i])));
            _push(big, T_CASE);
            _push(big, i);
            _push(big, ok ? 1 : 0);
            _push(big, r.length);
            _splice(big, r, false);
        }
        out = big.w;
        uint256 n = big.n;
        assembly ("memory-safe") {
            mstore(out, n)
        }
    }

    /// who called, for the positive identity control
    function whoAmI() external view returns (address, address) {
        return (msg.sender, tx.origin);
    }

    /// ERC-20 style read used by pm.sync(this): runs the stored program in whatever context the caller gave
    /// (a STATICCALL from the PoolManager) and packs the outcome bits into the returned "balance":
    /// low 8 bits = number of records, then per record from bit 8: ACT -> ok ; VIA -> ok, success.
    function balanceOf(address) external returns (uint256 v) {
        bytes memory prog = sProg;
        if (prog.length == 0) return 0;
        (bool ok, bytes memory r) = address(this).call(abi.encodeCall(this.child, (prog)));
        if (!ok || r.length < 96) return 0xdead;
        (, uint256[] memory w) = abi.decode(r, (uint256, uint256[]));
        uint256 bit = 8;
        uint256 cnt;
        uint256 i;
        while (i < w.length) {
            if (w[i] == T_ACT) {
                v |= w[i + 2] << bit;
                bit += 1;
                cnt++;
                i += 4;
            } else if (w[i] == T_VIA) {
                v |= w[i + 3] << bit;
                v |= uint256(w[i + 4] == 1 ? 1 : 0) << (bit + 1);
                bit += 2;
                cnt++;
                i += 8;
            } else {
                i += 1;
            }
        }
        v |= cnt;
        v |= 0x57A71C << 232;
    }
}
