// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, unit core-code-plant-cells. Local analysis harness, never deployed to a network.
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../../src/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams, SwapParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {IERC20Minimal} from "../../src/interfaces/external/IERC20Minimal.sol";

enum K {
    SYNC, // a = currency
    SETTLE, // x = msg.value
    SETTLE_FOR, // a = recipient, x = msg.value
    TAKE, // a = currency, b = to, x = amount
    MINT, // a = currency, b = to, x = amount
    BURN, // a = currency, b = from, x = amount
    CLEAR, // a = currency, x = amount
    PAY_TOKEN, // a = token, x = amount: token.transfer(manager, x) from this actor
    PAY_FACE_VALUE, // a = face, x = amount: face.transfer{value: x}(manager, x)
    FORCE_NATIVE, // x = amount: a helper contract selfdestructs to the manager
    MODIFY, // data = abi.encode(PoolKey, ModifyLiquidityParams)
    SWAP, // data = abi.encode(PoolKey, SwapParams)
    CLOSE, // a = currency: pay what this actor owes, or take what it is owed. Native is paid with settle{value} and no sync, as test/utils/CurrencySettler.sol does
    CLOSE_SYNC0, // same, but calls sync(address(0)) before a native settle, as the comment at PoolManager.sol:348 advises
    CLOSE_MINT, // a = currency: mint what is owed as claims, or burn own claims to pay
    CALL_ACTOR, // a = other actor, data = abi.encode(Op[]): the other actor acts inside this unlock
    TRY, // data = abi.encode(Op[]): run in a sub call, swallow a revert
    TRY_REVERT, // data = abi.encode(Op[]): run in a sub call that always reverts at its end
    NESTED_UNLOCK, // call manager.unlock again from inside the callback, must revert
    SETTLE_ALL_CREDIT // a = currency: call settle() with no value and take whatever was credited to this actor
}

struct Op {
    K k;
    address a;
    address b;
    uint256 x;
    bytes data;
}

contract ForceSend {
    constructor(address payable to) payable {
        selfdestruct(to);
    }
}

contract Actor is IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    IPoolManager public immutable manager;
    uint256 public lastPaid;

    constructor(IPoolManager m) payable {
        manager = m;
    }

    receive() external payable {}

    /// unlock and run. Reverts bubble up.
    function runStrict(Op[] memory ops) external payable {
        manager.unlock(abi.encode(ops));
    }

    /// unlock and run. A revert is caught and returned, so the caller can read balances after a failed attempt.
    function run(Op[] memory ops) external payable returns (bool ok, bytes memory ret) {
        try manager.unlock(abi.encode(ops)) returns (bytes memory r) {
            return (true, r);
        } catch (bytes memory e) {
            return (false, e);
        }
    }

    /// run without unlocking the manager first
    function direct(Op[] memory ops) external payable returns (bool ok, bytes memory ret) {
        try this.sub(ops, false) {
            return (true, "");
        } catch (bytes memory e) {
            return (false, e);
        }
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(manager), "only manager");
        Op[] memory ops = abi.decode(data, (Op[]));
        _exec(ops);
        return "";
    }

    function sub(Op[] memory ops, bool revertAfter) external {
        require(msg.sender == address(this), "only self");
        _exec(ops);
        if (revertAfter) revert("sub reverts on purpose");
    }

    /// another actor calls this while it holds the unlock
    function act(Op[] memory ops) external {
        _exec(ops);
    }

    function approveToken(address token, address spender, uint256 amount) external {
        (bool s,) = token.call(abi.encodeWithSignature("approve(address,uint256)", spender, amount));
        require(s);
    }

    function approveClaims(address spender, uint256 id, uint256 amount) external {
        manager.approve(spender, id, amount);
    }

    function _exec(Op[] memory ops) internal {
        for (uint256 i = 0; i < ops.length; i++) {
            _one(ops[i]);
        }
    }

    function _one(Op memory op) internal {
        K k = op.k;
        if (k == K.SYNC) {
            manager.sync(Currency.wrap(op.a));
        } else if (k == K.SETTLE) {
            lastPaid = manager.settle{value: op.x}();
        } else if (k == K.SETTLE_FOR) {
            lastPaid = manager.settleFor{value: op.x}(op.a);
        } else if (k == K.TAKE) {
            manager.take(Currency.wrap(op.a), op.b, op.x);
        } else if (k == K.MINT) {
            manager.mint(op.b, uint256(uint160(op.a)), op.x);
        } else if (k == K.BURN) {
            manager.burn(op.b, uint256(uint160(op.a)), op.x);
        } else if (k == K.CLEAR) {
            manager.clear(Currency.wrap(op.a), op.x);
        } else if (k == K.PAY_TOKEN) {
            require(IERC20Minimal(op.a).transfer(address(manager), op.x), "pay token");
        } else if (k == K.PAY_FACE_VALUE) {
            (bool s, bytes memory r) =
                op.a.call{value: op.x}(abi.encodeWithSignature("transfer(address,uint256)", address(manager), op.x));
            require(s && (r.length == 0 || abi.decode(r, (bool))), "pay face with value");
        } else if (k == K.FORCE_NATIVE) {
            new ForceSend{value: op.x}(payable(address(manager)));
        } else if (k == K.MODIFY) {
            (PoolKey memory key, ModifyLiquidityParams memory p) = abi.decode(op.data, (PoolKey, ModifyLiquidityParams));
            manager.modifyLiquidity(key, p, "");
        } else if (k == K.SWAP) {
            (PoolKey memory key, SwapParams memory p) = abi.decode(op.data, (PoolKey, SwapParams));
            manager.swap(key, p, "");
        } else if (k == K.CLOSE || k == K.CLOSE_SYNC0) {
            Currency c = Currency.wrap(op.a);
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) {
                manager.take(c, address(this), uint256(d));
            } else if (d < 0) {
                if (c.isAddressZero()) {
                    if (k == K.CLOSE_SYNC0) manager.sync(c);
                    manager.settle{value: uint256(-d)}();
                } else {
                    manager.sync(c);
                    require(IERC20Minimal(op.a).transfer(address(manager), uint256(-d)), "close pay");
                    manager.settle();
                }
            }
        } else if (k == K.CLOSE_MINT) {
            Currency c = Currency.wrap(op.a);
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) manager.mint(address(this), c.toId(), uint256(d));
            else if (d < 0) manager.burn(address(this), c.toId(), uint256(-d));
        } else if (k == K.CALL_ACTOR) {
            Actor(payable(op.a)).act(abi.decode(op.data, (Op[])));
        } else if (k == K.TRY) {
            try this.sub(abi.decode(op.data, (Op[])), false) {} catch {}
        } else if (k == K.TRY_REVERT) {
            try this.sub(abi.decode(op.data, (Op[])), true) {
                revert("sub did not revert");
            } catch {}
        } else if (k == K.NESTED_UNLOCK) {
            manager.unlock("");
        } else if (k == K.SETTLE_ALL_CREDIT) {
            Currency c = Currency.wrap(op.a);
            lastPaid = manager.settle();
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) manager.take(c, address(this), uint256(d));
        }
    }
}
