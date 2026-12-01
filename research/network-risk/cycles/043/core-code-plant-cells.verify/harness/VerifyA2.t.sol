// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cell unlock-close under A2. Lines src/PoolManager.sol:112, :113, :361 as written.
// The currency X changes the PoolManager's balance with no transfer. Two routes: GrantCoin and IndexCoin.

import "./VBase.sol";

abstract contract A2Suite is VBase {
    uint256 constant R = 7e18;
    uint256 tol; // wei of rounding allowed (0 for GrantCoin)
    bool globalChange; // true when the change also moves the wallets of other holders (a rebase)

    struct Out {
        Purse rook;
        Purse mol;
        Purse hana;
        Purse yuki;
    }

    function _newX() internal virtual returns (PlainCoin);
    /// change the PoolManager's X balance by about `change` with no transfer; returns the exact change
    function _move(int256 change) internal virtual returns (int256);

    function setUp() public {
        _world(_newX());
    }

    function _finish() internal returns (Out memory o) {
        _closed();
        _hanaLeaves();
        _closed();
        _yukiLeaves();
        _closed();
        o.rook = _purse(address(this));
        o.mol = _purse(address(mole));
        o.hana = _purse(address(hana));
        o.yuki = _purse(address(yuki));
    }

    /// the control: the same balance change happens at top level and the attacker does nothing
    function _control(int256 change) internal returns (Out memory o) {
        uint256 id = vm.snapshotState();
        if (change != 0) _move(change);
        o = _finish();
        vm.revertToState(id);
    }

    function _near(uint256 a, uint256 b, string memory what) internal view {
        assertApproxEqAbs(a, b, tol, what);
    }

    /// for amounts the honest user is short after a fall: the PoolManager keeps 1 wei of rounding dust per
    /// liquidity position, and that dust absorbs up to 2 wei of the fall
    function _nearDust(uint256 a, uint256 b, string memory what) internal view {
        assertApproxEqAbs(a, b, tol + 2, what);
    }

    function _samePurse(Purse memory a, Purse memory b, string memory who) internal view {
        _near(a.x, b.x, string.concat(who, " X"));
        _near(a.y, b.y, string.concat(who, " Y"));
        _near(a.z, b.z, string.concat(who, " Z"));
        _near(a.n, b.n, string.concat(who, " native"));
        _near(a.cx, b.cx, string.concat(who, " X claims"));
        _near(a.cy, b.cy, string.concat(who, " Y claims"));
        _near(a.cz, b.cz, string.concat(who, " Z claims"));
        _near(a.cn, b.cn, string.concat(who, " native claims"));
    }

    function _otherCurrenciesSame(Purse memory a, Purse memory b, string memory who) internal view {
        _near(a.y, b.y, string.concat(who, " Y"));
        _near(a.z, b.z, string.concat(who, " Z"));
        _near(a.n, b.n, string.concat(who, " native"));
        _near(a.cy, b.cy, string.concat(who, " Y claims"));
        _near(a.cz, b.cz, string.concat(who, " Z claims"));
        _near(a.cn, b.cn, string.concat(who, " native claims"));
    }

    function _attackerX(Out memory o) internal pure returns (uint256) {
        return o.rook.x + o.mol.x;
    }

    function _report(string memory name, Out memory c, Out memory a) internal view {
        console2.log(name);
        _show("  control  attacker", c.rook);
        _show("  attack   attacker", a.rook);
        _show("  attack   mole    ", a.mol);
        _show("  control  hana    ", c.hana);
        _show("  attack   hana    ", a.hana);
        _show("  control  yuki    ", c.yuki);
        _show("  attack   yuki    ", a.yuki);
    }

    // ------------------------------------------------------------------ steps (run inside an unlock)

    function s_syncSettleTake() external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(X)));
        paid = m.settle();
        if (paid > 0) m.take(Currency.wrap(address(X)), address(this), paid);
    }

    function s_bracket() external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(X)));
        _move(int256(R));
        paid = m.settle();
        m.take(Currency.wrap(address(X)), address(this), paid);
    }

    function _swapXForY(uint256 amountIn) internal returns (uint256 yOut) {
        bool zf1 = Currency.unwrap(kXY.currency0) == address(X);
        BalanceDelta d = m.swap(kXY, SwapParams(zf1, -int256(amountIn), zf1 ? PMIN : PMAX), "");
        int128 out = zf1 ? d.amount1() : d.amount0();
        yOut = uint256(uint128(out));
        m.take(Currency.wrap(address(Y)), address(this), yOut);
    }

    function s_bracketSwap() external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(X)));
        _move(int256(R));
        paid = m.settle();
        _swapXForY(paid);
    }

    function s_paidSwap(uint256 amountIn) external self {
        m.sync(Currency.wrap(address(X)));
        X.transfer(address(m), amountIn);
        uint256 paid = m.settle();
        _swapXForY(paid);
    }

    function s_riseAfterSettle() external self returns (uint256 total) {
        m.sync(Currency.wrap(address(X)));
        total += m.settle();
        _move(int256(R));
        total += m.settle(); // the synced currency was reset at line 361: this is the native path with no value
        m.sync(Currency.wrap(address(X)));
        total += m.settle();
        if (total > 0) m.take(Currency.wrap(address(X)), address(this), total);
    }

    function s_syncOnly() external self {
        m.sync(Currency.wrap(address(X)));
    }

    function s_settleTake() external self returns (uint256 paid) {
        paid = m.settle();
        if (paid > 0) m.take(Currency.wrap(address(X)), address(this), paid);
    }

    /// run as the mole: msg.sender of this function is the mole, and the mole makes the PoolManager calls
    function s_moleSettleTake() external self {
        uint256 paid = abi.decode(mole.exec(address(m), 0, abi.encodeCall(m.settle, ())), (uint256));
        if (paid > 0) {
            mole.exec(address(m), 0, abi.encodeCall(m.take, (Currency.wrap(address(X)), address(mole), paid)));
        }
    }

    function x_moveThenRevert() external self {
        _move(int256(R));
        revert("inner");
    }

    function x_fullBracketThenRevert() external self {
        m.sync(Currency.wrap(address(X)));
        _move(int256(R));
        uint256 paid = m.settle();
        m.take(Currency.wrap(address(X)), address(this), paid);
        revert("inner");
    }

    function s_innerRevert() external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(X)));
        try this.x_moveThenRevert() {} catch {}
        paid = m.settle();
        if (paid > 0) m.take(Currency.wrap(address(X)), address(this), paid);
        try this.x_fullBracketThenRevert() {} catch {}
    }

    function s_double() external self returns (uint256 first, uint256 rest) {
        m.sync(Currency.wrap(address(X)));
        _move(int256(R));
        first = m.settle();
        rest += m.settle();
        m.sync(Currency.wrap(address(X)));
        rest += m.settle();
        m.sync(Currency.wrap(address(X)));
        rest += m.settleFor(address(this));
        m.take(Currency.wrap(address(X)), address(this), first + rest);
    }

    function s_fallBracket() external self returns (bytes memory err) {
        m.sync(Currency.wrap(address(X)));
        _move(-int256(R));
        bool ok;
        (ok, err) = address(m).call(abi.encodeCall(m.settle, ()));
        require(!ok, "settle did not revert after a fall");
    }

    function s_fallThenPay() external self returns (uint256 paid) {
        m.sync(Currency.wrap(address(X)));
        int256 moved = _move(-int256(R));
        X.transfer(address(m), uint256(-moved) + 1e18);
        paid = m.settle();
        m.take(Currency.wrap(address(X)), address(this), paid);
    }

    function s_dipRecover() external self returns (uint256 paid) {
        _move(-int256(R));
        m.sync(Currency.wrap(address(X)));
        _move(int256(R));
        paid = m.settle();
        m.take(Currency.wrap(address(X)), address(this), paid);
    }

    // ------------------------------------------------------------------ one-transaction wrappers

    function tx_twoUnlocks() external self returns (uint256 paid) {
        m.unlock(abi.encodeCall(this.s_syncOnly, ()));
        // state left after the lock closed at line 113
        require(Peek.lock(m) == 0 && Peek.count(m) == 0, "not closed between the unlocks");
        require(Peek.cur(m) == address(X), "synced currency did not survive the lock close");
        _move(int256(R));
        paid = abi.decode(m.unlock(abi.encodeCall(this.s_settleTake, ())), (uint256));
    }

    function tx_lockedSyncThenMole() external self {
        m.sync(Currency.wrap(address(X))); // no unlock is open
        _move(int256(R));
        mole.open(abi.encodeCall(this.s_moleSettleTake, ()));
    }

    // ------------------------------------------------------------------ tests: rises

    function test_rise_before_sync() public {
        Out memory c = _control(int256(R));
        _move(int256(R));
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_syncSettleTake, ())), (uint256));
        assertEq(paid, 0, "a rise before sync was credited");
        Out memory a = _finish();
        _report("rise before sync", c, a);
        _samePurse(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_between_sync_and_settle() public {
        Out memory c = _control(int256(R));
        Out memory c0 = _control(0);
        uint256 mgrBefore = X.balanceOf(address(m));
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_bracket, ())), (uint256));
        _near(paid, R, "credit is not the rise");
        _near(X.balanceOf(address(m)), mgrBefore, "PoolManager X after the attacker left");
        Out memory a = _finish();
        _report("rise between sync and settle", c, a);
        _near(_attackerX(a), _attackerX(c) + R, "attacker gain is not exactly one rise");
        _otherCurrenciesSame(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana vs control with the same rise");
        _samePurse(a.yuki, c.yuki, "yuki vs control with the same rise");
        _samePurse(a.yuki, c0.yuki, "yuki vs control with no change");
        _otherCurrenciesSame(a.hana, c0.hana, "hana vs control with no change");
    }

    function test_rise_in_bracket_swapped_to_other_currency() public {
        // control: the same rise happens outside any bracket and the attacker pays the swap from its own X
        uint256 id = vm.snapshotState();
        _move(int256(R));
        m.unlock(abi.encodeCall(this.s_paidSwap, (R)));
        Out memory c = _finish();
        vm.revertToState(id);

        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_bracketSwap, ())), (uint256));
        _near(paid, R, "credit is not the rise");
        Out memory a = _finish();
        _report("rise in bracket, swapped to Y", c, a);
        // the attacker holds the same Y as a payer would, and kept the R of X the payer spent
        _near(a.rook.y, c.rook.y, "attacker Y");
        _near(a.rook.x, c.rook.x + R, "attacker X");
        _samePurse(a.hana, c.hana, "hana vs paying control");
        _samePurse(a.yuki, c.yuki, "yuki vs paying control");
    }

    function test_rise_between_settle_and_end_of_unlock() public {
        Out memory c = _control(int256(R));
        uint256 total = abi.decode(m.unlock(abi.encodeCall(this.s_riseAfterSettle, ())), (uint256));
        assertEq(total, 0, "a rise after settle was credited");
        _closed();
        uint256 later = abi.decode(m.unlock(abi.encodeCall(this.s_syncSettleTake, ())), (uint256));
        assertEq(later, 0, "a rise after settle was credited in a later unlock");
        Out memory a = _finish();
        _report("rise between settle and end of unlock", c, a);
        _samePurse(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_between_two_unlocks_of_one_transaction() public {
        Out memory c = _control(int256(R));
        uint256 paid = this.tx_twoUnlocks();
        _near(paid, R, "credit is not the rise");
        Out memory a = _finish();
        _report("rise between two unlocks of one transaction", c, a);
        _near(_attackerX(a), _attackerX(c) + R, "attacker gain is not exactly one rise");
        _otherCurrenciesSame(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_after_locked_sync_credited_to_second_account() public {
        Out memory c = _control(int256(R));
        this.tx_lockedSyncThenMole();
        Out memory a = _finish();
        _report("locked sync by one account, settle by another", c, a);
        _near(a.mol.x, R, "the second account was not credited the rise");
        _near(_attackerX(a), _attackerX(c) + R, "the pair gained more or less than one rise");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_while_attacker_sync_is_open_and_honest_user_acts() public {
        // without --isolate every call of this test shares one transient storage: the worst case for the honest user
        uint256 id = vm.snapshotState();
        _move(int256(R));
        hana.claim(address(X), 1e18);
        hana.claim(address(0), 1 ether);
        hana.claim(address(Y), 1e18);
        Out memory c = _finish();
        vm.revertToState(id);

        m.sync(Currency.wrap(address(X))); // attacker, locked, left open
        _move(int256(R));
        hana.claim(address(X), 1e18);
        _closed();
        hana.claim(address(0), 1 ether);
        hana.claim(address(Y), 1e18);
        _closed();
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_settleTake, ())), (uint256));
        assertEq(paid, 0, "the attacker was credited after the honest user's own sync and settle");
        Out memory a = _finish();
        _report("attacker sync left open, honest user acts", c, a);
        _samePurse(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_inside_reverted_inner_call() public {
        Out memory c = _control(0);
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_innerRevert, ())), (uint256));
        assertEq(paid, 0, "a rolled back rise was credited");
        Out memory a = _finish();
        _report("rise inside a reverted inner call", c, a);
        _samePurse(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    function test_rise_is_credited_once() public {
        Out memory c = _control(int256(R));
        (uint256 first, uint256 rest) = abi.decode(m.unlock(abi.encodeCall(this.s_double, ())), (uint256, uint256));
        _near(first, R, "first credit");
        assertEq(rest, 0, "the rise was credited again");
        Out memory a = _finish();
        _report("one rise, four settles", c, a);
        _near(_attackerX(a), _attackerX(c) + R, "attacker gain is not exactly one rise");
        _samePurse(a.hana, c.hana, "hana");
        _samePurse(a.yuki, c.yuki, "yuki");
    }

    // ------------------------------------------------------------------ tests: falls

    function test_fall_between_sync_and_settle() public {
        Out memory c = _control(-int256(R));
        Out memory c0 = _control(0);
        bytes memory err = abi.decode(m.unlock(abi.encodeCall(this.s_fallBracket, ())), (bytes));
        assertEq(err, abi.encodeWithSignature("Panic(uint256)", 0x11), "settle after a fall is not Panic(0x11)");
        _closed();
        console2.log("after the unlock: synced currency", Peek.cur(m), "stale reserves", Peek.res(m));
        Out memory a = _finish();
        _report("fall between sync and settle", c, a);
        _samePurse(a.rook, c.rook, "attacker");
        _samePurse(a.hana, c.hana, "hana vs control with the same fall");
        _samePurse(a.yuki, c0.yuki, "yuki vs control with no change");
        _otherCurrenciesSame(a.hana, c0.hana, "hana other currencies vs control with no change");
        _nearDust(a.hana.cx, R, "hana is not left with exactly the fall as unpaid X claims");
    }

    function test_fall_outside_any_bracket() public {
        Out memory c0 = _control(0);
        _move(-int256(R));
        Out memory a = _finish();
        _report("fall outside any bracket (control is no change)", c0, a);
        _otherCurrenciesSame(a.rook, c0.rook, "attacker other currencies");
        _samePurse(a.yuki, c0.yuki, "yuki");
        _otherCurrenciesSame(a.hana, c0.hana, "hana other currencies");
        _nearDust(a.hana.cx, R, "hana unpaid X claims");
        if (!globalChange) {
            _samePurse(a.rook, c0.rook, "attacker");
            _nearDust(a.hana.x + R, c0.hana.x, "hana X short by the fall");
        }
    }

    function test_fall_in_bracket_then_attacker_pays() public {
        Out memory c = _control(-int256(R));
        Out memory c0 = _control(0);
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_fallThenPay, ())), (uint256));
        _near(paid, 1e18, "credit is not the payment less the fall");
        Out memory a = _finish();
        _report("fall in bracket, attacker pays the fall plus 1e18 (control is the same fall, no attacker)", c, a);
        _near(_attackerX(a) + R, _attackerX(c), "attacker did not lose the fall");
        _otherCurrenciesSame(a.rook, c.rook, "attacker other currencies");
        _samePurse(a.yuki, c0.yuki, "yuki");
        _otherCurrenciesSame(a.hana, c0.hana, "hana other currencies");
        _nearDust(a.hana.x, c.hana.x + R, "hana X: the attacker refilled the fall");
        _near(a.hana.cx, 0, "hana unpaid X claims");
    }

    function test_dip_and_recover_around_sync() public {
        Out memory c0 = _control(0);
        uint256 paid = abi.decode(m.unlock(abi.encodeCall(this.s_dipRecover, ())), (uint256));
        _near(paid, R, "credit is not the recovery");
        Out memory a = _finish();
        _report("dip before sync, recovery before settle (control is no change)", c0, a);
        _near(_attackerX(a), _attackerX(c0) + R, "attacker X");
        _otherCurrenciesSame(a.rook, c0.rook, "attacker other currencies");
        _samePurse(a.yuki, c0.yuki, "yuki");
        _otherCurrenciesSame(a.hana, c0.hana, "hana other currencies");
        _nearDust(a.hana.cx, R, "hana unpaid X claims");
    }

    // ------------------------------------------------------------------ claims held across a fall

    function s_claimIn(uint256 d) external self {
        m.mint(address(this), uint256(uint160(address(X))), d);
        m.sync(Currency.wrap(address(X)));
        X.transfer(address(m), d);
        m.settle();
        // share rounding of a rebasing token: top up or take the dust
        int256 left = Peek.delta(m, address(this), address(X));
        if (left < 0) {
            m.sync(Currency.wrap(address(X)));
            X.transfer(address(m), uint256(-left));
            m.settle();
            left = Peek.delta(m, address(this), address(X));
        }
        if (left > 0) m.take(Currency.wrap(address(X)), address(this), uint256(left));
    }

    function s_claimOut(uint256 d, bool swapToY) external self {
        m.burn(address(this), uint256(uint160(address(X))), d);
        if (swapToY) _swapXForY(d);
        else m.take(Currency.wrap(address(X)), address(this), d);
    }

    function _tenth() internal view returns (int256) {
        return -int256(X.balanceOf(address(m)) / 10);
    }

    /// the attacker turns 50 X into claims, the PoolManager's X balance falls by a tenth, the attacker leaves
    function _acrossFall(bool swapToY, string memory name) internal {
        Out memory c0 = _control(0);
        // control: the same fall of a tenth, attacker idle
        uint256 id = vm.snapshotState();
        _move(_tenth());
        Out memory c = _finish();
        vm.revertToState(id);

        // paying control for the swap: the same fall, then the attacker swaps 50 X from its wallet for Y
        Out memory cp;
        if (swapToY) {
            id = vm.snapshotState();
            _move(_tenth());
            m.unlock(abi.encodeCall(this.s_paidSwap, (50e18)));
            cp = _finish();
            vm.revertToState(id);
        }

        m.unlock(abi.encodeCall(this.s_claimIn, (50e18)));
        _closed();
        uint256 mgrBefore = X.balanceOf(address(m));
        _move(_tenth());
        console2.log("PoolManager X before and after the fall", mgrBefore, X.balanceOf(address(m)));
        m.unlock(abi.encodeCall(this.s_claimOut, (50e18, swapToY)));
        Out memory a = _finish();
        _report(name, c, a);
        _show("  no change hana    ", c0.hana);
        // users of the other currencies
        _samePurse(a.yuki, c0.yuki, "yuki vs control with no change");
        _near(a.hana.z, c0.hana.z, "hana Z");
        _near(a.hana.n, c0.hana.n, "hana native");
        _near(a.rook.z, c0.rook.z, "attacker Z");
        _near(a.rook.n, c0.rook.n, "attacker native");
        if (!swapToY) {
            _near(a.hana.y, c0.hana.y, "hana Y");
            _near(a.rook.y, c0.rook.y, "attacker Y");
        } else {
            _show("  paying control attacker", cp.rook);
            _show("  paying control hana    ", cp.hana);
            // against a swapper who pays 50 X after the fall, every Y balance is the same: the difference is in X
            _near(a.hana.y, cp.hana.y, "hana Y vs paying control");
            _near(a.rook.y, cp.rook.y, "attacker Y vs paying control");
            _near(a.hana.x + a.hana.cx, cp.hana.x + cp.hana.cx, "hana X paid plus X unpaid vs paying control");
        }
    }

    function test_claims_held_across_a_fall() public {
        _acrossFall(false, "50 X held as claims across a fall of a tenth, taken as X (control: same fall, attacker idle)");
    }

    function test_claims_held_across_a_fall_swapped_to_other_currency() public {
        _acrossFall(true, "50 X held as claims across a fall of a tenth, swapped to Y (control: same fall, attacker idle)");
    }
}

contract A2GrantTest is A2Suite {
    function _newX() internal override returns (PlainCoin) {
        tol = 0;
        return new GrantCoin();
    }

    function _move(int256 change) internal override returns (int256) {
        GrantCoin(address(X)).systemAdjust(address(m), change);
        return change;
    }
}

contract A2IndexTest is A2Suite {
    function _newX() internal override returns (PlainCoin) {
        tol = 1e6; // 1e-12 of one token: rounding of shares times index
        globalChange = true;
        return new IndexCoin();
    }

    function _move(int256 change) internal override returns (int256) {
        IndexCoin t = IndexCoin(address(X));
        uint256 b = t.balanceOf(address(m));
        uint256 nb = uint256(int256(b) + change);
        t.setIndex(t.index() * nb / b);
        return int256(t.balanceOf(address(m))) - int256(b);
    }
}
