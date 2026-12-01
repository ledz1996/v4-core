// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell settle-subtraction under A3. Enumeration of every attacker sequence over an alphabet that holds
// the fee collections, inside one unlock, on the same-unit face and on the face that rounds down to 1e12 wei.
// Run WITHOUT --isolate, with the block gas limit off. ENUM_LEN sets the length (default 4), ENUM_PREFIX fixes the
// first symbol (values 0 to 12) or the first two (value first + 13 * (second + 1)) so a longer length can be split over several forge runs, ENUM_NOFORCE=1 leaves out the forced sends.
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {Currency} from "../../src/types/Currency.sol";
import {Actor, Op, K} from "./Kit43.sol";
import {FeeWorldBase, FW, Bal} from "./FeeWorld.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";

struct Stat {
    uint256 total;
    uint256 completed; // the unlock went through
    uint256 gains; // sequences after which attacker plus payer hold more than their start
    uint256 maxGain; // wei
    uint256 gainsWithoutForce; // of those, sequences with no forced send
    uint256 exitFail; // sequences after which the honest full withdrawal reverted
    uint256 feeFail; // sequences after which the collection of the remaining fees reverted
    uint256 honestDiffers; // sequences after which the honest wallet differs from the control
    uint256 overBound; // sequences whose gain is above (number of forced sends) * (unit - 1)
    uint256 worstSeq;
}

