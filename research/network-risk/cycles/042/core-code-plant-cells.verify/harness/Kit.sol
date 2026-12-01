// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Verifier harness for cycle 42. Written from src/ and the interfaces only.
// It shares no code with the researcher's work directory.

import {Vm} from "forge-std/Vm.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../src/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {PoolId} from "../src/types/PoolId.sol";
import {ModifyLiquidityParams} from "../src/types/PoolOperation.sol";
import {StateLibrary} from "../src/libraries/StateLibrary.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";

/// One scripted call. mode 0: must succeed. mode 1: a failure is swallowed.
/// mode 2: data is abi.encode(Step[]) and runs in a frame that always reverts.
struct Step {
    address target;
    uint256 value;
    bytes data;
    uint8 mode;
}

/// Sends its whole value to `to` without calling it.
contract Bomb {
    constructor(address to) payable {
        selfdestruct(payable(to));
    }
}

/// An account that plays a script against the manager, inside or outside a lock.
contract Puppet is IUnlockCallback {
    using StateLibrary for IPoolManager;
    using TransientStateLibrary for IPoolManager;

    address public boss;
    IPoolManager public pm;
    mapping(address => bool) public friend;
    mapping(Currency => uint256) public unitOf; // native wei per token unit, 0 for ordinary tokens
    mapping(Currency => bool) public needsValue; // face whose transfer must carry value
    bytes public lastErr; // return data of the last swallowed failure
    uint256 public swallowed; // number of swallowed failures

    constructor(IPoolManager _pm) {
        boss = msg.sender;
        pm = _pm;
    }

    modifier auth() {
        require(msg.sender == boss || friend[msg.sender] || msg.sender == address(this), "auth");
        _;
    }

    receive() external payable {}

    function befriend(address f) external auth {
        friend[f] = true;
    }

    function setFace(Currency c, uint256 unit, bool valueFace) external auth {
        unitOf[c] = unit;
        needsValue[c] = valueFace;
    }

    // ---- script runners ----

    function run(Step[] memory steps) public payable auth {
        _exec(steps);
    }

    function locked(Step[] memory steps) external auth returns (bool ok) {
        try pm.unlock(abi.encode(steps)) {
            ok = true;
        } catch {
            ok = false;
        }
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm), "pm");
        _exec(abi.decode(data, (Step[])));
        return "";
    }

    function doomed(Step[] memory steps) external {
        require(msg.sender == address(this), "self");
        _exec(steps);
        revert("doomed");
    }

    function force(address to, uint256 amt) external auth {
        new Bomb{value: amt}(to);
    }

    function _exec(Step[] memory steps) internal {
        for (uint256 i = 0; i < steps.length; i++) {
            Step memory s = steps[i];
            if (s.mode == 2) {
                try this.doomed(abi.decode(s.data, (Step[]))) {} catch {}
                continue;
            }
            (bool ok, bytes memory ret) = s.target.call{value: s.value}(s.data);
            if (!ok) {
                if (s.mode == 0) {
                    assembly {
                        revert(add(ret, 32), mload(ret))
                    }
                }
                lastErr = ret;
                swallowed++;
            }
        }
    }

    // ---- helpers an account would write for itself ----

    function _xfer(Currency c, uint256 amt) internal {
        (bool ok, bytes memory r) = Currency.unwrap(c).call{value: needsValue[c] ? amt : 0}(
            abi.encodeWithSignature("transfer(address,uint256)", address(pm), amt)
        );
        require(ok && (r.length == 0 || abi.decode(r, (bool))), "xfer");
    }

    /// style 0: the repository's CurrencySettler order (no sync before a native settle).
    /// style 1: sync first in every case. style 2: sync, forced native transfer, settle (a native face only).
    /// style 3: no sync at all before the transfer (relies on whatever is synced).
    function _pay(Currency c, uint256 amt, uint8 style) internal {
        if (c.isAddressZero()) {
            if (style == 1) pm.sync(c);
            pm.settle{value: amt}();
        } else if (style == 2) {
            pm.sync(c);
            new Bomb{value: amt * unitOf[c]}(address(pm));
            pm.settle();
        } else if (style == 3) {
            _xfer(c, amt);
            pm.settle();
        } else {
            pm.sync(c);
            _xfer(c, amt);
            pm.settle();
        }
    }

    function squareUp(Currency c, uint8 style) public auth {
        int256 d = pm.currencyDelta(address(this), c);
        if (d > 0) pm.take(c, address(this), uint256(d));
        else if (d < 0) _pay(c, uint256(-d), style);
    }

    function depositClaims(Currency c, uint256 amt, uint8 style) external auth {
        _pay(c, amt, style);
        pm.mint(address(this), c.toId(), amt);
    }

    function withdrawClaims(Currency c, uint256 amt) external auth {
        pm.burn(address(this), c.toId(), amt);
        pm.take(c, address(this), amt);
    }

    function liq(PoolKey memory key, int24 lo, int24 hi, int256 dL, bytes32 salt, uint8 style) external auth {
        pm.modifyLiquidity(key, ModifyLiquidityParams(lo, hi, dL, salt), "");
        squareUp(key.currency0, style);
        squareUp(key.currency1, style);
    }

    function positionLiquidity(PoolKey memory key, int24 lo, int24 hi, bytes32 salt) public view returns (uint128) {
        bytes32 pid = keccak256(abi.encodePacked(address(this), lo, hi, salt));
        return pm.getPositionLiquidity(key.toId(), pid);
    }

    function exitLiq(PoolKey memory key, int24 lo, int24 hi, bytes32 salt) external auth {
        uint128 l = positionLiquidity(key, lo, hi, salt);
        if (l == 0) return;
        pm.modifyLiquidity(key, ModifyLiquidityParams(lo, hi, -int256(uint256(l)), salt), "");
        squareUp(key.currency0, 1);
        squareUp(key.currency1, 1);
    }

    function exitClaims(Currency c) external auth {
        uint256 b = pm.balanceOf(address(this), c.toId());
        if (b == 0) return;
        pm.burn(address(this), c.toId(), b);
        pm.take(c, address(this), b);
    }
}

