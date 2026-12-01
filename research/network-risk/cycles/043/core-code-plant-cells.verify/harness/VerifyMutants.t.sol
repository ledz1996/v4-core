// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Each test here takes other users' funds with no balance change outside a transfer (plain tokens only).
// On the untouched tree every one of them must FAIL. On the tree with the named line deleted it passes.
//   tree-m112: src/PoolManager.sol:112 deleted (the CurrencyNotSettled check)
//   tree-m113: src/PoolManager.sol:113 deleted (Lock.lock)
//   tree-m361: src/PoolManager.sol:361 deleted (CurrencyReserves.resetCurrency in _settle)

import "./VBase.sol";

contract MutantTest is VBase {
    function setUp() public {
        _world(new GrantCoin());
    }

    function _after(string memory name, Purse memory before_) internal {
        Purse memory rook = _purse(address(this));
        _hanaLeaves();
        _yukiLeaves();
        console2.log(name);
        _show("  attacker before", before_);
        _show("  attacker after ", rook);
        _show("  hana after     ", _purse(address(hana)));
        _show("  yuki after     ", _purse(address(yuki)));
    }

    // ---- line 112

    function s_takeAll() external self {
        m.take(Currency.wrap(address(Y)), address(this), Y.balanceOf(address(m)));
        m.take(Currency.wrap(address(Z)), address(this), Z.balanceOf(address(m)));
        m.take(Currency.wrap(address(X)), address(this), X.balanceOf(address(m)));
        m.take(Currency.wrap(address(0)), address(this), address(m).balance);
    }

    function test_m112_take_everything_and_pay_nothing() public {
        Purse memory b = _purse(address(this));
        uint256 mgrY = Y.balanceOf(address(m));
        m.unlock(abi.encodeCall(this.s_takeAll, ()));
        assertEq(Y.balanceOf(address(this)), b.y + mgrY, "attacker did not receive the PoolManager's Y");
        assertEq(Y.balanceOf(address(m)), 0);
        _after("line 112 deleted: take everything, pay nothing", b);
        assertLt(Y.balanceOf(address(yuki)), 700e18, "yuki was paid Y although the PoolManager held none");
    }

    // ---- line 113

    function s_nothing() external self {}

    function tx_emptyUnlockThenTake() external self {
        m.unlock(abi.encodeCall(this.s_nothing, ()));
        m.take(Currency.wrap(address(Y)), address(this), Y.balanceOf(address(m)));
        m.take(Currency.wrap(address(Z)), address(this), Z.balanceOf(address(m)));
    }

    function test_m113_take_after_an_empty_unlock() public {
        Purse memory b = _purse(address(this));
        uint256 mgrY = Y.balanceOf(address(m));
        this.tx_emptyUnlockThenTake();
        assertEq(Y.balanceOf(address(this)), b.y + mgrY, "attacker did not receive the PoolManager's Y");
        _after("line 113 deleted: empty unlock, then take with no unlock", b);
    }

    // ---- line 361

    function s_repeatSettle(uint256 n) external self {
        m.sync(Currency.wrap(address(Y)));
        Y.transfer(address(m), 1e18);
        uint256 credit;
        for (uint256 i = 0; i < n; i++) {
            credit += m.settle();
        }
        m.take(Currency.wrap(address(Y)), address(this), credit);
    }

    function test_m361_one_payment_credited_many_times() public {
        Purse memory b = _purse(address(this));
        uint256 n = Y.balanceOf(address(m)) / 1e18;
        m.unlock(abi.encodeCall(this.s_repeatSettle, (n)));
        assertEq(Y.balanceOf(address(this)), b.y + (n - 1) * 1e18, "attacker did not gain n-1 tokens for one paid");
        _after("line 361 deleted: one payment of 1e18 Y, settled n times", b);
    }

    function s_riseRepeat(uint256 n) external self {
        m.sync(Currency.wrap(address(X)));
        GrantCoin(address(X)).systemAdjust(address(m), 7e18);
        uint256 credit;
        for (uint256 i = 0; i < n; i++) {
            credit += m.settle();
        }
        m.take(Currency.wrap(address(X)), address(this), credit);
    }

    function test_m361_one_rise_credited_many_times() public {
        Purse memory b = _purse(address(this));
        uint256 n = (X.balanceOf(address(m)) + 7e18) / 7e18;
        m.unlock(abi.encodeCall(this.s_riseRepeat, (n)));
        assertEq(X.balanceOf(address(this)), b.x + n * 7e18, "one rise was not credited n times");
        _after("line 361 deleted: one rise of 7e18 X with no transfer, settled n times", b);
    }
}