abstract contract A3FeeEnumBase is FeeWorldBase {
    using TransientStateLibrary for IPoolManager;

    uint256 constant NSYM = 13;
    FW internal w;
    uint256 internal F;

    function setUp() public {
        w = _mk();
        F = _feeNat(w);
    }

    function _sym(uint256 s) internal view returns (Op memory o, bool force) {
        uint256 A = 1e15;
        if (s == 0) o = _op(K.SYNC, w.face, address(0), 0);
        else if (s == 1) o = _op(K.SYNC, address(0), address(0), 0);
        else if (s == 2) o = _op(K.SETTLE, address(0), address(0), 0);
        else if (s == 3) o = _op(K.SETTLE, address(0), address(0), A + 7);
        else if (s == 4) o = _op(K.PAY_TOKEN, w.face, address(0), A / w.unit);
        else if (s == 5) o = _op(K.TAKE, address(0), address(w.att), A);
        else if (s == 6) o = _op(K.TAKE, w.face, address(w.att), A / w.unit);
        else if (s == 7) (o, force) = (_op(K.FORCE_NATIVE, address(0), address(0), w.unit > 1 ? w.unit - 1 : 1), true);
        else if (s == 8) (o, force) = (_op(K.FORCE_NATIVE, address(0), address(0), F), true);
        else if (s == 9) o = _op(K.COLLECT, address(w.col), address(0), 0);
        else if (s == 10) o = _op(K.COLLECT, address(w.col), address(0), F / 3 + 1);
        else if (s == 11) o = _op(K.COLLECT, address(w.col), w.face, 0);
        else o = _op(K.SETTLE_FOR, address(w.payer), address(0), 0);
    }

    function one(uint256 i, uint256 len, int256 prefix, bool noForce, uint256 ctlNat, uint256 ctlX)
        external
        returns (bool ran, bool ok, uint256 g, uint256 nForce, bool e, bool f, bool differs)
    {
        Op[] memory ops = new Op[](len + 6);
        uint256 v = i;
        for (uint256 j = 0; j < len; j++) {
            uint256 s;
            if (j == 0 && prefix >= 0) {
                s = uint256(prefix) % NSYM;
            } else if (j == 1 && prefix >= int256(NSYM)) {
                s = uint256(prefix) / NSYM - 1;
            } else {
                s = v % NSYM;
                v /= NSYM;
            }
            (Op memory o, bool force) = _sym(s);
            if (force) nForce++;
            ops[j] = _try(_ops(o));
        }
        if (nForce > 0 && noForce) return (false, false, 0, nForce, true, true, false);
        ran = true;
        // close: settle an open bracket if that is possible, then pay every debt and take every credit
        ops[len] = _try(_ops(_op(K.SETTLE, address(0), address(0), 0)));
        ops[len + 1] = _op(K.SYNC, address(0), address(0), 0);
        Op[] memory p = new Op[](2);
        p[0] = _op(K.TAKE_ALL, w.face, address(0), 0);
        p[1] = _op(K.TAKE_ALL, address(0), address(0), 0);
        ops[len + 2] = _call(w.payer, p);
        ops[len + 3] = _op(K.CLOSE, address(0), address(0), 0);
        ops[len + 4] = _op(K.CLOSE, w.face, address(0), 0);
        ops[len + 5] = _op(K.TAKE_ALL, address(0), address(0), 0);

        uint256 snap = vm.snapshotState();
        (ok,) = w.att.run(ops);
        require(
            !IPoolManager(address(w.m)).isUnlocked() && IPoolManager(address(w.m)).getNonzeroDeltaCount() == 0,
            "lock or delta count left"
        );
        uint256 two = _bal(w, address(w.att)).natTotal + _bal(w, address(w.payer)).natTotal;
        require(_bal(w, address(w.att)).x + _bal(w, address(w.payer)).x <= 2 * FUND, "X gained");
        if (two > 2 * FUND) g = two - 2 * FUND;
        (e, f) = _finish(w);
        differs = e && (address(w.honest).balance != ctlNat || _bal(w, address(w.honest)).x != ctlX);
        vm.revertToStateAndDelete(snap);
    }

    function _enumerate() internal {
        uint256 len = vm.envOr("ENUM_LEN", uint256(4));
        int256 prefix = vm.envOr("ENUM_PREFIX", int256(-1));
        bool noForce = vm.envOr("ENUM_NOFORCE", uint256(0)) == 1;
        uint256 free = prefix >= int256(NSYM) ? len - 2 : (prefix >= 0 ? len - 1 : len);
        uint256 n = NSYM ** free;
        Stat memory st;
        // control
        uint256 snap = vm.snapshotState();
        (bool e0, bool f0) = _finish(w);
        require(e0 && f0, "control");
        uint256 ctlNat = address(w.honest).balance;
        uint256 ctlX = _bal(w, address(w.honest)).x;
        vm.revertToStateAndDelete(snap);

        for (uint256 i = 0; i < n; i++) {
            // each sequence runs in its own call frame so the memory it uses is released
            (bool ran, bool ok, uint256 g, uint256 nForce, bool e, bool f, bool differs) =
                this.one(i, len, prefix, noForce, ctlNat, ctlX);
            if (!ran) continue;
            st.total++;
            if (ok) st.completed++;
            if (g > 0) {
                st.gains++;
                if (nForce == 0) st.gainsWithoutForce++;
                if (g > st.maxGain) {
                    st.maxGain = g;
                    st.worstSeq = i;
                }
                if (g > nForce * (w.unit - 1)) st.overBound++;
            }
            if (!e) st.exitFail++;
            if (!f) st.feeFail++;
            if (differs) st.honestDiffers++;
        }
        emit log_named_uint("face unit in wei", w.unit);
        emit log_named_uint("sequence length", len);
        emit log_named_int("fixed first symbol (-1 = none)", prefix);
        emit log_named_uint("forced sends left out (1 = yes)", noForce ? 1 : 0);
        emit log_named_uint("sequences run", st.total);
        emit log_named_uint("unlock completed", st.completed);
        emit log_named_uint("sequences with a gain", st.gains);
        emit log_named_uint("of those, with no forced send in the sequence", st.gainsWithoutForce);
        emit log_named_uint("largest gain, wei", st.maxGain);
        emit log_named_uint("index of the sequence with the largest gain", st.worstSeq);
        emit log_named_uint("gain above (forced sends) * (unit - 1)", st.overBound);
        emit log_named_uint("honest full withdrawal reverted", st.exitFail);
        emit log_named_uint("collection of the remaining fees reverted", st.feeFail);
        emit log_named_uint("honest wallet differs from the control after a completed withdrawal", st.honestDiffers);
        assertEq(st.gainsWithoutForce, 0, "a gain with no forced send");
        assertEq(st.overBound, 0, "a gain above the rounding bound");
        assertEq(st.honestDiffers, 0, "honest wallet differs from control");
        if (w.unit == 1) {
            assertEq(st.gains, 0, "a gain on the same-unit face");
            assertEq(st.exitFail + st.feeFail, 0, "a payout failed on the same-unit face");
        }
    }
}

contract A3FeeEnumSameUnit is A3FeeEnumBase {
    function kind() internal pure override returns (uint256) {
        return 1;
    }

    function test_enum() public {
        _enumerate();
    }
}

contract A3FeeEnumUnit1e12 is A3FeeEnumBase {
    function kind() internal pure override returns (uint256) {
        return 2;
    }

    function test_enum() public {
        _enumerate();
    }
}