/// A token an attacker would deploy: the balance it reports is whatever its owner sets.
contract EvilToken {
    mapping(address => uint256) public balanceOf;

    function setBalance(address a, uint256 v) external {
        balanceOf[a] = v;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        unchecked {
            balanceOf[msg.sender] -= v;
            balanceOf[to] += v;
        }
        return true;
    }
}

/// A native face with its own unit. One token unit is `unit` wei of the native asset.
/// balanceOf rounds down. The move stands for a transfer precompile: it debits `from` without a call from it
/// and credits `to` without calling it, and it is undone when the frame reverts.
/// unit = 1 is a face with the native unit, unit = 1e12 is a 6 decimal face of an 18 decimal native asset.
contract UnitFace {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    uint256 public immutable unit;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(uint256 _unit) {
        unit = _unit;
    }

    function decimals() external view returns (uint8) {
        return unit == 1 ? 18 : 6;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / unit;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        _move(msg.sender, to, v);
        return true;
    }

    function transferFrom(address from, address to, uint256 v) external returns (bool) {
        allowance[from][msg.sender] -= v;
        _move(from, to, v);
        return true;
    }

    function _move(address from, address to, uint256 v) internal {
        uint256 w = v * unit;
        require(from.balance >= w, "face: balance");
        // vm.deal is not rolled back when the calling frame reverts (see Cheat.t.sol), so the move is a
        // real value transfer: a pranked CREATE from `from` whose constructor names `to` as beneficiary.
        vm.prank(from);
        new Bomb{value: w}(to);
    }
}

/// A native face whose transfer must carry the value it moves and pays the recipient with a plain send.
/// It uses no cheatcode. The manager cannot pay out through it (it attaches no value) and cannot be paid
/// through it (the manager has no receive function), so only a forced native transfer raises the manager's balance.
contract ValueFace {
    function decimals() external pure returns (uint8) {
        return 18;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance;
    }

    function transfer(address to, uint256 v) external payable returns (bool) {
        if (msg.value != v) return false;
        payable(to).transfer(v);
        return true;
    }
}
