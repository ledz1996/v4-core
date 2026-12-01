// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Differential check of a reference model of PoolManager's flash-accounting bookkeeping (written from the
// source text of src/PoolManager.sol: _accountDelta, _settle, take, mint, burn, clear) against the compiled
// PoolManager (default profile). Random operation sequences, two accounts (this test + Peer), two currencies
// (native + an ERC-20), reverting subcalls included. After every operation the model's deltas, nonzero-delta
// count, synced currency, claim balances and PM token balances must equal the contract's.
// Negative control: ACCT_FAULT=1 plants "missing decrement when a delta returns to zero" in the MODEL;
// ACCT_FAULT=2 plants "settle credits msg.value AND balance rise"; both must make the test fail.

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../src/interfaces/callback/IUnlockCallback.sol";
import {Currency, CurrencyLibrary} from "../src/types/Currency.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";

contract Peer {
    function exec(address target, bytes calldata data) external payable returns (bool ok, bytes memory ret) {
        (ok, ret) = target.call{value: msg.value}(data);
    }
    receive() external payable {}
}

contract AcctModelTest is Test, IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    PoolManager pm;
    IPoolManager ipm;
    MockERC20 tok;
    Peer peer;
    Currency[2] cur;
    address[2] acct;
    uint256 fault;

    // reference model
    mapping(address => mapping(uint256 => int256)) mDelta; // account => currency index => delta
    uint256 mCount;
    mapping(address => mapping(uint256 => uint256)) mClaims;
    uint256[2] mPmBal;
    uint256 mSynced; // 0 none/native, 1 = token synced
    uint256 mReserves;
    uint256 rnd;
    uint256 ops;
    uint256 reverted;

    function setUp() public {
        pm = new PoolManager(address(this));
        ipm = IPoolManager(address(pm));
        tok = new MockERC20("T", "T", 18);
        peer = new Peer();
        cur[0] = CurrencyLibrary.ADDRESS_ZERO;
        cur[1] = Currency.wrap(address(tok));
        acct[0] = address(this);
        acct[1] = address(peer);
        tok.mint(address(this), 1e30);
        tok.mint(address(peer), 1e30);
        vm.deal(address(this), 1e30);
        vm.deal(address(peer), 1e30);
        fault = vm.envOr("ACCT_FAULT", uint256(0));
    }

    receive() external payable {}

    function _r(uint256 n) internal returns (uint256) {
        rnd = uint256(keccak256(abi.encode(rnd)));
        return rnd % n;
    }

    // ---- model of _accountDelta (PoolManager.sol:368-378) ----
    function mAcc(uint256 c, int256 d, address a) internal {
        if (d == 0) return;
        int256 prev = mDelta[a][c];
        int256 next = prev + d;
        mDelta[a][c] = next;
        if (next == 0) {
            if (fault != 1) mCount -= 1;
        } else if (prev == 0) {
            mCount += 1;
        }
    }

    // ---- model of _settle (PoolManager.sol:349-365) ----
    function mSettle(address to, uint256 value) internal returns (bool) {
        if (mSynced == 0) {
            mAcc(0, int256(value), to);
            mPmBal[0] += value;
            return true;
        }
        if (value > 0) return false;
        if (mPmBal[1] < mReserves) return false;
        uint256 paid = mPmBal[1] - mReserves;
        mAcc(1, int256(paid), to);
        if (fault == 2) mAcc(1, int256(paid), to);
        mSynced = 0;
        return true;
    }

    function _check(string memory where) internal view {
        for (uint256 i; i < 2; i++) {
            for (uint256 c; c < 2; c++) {
                assertEq(ipm.currencyDelta(acct[i], cur[c]), mDelta[acct[i]][c], where);
                assertEq(pm.balanceOf(acct[i], cur[c].toId()), mClaims[acct[i]][c], where);
            }
        }
        assertEq(ipm.getNonzeroDeltaCount(), mCount, string.concat(where, " count"));
        assertEq(address(pm).balance, mPmBal[0], where);
        assertEq(tok.balanceOf(address(pm)), mPmBal[1], where);
        assertEq(Currency.unwrap(ipm.getSyncedCurrency()), mSynced == 1 ? address(tok) : address(0), where);
        if (mSynced == 1) assertEq(ipm.getSyncedReserves(), mReserves, where);
    }

    // run `data` on PM as account i, returns success
    function _as(uint256 i, bytes memory data, uint256 value) internal returns (bool ok) {
        if (i == 0) {
            (ok,) = address(pm).call{value: value}(data);
        } else {
            (ok,) = peer.exec{value: value}(address(pm), data);
        }
        if (!ok) reverted++;
    }

    function _payToken(uint256 i, uint256 amt) internal {
        if (i == 0) tok.transfer(address(pm), amt);
        else peer.exec(address(tok), abi.encodeCall(tok.transfer, (address(pm), amt)));
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        uint256 n = 40;
        for (uint256 k; k < n; k++) {
            uint256 op = _r(9);
            uint256 i = _r(2);
            uint256 c = _r(2);
            uint256 amt = _r(4) == 0 ? 0 : _r(1000);
            address a = acct[i];
            if (op == 0) {
                // take: succeeds iff PM holds amt
                bool exp = amt <= mPmBal[c];
                bool ok = _as(i, abi.encodeCall(pm.take, (cur[c], a, amt)), 0);
                assertEq(ok, exp, "take");
                if (ok) { mAcc(c, -int256(amt), a); mPmBal[c] -= amt; }
            } else if (op == 1) {
                // sync token, pay, settle (balance rise credited)
                _as(i, abi.encodeCall(pm.sync, (cur[1])), 0);
                mSynced = 1; mReserves = mPmBal[1];
                _payToken(i, amt); mPmBal[1] += amt;
                _check("after sync+pay");
                bool ok = _as(i, abi.encodeCall(pm.settle, ()), 0);
                assertEq(ok, mSettle(a, 0), "settle token");
            } else if (op == 2) {
                // native settle (optionally sync(native) first); with a token still synced and value 0 it settles the token
                if (_r(2) == 0) { _as(i, abi.encodeCall(pm.sync, (cur[0])), 0); mSynced = 0; }
                bool ok = _as(i, abi.encodeCall(pm.settle, ()), amt);
                assertEq(ok, mSettle(a, amt), "settle native");
            } else if (op == 3) {
                // settleFor the other account, token or native
                address to = acct[1 - i];
                if (c == 1) {
                    _as(i, abi.encodeCall(pm.sync, (cur[1])), 0);
                    mSynced = 1; mReserves = mPmBal[1];
                    _payToken(i, amt); mPmBal[1] += amt;
                    bool ok = _as(i, abi.encodeCall(pm.settleFor, (to)), 0);
                    assertEq(ok, mSettle(to, 0), "settleFor token");
                } else {
                    bool ok = _as(i, abi.encodeCall(pm.settleFor, (to)), amt);
                    assertEq(ok, mSettle(to, amt), "settleFor native");
                }
            } else if (op == 4) {
                // mint to random account; high bits in id must be ignored consistently
                address to = acct[_r(2)];
                uint256 id = cur[c].toId() | (_r(2) == 0 ? 0 : (uint256(_r(1000) + 1) << 160));
                assertTrue(_as(i, abi.encodeCall(pm.mint, (to, id, amt)), 0), "mint");
                mAcc(c, -int256(amt), a); mClaims[to][c] += amt;
            } else if (op == 5) {
                // burn own claims (may exceed -> revert)
                bool exp = amt <= mClaims[a][c];
                bool ok = _as(i, abi.encodeCall(pm.burn, (a, cur[c].toId(), amt)), 0);
                assertEq(ok, exp, "burn");
                if (ok) { mAcc(c, int256(amt), a); mClaims[a][c] -= amt; }
            } else if (op == 6) {
                // clear: exact positive delta (or a wrong amount)
                int256 cd = mDelta[a][c];
                uint256 x = (cd > 0 && _r(3) != 0) ? uint256(cd) : amt;
                bool exp = int256(x) == cd;
                bool ok = _as(i, abi.encodeCall(pm.clear, (cur[c], x)), 0);
                assertEq(ok, exp, "clear");
                if (ok) mAcc(c, -int256(x), a);
            } else if (op == 7) {
                // msg.value while a token is synced must revert and change nothing
                _as(i, abi.encodeCall(pm.sync, (cur[1])), 0);
                mSynced = 1; mReserves = mPmBal[1];
                bool ok = _as(i, abi.encodeCall(pm.settle, ()), amt == 0 ? 1 : amt);
                assertFalse(ok, "settle value while token synced");
                assertFalse(mSettle(a, amt == 0 ? 1 : amt), "model");
            } else {
                // take more than delta allows is fine within the lock; also a reverted take out of balance
                bool ok = _as(i, abi.encodeCall(pm.take, (cur[c], a, mPmBal[c] + 1)), 0);
                assertFalse(ok, "overdraw take");
            }
            ops++;
            _check("op");
        }
        // close out: everyone returns to zero (debts first, so the PoolManager holds what the credits need)
        for (uint256 pass; pass < 2; pass++)
        for (uint256 j; j < 2; j++) {
            for (uint256 c; c < 2; c++) {
                address a = acct[j];
                int256 d = mDelta[a][c];
                if (d > 0 && pass == 1) {
                    assertTrue(_as(j, abi.encodeCall(pm.take, (cur[c], a, uint256(d))), 0), "close take");
                    mAcc(c, -d, a); mPmBal[c] -= uint256(d);
                } else if (d < 0) {
                    uint256 owe = uint256(-d);
                    if (c == 1) {
                        _as(j, abi.encodeCall(pm.sync, (cur[1])), 0);
                        mSynced = 1; mReserves = mPmBal[1];
                        _payToken(j, owe); mPmBal[1] += owe;
                        assertTrue(_as(j, abi.encodeCall(pm.settle, ()), 0), "close settle");
                        assertTrue(mSettle(a, 0));
                    } else {
                        _as(j, abi.encodeCall(pm.sync, (cur[0])), 0);
                        mSynced = 0;
                        assertTrue(_as(j, abi.encodeCall(pm.settle, ()), owe), "close settle native");
                        assertTrue(mSettle(a, owe));
                    }
                }
            }
        }
        _check("closed");
        return "";
    }

    function _seed(uint256 seed) internal {
        rnd = seed;
        // seed PM with funds owned by nobody in the test so take() has something to pay from
        pm.unlock("");
        assertEq(ipm.getNonzeroDeltaCount(), 0);
        assertFalse(ipm.isUnlocked());
    }

    function test_acct_seeds() public {
        uint256 base = vm.envOr("ACCT_SEED", uint256(47));
        uint256 runs = vm.envOr("ACCT_RUNS", uint256(60));
        for (uint256 s; s < runs; s++) {
            _seed(uint256(keccak256(abi.encode(base, s))));
        }
        emit log_named_uint("ops", ops);
        emit log_named_uint("reverted subcalls", reverted);
    }
}
