// SPDX-License-Identifier: UNLICENSED
// cycle 047 / lifecycle-probe, Part B (rebuilt): a small interpreter that runs scripted lifecycle sequences
// against this checkout's PoolManager inside ONE eth_call (state override on each network).
// The script is passed as calldata (assembled by harness/partb.py); the result is two word lists:
//   state: transient slots (through exttload), deltas, balances, ok flags          -> must be equal everywhere
//   gas:   gasleft() at the marks, forwarding probes, gas-dependent ok flags      -> recorded, explained
// The digest lives in memory and travels through return data and revert data, so nothing in it depends on the
// storage or transient-storage behaviour that is being measured.
//
// Script bytes (big-endian operands):
//   01 tag:2                         MARK
//   02 kind:1 x:4 y:1                ACT   (low-level call, pushes ok and one word: return word or revert selector)
//   03 gas:4 mode:1 len:2 prog       SUB   (self-call that runs prog and then fails; mode 0 revert, 1 burn all gas)
//   04 gas:4 len:2 prog              UNLOCK(pm.unlock(prog); the callback runs prog)
//   05 gas:4 rev:1 oog:1             NEST  (four nested self-calls, each settles, then reverts/burns per bit mask)
//   06 tag:2                         GASIN (gas before a self-call and gasleft() at callee entry)
//   07 tag:2                         BURN  (self-call that burns everything forwarded; gas before and after)
//   08 tag:2 gas:4                   FRAME (self-call with `gas` that does BURN inside)
//   09                               TINY  (settle{value:10} with explicit gas 0,300,700,1500,5000: ok flags to gas list)
//   0a tag:2                         TAKEBURN (pm.take(native, token contract, 1): the payee burns all gas)
//   0b                               POKE  (negative control only: runs only when storage slot 0 is nonzero)
//   0c len:2 prog                    STATIC(STATICCALL to self that runs prog)
// ACT kinds (0x80 added: the call is made with STATICCALL):
//   1 sync(native) 2 sync(token) 3 settle{value:x}() 4 settleFor{value:x}(token contract) 5 take(native, y==0 ?
//   driver : token contract, x) 6 take(token, driver, x) 7 mint(driver, token id, x) 8 burn(driver, token id, x)
//   9 clear(native, x) 10 token.transfer(pm, x) 11 unlock("") 12 square native delta 13 square token delta
pragma solidity 0.8.26;

interface IPMx {
    function unlock(bytes calldata) external returns (bytes memory);
    function sync(address) external;
    function settle() external payable returns (uint256);
    function settleFor(address) external payable returns (uint256);
    function take(address, address, uint256) external;
    function clear(address, uint256) external;
    function mint(address, uint256, uint256) external;
    function burn(address, uint256, uint256) external;
    function exttload(bytes32[] calldata) external view returns (bytes32[] memory);
    function balanceOf(address, uint256) external view returns (uint256);
    // exists only in the deliberately broken local variant (negative control)
    function poke(bytes32, bytes32) external;
}

/// minimal token. transfer of 0xdead reverts (after the PoolManager has written its delta).
/// native receive: value 1 burns all gas, value 2 is accepted, anything else reverts.
contract MiniToken {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        if (a == 0xdead) revert("tok");
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    receive() external payable {
        if (msg.value == 1) assembly { invalid() }
        if (msg.value != 2) revert("no");
    }
}

