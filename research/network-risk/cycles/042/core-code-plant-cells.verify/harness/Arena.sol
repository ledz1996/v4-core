// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {ModifyLiquidityParams} from "../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {Step, Puppet, EvilToken} from "./Kit.sol";

/// Shared arena: two attacker accounts (X1, X2), one honest account (H), a random script generator
/// for the attacker, and the checks. Every fuzz case runs inside one test function, which is one
/// transaction when forge runs without --isolate, so all callers share one transient storage.
abstract contract Arena is Test {
    using TransientStateLibrary for IPoolManager;

    uint160 internal constant SQRT_1_1 = 79228162514264337593543950336;
    uint8 internal constant IGNORED = 255;
    uint256 internal constant NCLS = 3;

    PoolManager internal pm;
    Puppet internal X1;
    Puppet internal X2;
    Puppet internal H;
    EvilToken internal evil;

    Currency[] internal cur; // currencies the attacker may name
    uint8[] internal cls; // asset class of each currency, IGNORED for the attacker's own token
    uint256[] internal unitW; // base units per currency unit (1, or the face unit)
    address[NCLS] internal clsTok; // token whose wallet balance measures the class; address(0) is the native balance
    PoolKey[] internal keys;

    uint256 internal rng;
    uint256 internal nSettle; // generated attacker steps that can reach _settle
    uint256 internal blocked; // honest native deposits that reverted and went through after sync(address(0))
    uint256 internal xLockedOk; // attacker unlocks that returned without revert
    uint256[NCLS] internal x0;
    uint256[NCLS] internal h0;

    function _r(uint256 n) internal returns (uint256) {
        rng = uint256(keccak256(abi.encode(rng)));
        return rng % n;
    }

    function _wallet(address a, uint256 c) internal view returns (uint256) {
        if (clsTok[c] == address(0)) return a.balance;
        (, bytes memory r) = clsTok[c].staticcall(abi.encodeWithSignature("balanceOf(address)", a));
        return abi.decode(r, (uint256));
    }

    function _xWealth(uint256 c) internal view returns (uint256) {
        return _wallet(address(X1), c) + _wallet(address(X2), c);
    }

    function _held(uint256 i) internal view returns (uint256) {
        if (cur[i].isAddressZero()) return address(pm).balance;
        return cur[i].balanceOf(address(pm));
    }

    function _claims(uint256 i) internal view returns (uint256 s) {
        uint256 id = cur[i].toId();
        s = pm.balanceOf(address(X1), id) + pm.balanceOf(address(X2), id) + pm.balanceOf(address(H), id)
            + pm.balanceOf(address(pm), id);
    }

    /// The manager holds at least what the outstanding claims of each asset class add up to.
    function _custody() internal view {
        for (uint256 c = 0; c < NCLS; c++) {
            uint256 owed;
            for (uint256 i = 0; i < cur.length; i++) {
                if (cls[i] == c) owed += _claims(i) * unitW[i];
            }
            assertGe(_wallet(address(pm), c), owed, "claims exceed holdings");
        }
    }

    // ---- attacker script generator ----

    function _who() internal returns (address) {
        uint256 k = _r(4);
        return k == 0 ? address(X1) : k == 1 ? address(X2) : k == 2 ? address(H) : address(pm);
    }

    function _amt(uint256 i) internal returns (uint256) {
        uint256 k = _r(18);
        if (k == 0) return 0;
        if (k == 1) return 1;
        if (k == 2) return 2;
        if (k == 3) return 1e12 - 1;
        if (k == 4) return 1e12;
        if (k == 5) return 1e12 + 1;
        if (k == 6) return 1e15;
        if (k == 7) return 1e18;
        if (k == 8) return 5e18;
        if (k == 9) return _held(i);
        if (k == 10) {
            unchecked {
                return _held(i) + 1;
            }
        }
        if (k == 11) return IPoolManager(address(pm)).getSyncedReserves();
        if (k == 12) return (uint256(1) << 127) - 1;
        if (k == 13) return uint256(1) << 127;
        if (k == 14) return type(uint256).max;
        if (k == 15) return _claims(i);
        return _r(1e19);
    }

    function _amtFor(uint256 i) internal virtual returns (uint256) {
        return _amt(i);
    }

    function _nativeAmt() internal returns (uint256) {
        uint256 k = _r(8);
        if (k == 0) return 1;
        if (k == 1) return 1e12 - 1;
        if (k == 2) return 1e12;
        if (k == 3) return 1e18;
        if (k == 4) return 999_999_999_999;
        if (k == 5) return 1e12 + 1;
        return _r(3e18);
    }

    function _id(Currency c) internal returns (uint256) {
        uint256 id = c.toId();
        if (_r(5) == 0) id |= uint256(_r(type(uint64).max) + 1) << 160; // dirty upper bits
        return id;
    }

    function _ops(Puppet self, Puppet other, uint256 n, uint256 depth) internal returns (Step[] memory steps) {
        steps = new Step[](n);
        for (uint256 j = 0; j < n; j++) {
            steps[j] = _op(self, other, depth);
        }
    }

    function _op(Puppet self, Puppet other, uint256 depth) internal returns (Step memory s) {
        IPoolManager m = IPoolManager(address(pm));
        uint256 k = _r(18);
        uint256 i = _r(cur.length);
        Currency c = cur[i];
        uint256 a = _amtFor(i);
        s.mode = _r(4) == 0 ? 0 : 1;
        s.target = address(pm);
        if (k <= 1) {
            s.data = abi.encodeCall(m.sync, (c));
        } else if (k == 2) {
            s.data = abi.encodeCall(m.settle, ());
            if (_r(3) == 0) s.value = _nativeAmt();
            nSettle++;
        } else if (k == 3) {
            s.data = abi.encodeCall(m.settleFor, (_who()));
            if (_r(3) == 0) s.value = _nativeAmt();
            nSettle++;
        } else if (k == 4 || k == 5) {
            s.data = abi.encodeCall(m.take, (c, _who(), a));
        } else if (k == 6) {
            s.data = abi.encodeCall(m.mint, (_who(), _id(c), a));
        } else if (k == 7) {
            s.data = abi.encodeCall(m.burn, (_who(), _id(c), a));
        } else if (k == 8) {
            s.data = abi.encodeCall(m.clear, (c, a));
        } else if (k == 9 || k == 10) {
            // raise the manager's balance of c without calling settle
            if (c.isAddressZero() || (unitW[i] > 1 && _r(2) == 0) || self.needsValue(c)) {
                s.target = address(self);
                s.data = abi.encodeCall(Puppet.force, (address(pm), _nativeAmt()));
            } else if (cls[i] == IGNORED) {
                s.target = address(evil);
                s.data = abi.encodeCall(EvilToken.setBalance, (address(pm), a));
            } else {
                s.target = Currency.unwrap(c);
                s.data = abi.encodeWithSignature("transfer(address,uint256)", address(pm), a % 20e18);
            }
        } else if (k == 11) {
            s.data = abi.encodeCall(m.unlock, (abi.encode(new Step[](0))));
        } else if (k == 12 && depth < 2) {
            s.mode = 2;
            s.data = abi.encode(_ops(self, other, 1 + _r(3), depth + 1));
        } else if (k == 13 && depth < 2) {
            s.target = address(other);
            s.data = abi.encodeCall(Puppet.run, (_ops(other, self, 1 + _r(3), depth + 1)));
        } else if (k == 14) {
            if (_r(2) == 0) {
                s.data = abi.encodeWithSignature("transfer(address,uint256,uint256)", _who(), c.toId(), a);
            } else {
                s.data = abi.encodeWithSignature(
                    "transferFrom(address,address,uint256,uint256)", address(H), address(self), c.toId(), a
                );
            }
        } else if (k == 15) {
            int256[5] memory dl = [int256(1e15), 1e17, -1e15, -1e17, -10e18];
            s.data = abi.encodeCall(
                m.modifyLiquidity,
                (keys[_r(keys.length)], ModifyLiquidityParams(-60, 60, dl[_r(5)], bytes32(uint256(1))), "")
            );
        } else {
            s.target = address(self);
            s.data = abi.encodeCall(Puppet.squareUp, (c, uint8(_r(4))));
            nSettle++;
        }
    }

    /// Steps that settle every open delta of both attacker accounts the way an honest router would.
    function _closeout() internal returns (Step[] memory steps) {
        steps = new Step[](cur.length * 2);
        for (uint256 i = 0; i < cur.length; i++) {
            uint8 style = X1.needsValue(cur[i]) ? 2 : 1;
            steps[2 * i] = Step(address(X1), 0, abi.encodeCall(Puppet.squareUp, (cur[i], style)), 0);
            steps[2 * i + 1] = Step(address(X2), 0, abi.encodeCall(Puppet.squareUp, (cur[i], style)), 0);
            nSettle += 2;
        }
    }

    function _concat(Step[] memory a, Step[] memory b) internal pure returns (Step[] memory o) {
        o = new Step[](a.length + b.length);
        for (uint256 i = 0; i < a.length; i++) {
            o[i] = a[i];
        }
        for (uint256 i = 0; i < b.length; i++) {
            o[a.length + i] = b[i];
        }
    }

    function _attackerLocked() internal {
        Step[] memory steps = _ops(X1, X2, 1 + _r(8), 0);
        uint256 k = _r(8);
        if (k < 5) steps = _concat(steps, _closeout());
        else if (k < 7) steps = _concat(_concat(steps, _ops(X1, X2, 1 + _r(3), 0)), _closeout());
        // k == 7: no closeout at all
        if (X1.locked(steps)) xLockedOk++;
    }

    function _attackerTopLevel() internal {
        Step[] memory steps = _ops(X1, X2, 1 + _r(4), 0);
        for (uint256 j = 0; j < steps.length; j++) {
            if (steps[j].mode == 0) steps[j].mode = 1;
        }
        X1.run(steps);
    }

    function _one(Puppet p, bytes memory data) internal returns (bool) {
        Step[] memory s = new Step[](1);
        s[0] = Step(address(p), 0, data, 0);
        return p.locked(s);
    }

    function _honestOp() internal virtual;

    /// True when the honest account cannot be expected to redeem claims of cur[i] (set by a derived test).
    function _skipHonestExit(uint256) internal view virtual returns (bool) {
        return false;
    }

    /// Everyone leaves. The attacker's exits may fail; the honest account's exits must all succeed.
    function _exits(int24 hLo, int24 hHi) internal {
        for (uint256 q = 0; q < keys.length; q++) {
            _one(X1, abi.encodeCall(Puppet.exitLiq, (keys[q], -60, 60, bytes32(uint256(1)))));
            _one(X2, abi.encodeCall(Puppet.exitLiq, (keys[q], -60, 60, bytes32(uint256(1)))));
        }
        for (uint256 i = 0; i < cur.length; i++) {
            if (cls[i] == IGNORED) continue;
            _one(X1, abi.encodeCall(Puppet.exitClaims, (cur[i])));
            _one(X2, abi.encodeCall(Puppet.exitClaims, (cur[i])));
        }
        for (uint256 q = 0; q < keys.length; q++) {
            assertTrue(
                _one(H, abi.encodeCall(Puppet.exitLiq, (keys[q], hLo, hHi, bytes32(0)))), "honest liquidity exit"
            );
        }
        for (uint256 i = 0; i < cur.length; i++) {
            if (cls[i] == IGNORED || _skipHonestExit(i)) continue;
            assertTrue(_one(H, abi.encodeCall(Puppet.exitClaims, (cur[i]))), "honest claims exit");
        }
    }
}
