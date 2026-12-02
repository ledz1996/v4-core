// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

// cycle 049 / tempo-tip20-inflow-payout
// Driver placed by eth_call state override; it drives this checkout's PoolManager (also placed by override)
// against the real pathUSD TIP-20 precompile (or a face-model token for the negative control).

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
    function transferFrom(address, address, uint256) external returns (bool);
    function approve(address, uint256) external returns (bool);
}

interface IGuard {
    function balanceOf(bytes calldata receipt) external view returns (uint256);
    function claim(address to, bytes calldata receipt) external;
}

contract Exec {
    function exec(address t, bytes calldata d) external returns (bool ok, bytes memory r) {
        (ok, r) = t.call(d);
    }
}

/// Face model for the negative control: balanceOf reports UNIT face units per base unit,
/// transfer moves base units. Known over-credit: an inflow of a base units is credited a*UNIT.
contract FaceToken {
    uint256 constant UNIT = 1e12;
    mapping(address => uint256) public base;
    function balanceOf(address x) external view returns (uint256) { return base[x] * UNIT; }
    function transfer(address to, uint256 a) external returns (bool) {
        base[msg.sender] -= a; base[to] += a; return true;
    }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        base[f] -= a; base[to] += a; return true;
    }
    function approve(address, uint256) external pure returns (bool) { return true; }
}