contract Driver {
    // fixed scratch addresses: CREATE addresses of the scratch deployer at nonce 0 (PoolManager) and 1 (token).
    // Constants, because solc 0.8.26 via-IR fails on a first version of this contract with immutables
    // (internal compiler error "Assembly exception for bytecode").
    IPMx public constant pm = IPMx(0x9c4Cb33A7Cb115B64415e5c7f2823c2603C4Bebb);
    MiniToken public constant tok = MiniToken(payable(0x27c3c15628C003D0D243F8620D5240249e4Ffe50));
    // slot 0. Nonzero only in the local negative control (see POKE)
    uint256 public broken;

    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    address constant NATIVE = address(0);
    uint256 constant MARK = 0xF0000000;
    uint256 constant PROBE = 0xE0000000;
    uint256 constant MAGIC = 0x4c494645; // "LIFE"

    struct Buf {
        uint256[] s;
        uint256 n;
        uint256[] g;
        uint256 m;
    }

    receive() external payable {}

    // ------------------------------------------------------------------ buffer
    function _new(uint256 a, uint256 c) internal pure returns (Buf memory b) {
        b.s = new uint256[](a);
        b.g = new uint256[](c);
    }

    function _ps(Buf memory b, uint256 v) internal pure {
        b.s[b.n++] = v;
    }

    function _pg(Buf memory b, uint256 v) internal pure {
        b.g[b.m++] = v;
    }

    function _payload(Buf memory b) internal pure returns (bytes memory) {
        uint256[] memory s = b.s;
        uint256[] memory g = b.g;
        uint256 n = b.n;
        uint256 m = b.m;
        assembly ("memory-safe") {
            mstore(s, n)
            mstore(g, m)
        }
        return abi.encode(MAGIC, s, g);
    }

    function _append(Buf memory b, bytes memory r) internal pure returns (bool) {
        if (r.length < 160) return false;
        uint256 mg;
        assembly ("memory-safe") {
            mg := mload(add(r, 32))
        }
        if (mg != MAGIC) return false;
        (, uint256[] memory s, uint256[] memory g) = abi.decode(r, (uint256, uint256[], uint256[]));
        for (uint256 i; i < s.length; i++) _ps(b, s[i]);
        for (uint256 i; i < g.length; i++) _pg(b, g[i]);
        return true;
    }

    function _slot(address who, address cur) internal pure returns (bytes32) {
        return keccak256(abi.encode(who, cur));
    }

    /// 13 state words: tag, lock, count, reserves, synced currency, delta(driver,native), delta(driver,token),
    /// delta(token contract,native), pm native balance, pm token balance, driver native balance,
    /// driver token balance, driver ERC-6909 claims of the token. 2 gas words: tag, gasleft.
    function _mark(Buf memory b, uint256 tag) internal view {
        uint256 gl = gasleft();
        bytes32[] memory q = new bytes32[](7);
        q[0] = LOCK;
        q[1] = COUNT;
        q[2] = RES;
        q[3] = CUR;
        q[4] = _slot(address(this), NATIVE);
        q[5] = _slot(address(this), address(tok));
        q[6] = _slot(address(tok), NATIVE);
        bytes32[] memory v = pm.exttload(q);
        _ps(b, MARK + tag);
        for (uint256 i; i < 7; i++) _ps(b, uint256(v[i]));
        _ps(b, address(pm).balance);
        _ps(b, tok.balanceOf(address(pm)));
        _ps(b, address(this).balance);
        _ps(b, tok.balanceOf(address(this)));
        _ps(b, pm.balanceOf(address(this), uint256(uint160(address(tok)))));
        _pg(b, MARK + tag);
        _pg(b, gl);
    }

    function _d(address cur) internal view returns (int256) {
        bytes32[] memory q = new bytes32[](1);
        q[0] = _slot(address(this), cur);
        return int256(uint256(pm.exttload(q)[0]));
    }

    // ------------------------------------------------------------------ actions
    function _act(Buf memory b, uint256 kind, uint256 x, uint256 y) internal {
        bool st = kind & 0x80 != 0;
        kind &= 0x7f;
        if (kind == 12 || kind == 13) {
            address c = kind == 12 ? NATIVE : address(tok);
            int256 d = _d(c);
            if (d > 0) pm.take(c, address(this), uint256(d));
            if (d < 0) {
                pm.sync(c);
                if (kind == 12) {
                    pm.settle{value: uint256(-d)}();
                } else {
                    tok.transfer(address(pm), uint256(-d));
                    pm.settle();
                }
            }
            return;
        }
        address target = address(pm);
        uint256 value;
        bytes memory cd;
        uint256 id = uint256(uint160(address(tok)));
        if (kind == 1) cd = abi.encodeCall(IPMx.sync, (NATIVE));
        else if (kind == 2) cd = abi.encodeCall(IPMx.sync, (address(tok)));
        else if (kind == 3) { cd = abi.encodeCall(IPMx.settle, ()); value = x; }
        else if (kind == 4) { cd = abi.encodeCall(IPMx.settleFor, (address(tok))); value = x; }
        else if (kind == 5) cd = abi.encodeCall(IPMx.take, (NATIVE, y == 0 ? address(this) : address(tok), x));
        else if (kind == 6) cd = abi.encodeCall(IPMx.take, (address(tok), address(this), x));
        else if (kind == 7) cd = abi.encodeCall(IPMx.mint, (address(this), id, x));
        else if (kind == 8) cd = abi.encodeCall(IPMx.burn, (address(this), id, x));
        else if (kind == 9) cd = abi.encodeCall(IPMx.clear, (NATIVE, x));
        else if (kind == 10) { cd = abi.encodeCall(MiniToken.transfer, (address(pm), x)); target = address(tok); }
        else cd = abi.encodeCall(IPMx.unlock, (""));
        bool ok;
        bytes memory r;
        // a state change inside STATICCALL is an exceptional halt that consumes all forwarded gas: cap it
        if (st) (ok, r) = target.staticcall{gas: 50_000}(cd);
        else (ok, r) = target.call{value: value}(cd);
        uint256 w;
        if (ok && r.length >= 32) {
            assembly ("memory-safe") {
                w := mload(add(r, 32))
            }
        } else if (!ok && r.length >= 4) {
            assembly ("memory-safe") {
                w := shr(224, mload(add(r, 32)))
            }
        }
        _ps(b, ok ? 1 : 0);
        _ps(b, w);
    }

    function _selfCall(Buf memory b, bytes memory cd, uint256 g, bool st) internal {
        bool ok;
        bytes memory r;
        if (st) (ok, r) = address(this).staticcall{gas: 600_000}(cd);
        else if (g == 0) (ok, r) = address(this).call(cd);
        else (ok, r) = address(this).call{gas: g}(cd);
        _ps(b, ok ? 1 : 0);
        _ps(b, _append(b, r) ? 1 : 0);
    }

    // ------------------------------------------------------------------ interpreter
    function _u(bytes calldata p, uint256 at, uint256 n) internal pure returns (uint256 v) {
        for (uint256 i; i < n; i++) v = (v << 8) | uint8(p[at + i]);
    }

    function _run(Buf memory b, bytes calldata p) internal {
        uint256 i;
        while (i < p.length) {
            uint256 op = uint8(p[i]);
            if (op == 1) {
                _mark(b, _u(p, i + 1, 2));
                i += 3;
            } else if (op == 2) {
                _act(b, _u(p, i + 1, 1), _u(p, i + 2, 4), _u(p, i + 6, 1));
                i += 7;
            } else if (op == 3) {
                uint256 len = _u(p, i + 6, 2);
                _selfCall(b, abi.encodeCall(this.sub, (p[i + 8:i + 8 + len], _u(p, i + 5, 1))), _u(p, i + 1, 4), false);
                i += 8 + len;
            } else if (op == 4) {
                uint256 len = _u(p, i + 5, 2);
                uint256 g = _u(p, i + 1, 4);
                bytes memory cd = abi.encodeCall(IPMx.unlock, (p[i + 7:i + 7 + len]));
                bool ok;
                bytes memory r;
                if (g == 0) (ok, r) = address(pm).call(cd);
                else (ok, r) = address(pm).call{gas: g}(cd);
                _ps(b, ok ? 1 : 0);
                if (ok) {
                    _ps(b, _append(b, abi.decode(r, (bytes))) ? 1 : 0);
                } else {
                    uint256 w;
                    if (r.length >= 4) {
                        assembly ("memory-safe") {
                            w := shr(224, mload(add(r, 32)))
                        }
                    }
                    _ps(b, w);
                }
                i += 7 + len;
            } else if (op == 5) {
                _selfCall(b, abi.encodeCall(this.nest, (0, 4, _u(p, i + 5, 1), _u(p, i + 6, 1))), _u(p, i + 1, 4), false);
                i += 7;
            } else if (op == 6) {
                uint256 g0 = gasleft();
                uint256 gi = this.gasIn();
                _pg(b, PROBE + _u(p, i + 1, 2));
                _pg(b, g0);
                _pg(b, gi);
                i += 3;
            } else if (op == 7) {
                uint256 g0 = gasleft();
                (bool ok,) = address(this).call(abi.encodeCall(this.burnAll, ()));
                uint256 g1 = gasleft();
                _pg(b, PROBE + _u(p, i + 1, 2));
                _pg(b, g0);
                _pg(b, g1);
                _ps(b, ok ? 1 : 0);
                i += 3;
            } else if (op == 8) {
                // a frame with `gas` that runs the three bytes "07 tag" (BURN) and returns its digest
                bytes memory inner = abi.encodePacked(uint8(7), p[i + 1:i + 3]);
                _selfCall(b, abi.encodeCall(this.sub, (inner, 2)), _u(p, i + 3, 4), false);
                i += 7;
            } else if (op == 9) {
                uint256[5] memory al = [uint256(0), 300, 700, 1500, 5000];
                _pg(b, PROBE + 1001);
                for (uint256 k; k < 5; k++) {
                    (bool ok,) = address(pm).call{gas: al[k], value: 10}(abi.encodeCall(IPMx.settle, ()));
                    _pg(b, ok ? 1 : 0);
                }
                i += 1;
            } else if (op == 10) {
                uint256 g0 = gasleft();
                (bool ok,) = address(pm).call(abi.encodeCall(IPMx.take, (NATIVE, address(tok), 1)));
                uint256 g1 = gasleft();
                _pg(b, PROBE + _u(p, i + 1, 2));
                _pg(b, g0);
                _pg(b, g1);
                _ps(b, ok ? 1 : 0);
                i += 3;
            } else if (op == 11) {
                if (broken != 0) {
                    // negative control only: leave behind what the reverted subcall before this had written
                    pm.poke(_slot(address(this), NATIVE), bytes32(uint256(10)));
                    pm.poke(COUNT, bytes32(uint256(1)));
                }
                i += 1;
            } else if (op == 12) {
                uint256 len = _u(p, i + 1, 2);
                _selfCall(b, abi.encodeCall(this.sub, (p[i + 3:i + 3 + len], 2)), 0, true);
                i += 3 + len;
            } else {
                revert("bad op");
            }
        }
    }

    // ------------------------------------------------------------------ entry points
    function runAll(bytes calldata prog) external payable returns (uint256[] memory state, uint256[] memory gasw) {
        Buf memory b = _new(2000, 420);
        tok.mint(address(pm), 1e21);
        tok.mint(address(this), 1e21);
        _run(b, prog);
        state = b.s;
        gasw = b.g;
        uint256 n = b.n;
        uint256 m = b.m;
        assembly ("memory-safe") {
            mstore(state, n)
            mstore(gasw, m)
        }
    }

    function unlockCallback(bytes calldata prog) external returns (bytes memory) {
        require(msg.sender == address(pm), "pm");
        Buf memory b = _new(900, 200);
        _run(b, prog);
        return _payload(b);
    }

    /// runs prog in its own frame. mode 0: revert with the digest; 1: burn all gas; 2: return the digest
    function sub(bytes calldata prog, uint256 mode) external returns (bytes memory) {
        require(msg.sender == address(this), "self");
        Buf memory b = _new(120, 40);
        _run(b, prog);
        if (mode == 1) assembly { for {} 1 {} { mstore(0, gas()) } }
        bytes memory pl = _payload(b);
        if (mode == 2) {
            assembly ("memory-safe") {
                return(add(pl, 32), mload(pl))
            }
        }
        assembly ("memory-safe") {
            revert(add(pl, 32), mload(pl))
        }
    }

    /// level lvl settles 1+lvl native, calls the next level with 3/4 of its gas, then reverts or burns if selected
    function nest(uint256 lvl, uint256 depth, uint256 rev, uint256 oog) external {
        require(msg.sender == address(this), "self");
        pm.sync(NATIVE);
        pm.settle{value: 1 + lvl}();
        if (lvl + 1 < depth) {
            (bool ok,) = address(this).call{gas: gasleft() * 3 / 4}(abi.encodeCall(this.nest, (lvl + 1, depth, rev, oog)));
            ok;
        }
        if ((oog >> lvl) & 1 == 1) assembly { for {} 1 {} { mstore(0, gas()) } }
        if ((rev >> lvl) & 1 == 1) revert("lvl");
    }

    function gasIn() external view returns (uint256) {
        return gasleft();
    }

    function burnAll() external pure {
        assembly { invalid() }
    }
}
