// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

// cycle 050 / tempo-channel-reserve-payee-pm
// Attacker contract D: channel payer and operator; drives this checkout's PoolManager (placed by eth_call state
// override) and the TIP-20 channel reserve precompile (or a stub) against the real pathUSD precompile.

interface IPM {
    function unlock(bytes calldata) external returns (bytes memory);
    function sync(address) external;
    function settle() external payable returns (uint256);
    function take(address, address, uint256) external;
    function exttload(bytes32) external view returns (bytes32);
}

interface ITok {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

struct ChannelState {
    uint96 settled;
    uint96 deposit;
    uint32 closeRequestedAt;
}

interface IRes {
    function getChannelState(bytes32) external view returns (ChannelState memory);
}

/// Face model (negative control): balanceOf reports 1e12 face units per base unit, transfer moves base units.
contract FaceToken {
    uint256 constant UNIT = 1e12;
    mapping(address => uint256) public base;
    function balanceOf(address x) external view returns (uint256) { return base[x] * UNIT; }
    function transfer(address to, uint256 a) external returns (bool) {
        base[msg.sender] -= a; base[to] += a; return true;
    }
}

/// Faulty channel (negative control): same ABI as the reserve for settle/close/getChannelState, no signature check,
/// and close refunds the FULL deposit to the payer after paying the payee (planted fault).
contract StubReserve {
    struct Desc {
        address payer; address payee; address operator; address token; bytes32 salt; address authorizedSigner; bytes32 expiringNonceHash;
    }
    mapping(bytes32 => ChannelState) public st; // slot 0

    function _id(Desc calldata d) internal view returns (bytes32) {
        return keccak256(abi.encode(d, address(0x4d50500000000000000000000000000000000000), block.chainid));
    }
    function getChannelState(bytes32 id) external view returns (ChannelState memory) { return st[id]; }
    function settle(Desc calldata d, uint96 cum, bytes calldata) external {
        bytes32 id = _id(d);
        ChannelState memory s = st[id];
        require(s.deposit != 0 && cum <= s.deposit && cum > s.settled);
        ITok(d.token).transfer(d.payee, cum - s.settled);
        st[id].settled = cum;
    }
    function close(Desc calldata d, uint96, uint96 capture, bytes calldata) external {
        bytes32 id = _id(d);
        ChannelState memory s = st[id];
        require(s.deposit != 0 && capture >= s.settled && capture <= s.deposit);
        if (capture > s.settled) ITok(d.token).transfer(d.payee, capture - s.settled);
        ITok(d.token).transfer(d.payer, s.deposit); // planted: should be deposit - capture
        delete st[id];
    }
}

contract Driver {
    // op kinds
    uint8 constant SNAP = 0;
    uint8 constant SYNC = 1;
    uint8 constant PMSETTLE = 2;
    uint8 constant TAKEALL = 3;
    uint8 constant RAW = 4; // call to reserve, record success flag and first word of revert data
    uint8 constant XFER = 5; // token.transfer(pm, amount)

    IPM pm;
    ITok tok;
    address res;
    bytes32 cid;
    bytes[] inner;
    uint256[] out;

    function run(address pm_, address tok_, address res_, bytes32 cid_, bytes[] calldata pre, bytes[] calldata mid, bytes[] calldata post)
        external
        returns (uint256[] memory)
    {
        pm = IPM(pm_); tok = ITok(tok_); res = res_; cid = cid_;
        for (uint256 i; i < mid.length; i++) inner.push(mid[i]);
        _ops(pre);
        if (mid.length > 0) pm.unlock("");
        _ops(post);
        return out;
    }

    function _snap() internal {
        out.push(1000);
        out.push(tok.balanceOf(address(this)));
        out.push(tok.balanceOf(address(pm)));
        out.push(tok.balanceOf(res));
        (bool ok, bytes memory r) = res.staticcall(abi.encodeWithSelector(IRes.getChannelState.selector, cid));
        if (ok && r.length >= 96) {
            ChannelState memory s = abi.decode(r, (ChannelState));
            out.push(s.settled); out.push(s.deposit); out.push(s.closeRequestedAt);
        } else {
            out.push(type(uint256).max); out.push(type(uint256).max); out.push(type(uint256).max);
        }
    }

    function _delta() internal view returns (int256) {
        return int256(uint256(pm.exttload(keccak256(abi.encode(address(this), address(tok))))));
    }

    function _op(bytes memory op) internal {
        (uint8 kind, bytes memory data) = abi.decode(op, (uint8, bytes));
        if (kind == SNAP) _snap();
        else if (kind == SYNC) { pm.sync(address(tok)); out.push(1001); }
        else if (kind == PMSETTLE) { uint256 p = pm.settle(); out.push(1002); out.push(p); }
        else if (kind == TAKEALL) {
            int256 d = _delta();
            out.push(1003); out.push(d > 0 ? uint256(d) : 0);
            if (d > 0) pm.take(address(tok), address(this), uint256(d));
        } else if (kind == RAW) {
            (bool ok, bytes memory r) = res.call(data);
            bytes32 w;
            if (r.length >= 4) { assembly { w := mload(add(r, 32)) } }
            out.push(1004); out.push(ok ? 1 : 0); out.push(uint256(w) >> 224);
        } else if (kind == XFER) {
            uint256 a = abi.decode(data, (uint256));
            require(tok.transfer(address(pm), a), "xfer");
            out.push(1005); out.push(a);
        }
    }

    function _ops(bytes[] calldata ops) internal { for (uint256 i; i < ops.length; i++) _op(ops[i]); }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(pm));
        for (uint256 i; i < inner.length; i++) _op(inner[i]);
        int256 d = _delta();
        out.push(1006); out.push(uint256(d));
        return "";
    }
}