contract Driver {
    address constant REG = 0x403c000000000000000000000000000000000000;
    address constant GUARD = 0xB10C000000000000000000000000000000000000;

    IPM pm;
    ITok tok;
    Exec r1;
    Exec r2;
    uint256 s;
    uint256 a;
    uint256 nonceHint;
    uint256[] out;

    function _rec(uint256 v) internal { out.push(v); }

    function _delta() internal view returns (int256) {
        return int256(uint256(pm.exttload(keccak256(abi.encode(address(this), address(tok))))));
    }

    function _snap(address x) internal { _rec(tok.balanceOf(x)); }

    /// scenario ids:
    /// 1 transfer inflow, 2 transferWithMemo inflow, 3 transferFrom inflow, 4 take to PoolManager itself,
    /// 5 take to receive-policy-blocked R1 (recovery = originator), 6 take to R2 blocked (recovery = receiver)
    /// 7 blocked inflow released into the PoolManager between sync and settle (originator reroute),
    /// 8 reward opt-in / distribute / claim between sync and settle, 9 self-transfer between sync and settle,
    /// 10 take to a non-blocked contract recipient (control)
    function run(address pm_, address tok_, address r1_, address r2_, uint256 s_, uint256 a_, uint256 nonceHint_)
        external
        returns (uint256[] memory)
    {
        pm = IPM(pm_); tok = ITok(tok_); r1 = Exec(r1_); r2 = Exec(r2_); s = s_; a = a_; nonceHint = nonceHint_;
        // receive policies: senderPolicyId 0 (built-in reject), tokenFilterId 1 (built-in allow)
        if (s == 5) {
            (bool ok,) = r1.exec(REG, abi.encodeWithSignature("setReceivePolicy(uint64,uint64,address)", uint64(0), uint64(1), address(0)));
            require(ok, "rp1");
        }
        if (s == 6 || s == 7) {
            (bool ok,) = r2.exec(REG, abi.encodeWithSignature("setReceivePolicy(uint64,uint64,address)", uint64(0), uint64(1), address(r2)));
            require(ok, "rp2");
        }
        pm.unlock("");
        return out;
    }

    function _inflow(uint256 kind, uint256 amt) internal {
        if (kind == 1) require(tok.transfer(address(pm), amt), "t");
        else if (kind == 2) {
            (bool ok,) = address(tok).call(abi.encodeWithSignature("transferWithMemo(address,uint256,bytes32)", address(pm), amt, bytes32(uint256(0x49))));
            require(ok, "twm");
        } else {
            tok.approve(address(this), amt);
            require(tok.transferFrom(address(this), address(pm), amt), "tf");
        }
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(pm));
        address me = address(this);
        if (s <= 3) {
            _snap(me); _snap(address(pm));
            pm.sync(address(tok));
            _inflow(s, a);
            _snap(me); _snap(address(pm));
            uint256 paid = pm.settle();
            _rec(paid);
            pm.take(address(tok), me, paid);
            _snap(me); _snap(address(pm));
            _rec(uint256(_delta()));
        } else if (s == 4) {
            pm.sync(address(tok)); _inflow(1, a); uint256 paid = pm.settle();
            _rec(paid);
            _snap(address(pm));
            pm.sync(address(tok));
            pm.take(address(tok), address(pm), paid);
            _snap(address(pm));
            uint256 paid2 = pm.settle();
            _rec(paid2);
            _rec(uint256(_delta()));
            if (paid2 > 0) pm.take(address(tok), me, paid2);
        } else if (s == 5 || s == 6 || s == 10) {
            address R = s == 5 ? address(r1) : (s == 6 ? address(r2) : address(r1));
            pm.sync(address(tok)); _inflow(1, a); uint256 paid = pm.settle();
            _rec(paid);
            _snap(address(pm)); _snap(R); _snap(GUARD);
            pm.take(address(tok), R, paid);
            _snap(address(pm)); _snap(R); _snap(GUARD);
            _rec(uint256(_delta()));
            if (s == 5) {
                // originator-mode receipt: originator = PoolManager, recoveryAuthority sentinel 0
                bytes memory rc; uint256 f;
                for (uint256 n = nonceHint; n < nonceHint + 4 && f == 0; n++) {
                    rc = abi.encode(uint8(1), address(tok), address(0), address(pm), R, uint64(block.timestamp), uint64(n), uint8(2), uint8(0), bytes32(0));
                    f = IGuard(GUARD).balanceOf(rc);
                }
                _rec(f);
                (bool c1,) = GUARD.call(abi.encodeWithSignature("claim(address,bytes)", me, rc));
                (bool c2,) = r1.exec(GUARD, abi.encodeWithSignature("claim(address,bytes)", R, rc));
                _rec((c1 ? 1 : 0) | (c2 ? 2 : 0));
            }
        } else if (s == 7) {
            // blocked transfer D -> R2 (originator D); funds sit in the guard
            require(tok.transfer(address(r2), a), "blk");
            bytes memory rcpt;
            uint256 found;
            uint256 fn_; uint256 fts;
            for (uint256 n = nonceHint; n < nonceHint + 4 && found == 0; n++) {
                for (uint256 k = 0; k < 7 && found == 0; k++) {
                    uint256 ts = block.timestamp + k - 3;
                    rcpt = abi.encode(uint8(1), address(tok), address(r2), me, address(r2), uint64(ts), uint64(n), uint8(2), uint8(0), bytes32(0));
                    found = IGuard(GUARD).balanceOf(rcpt);
                    if (found != 0) { fn_ = n; fts = ts; }
                }
            }
            _rec(found);
            _snap(me); _snap(address(pm)); _snap(GUARD);
            pm.sync(address(tok));
            // receiver-mode recovery: R2 is the authority; reroute to the PoolManager
            (bool ok,) = r2.exec(GUARD, abi.encodeWithSignature("claim(address,bytes)", address(pm), rcpt));
            _rec(ok ? 1 : 0);
            _snap(me); _snap(address(pm)); _snap(GUARD);
            uint256 paid = pm.settle();
            _rec(paid);
            // second claim of the same receipt must fail
            (bool ok2,) = r2.exec(GUARD, abi.encodeWithSignature("claim(address,bytes)", address(pm), rcpt));
            _rec(ok2 ? 1 : 0);
            // originator D cannot claim a receiver-mode receipt
            (bool ok3,) = GUARD.call(abi.encodeWithSignature("claim(address,bytes)", me, rcpt));
            _rec(ok3 ? 1 : 0);
            // the credit lands on R2 (settle caller is D here: credit goes to D)
            if (paid > 0) pm.take(address(tok), me, paid);
            _snap(me); _snap(address(pm));
            _rec(fn_); _rec(fts); _rec(block.timestamp);
        } else if (s == 8) {
            _snap(me); _snap(address(pm));
            pm.sync(address(tok));
            (bool o1,) = address(tok).call(abi.encodeWithSignature("setRewardRecipient(address)", address(pm)));
            (bool o2,) = address(tok).call(abi.encodeWithSignature("distributeReward(uint256)", a));
            (bool o3,) = address(tok).call(abi.encodeWithSignature("claimRewards()"));
            (bool o4,) = address(tok).call(abi.encodeWithSignature("setRewardRecipient(address)", me));
            (bool o5,) = address(tok).call(abi.encodeWithSignature("claimRewards()"));
            _rec((o1 ? 1 : 0) | (o2 ? 2 : 0) | (o3 ? 4 : 0) | (o4 ? 8 : 0) | (o5 ? 16 : 0));
            _snap(me); _snap(address(pm));
            uint256 paid = pm.settle();
            _rec(paid);
            if (paid > 0) pm.take(address(tok), me, paid);
        } else if (s == 11) {
            // take to a TIP-1022 virtual address (passed as r2) whose master is r1
            pm.sync(address(tok)); _inflow(1, a); uint256 paid = pm.settle();
            _rec(paid);
            _snap(address(pm)); _snap(address(r1)); _snap(address(r2));
            pm.take(address(tok), address(r2), paid);
            _snap(address(pm)); _snap(address(r1)); _snap(address(r2));
            _rec(uint256(_delta()));
        } else if (s == 12) {
            // inflow through a virtual address (passed as r2) whose master is the PoolManager
            _snap(me); _snap(address(pm));
            pm.sync(address(tok));
            require(tok.transfer(address(r2), a), "v");
            _snap(me); _snap(address(pm));
            uint256 paid = pm.settle();
            _rec(paid);
            pm.take(address(tok), me, paid);
            _snap(me); _snap(address(pm));
            _rec(uint256(_delta()));
        } else if (s == 9) {
            pm.sync(address(tok));
            require(tok.transfer(me, a), "self");
            uint256 paid = pm.settle();
            _rec(paid);
            if (paid > 0) pm.take(address(tok), me, paid);
        }
        return "";
    }
}
