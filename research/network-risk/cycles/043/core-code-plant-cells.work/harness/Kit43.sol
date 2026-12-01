// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, unit core-code-plant-cells. Local analysis harness, never deployed to a network.
import {Vm} from "forge-std/Vm.sol";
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
    PAY_TOKEN, // a = token or face, x = amount: token.transfer(manager, x) from this actor, no value attached
    FORCE_NATIVE, // x = amount: a helper contract selfdestructs to the manager
    MODIFY, // data = abi.encode(PoolKey, ModifyLiquidityParams)
    SWAP, // data = abi.encode(PoolKey, SwapParams)
    CLOSE, // a = currency: pay what this actor owes (native with settle{value}, a token with sync, transfer, settle) or take what it is owed
    CLOSE_MINT, // a = currency: mint what is owed as claims, or burn own claims to pay
    CALL_ACTOR, // a = other actor, data = abi.encode(Op[]): the other actor acts inside this unlock
    TRY, // data = abi.encode(Op[]): run in a sub call, swallow a revert, remember the revert data
    TRY_REVERT, // data = abi.encode(Op[]): run in a sub call that always reverts at its end
    NESTED_UNLOCK, // call manager.unlock again from inside the callback
    COLLECT, // a = collector, b = currency, x = amount (0 = all): anyone-may-call collection to the collector's fixed sink
    COLLECT_TO, // a = collector, b = currency, x = amount, data = abi.encode(recipient)
    REBASE, // a = token, x = multiplier in basis points (11000 = plus 10 percent): every balance changes with no transfer
    SYS_CREDIT, // a = token, b = account, x = amount: one balance rises with no transfer
    SYS_DEBIT, // a = token, b = account, x = amount: one balance falls with no transfer
    SETTLE_TAKE, // a = currency: settle() with no value, then take whatever this actor is owed in that currency
    SETTLE_MINT, // a = currency: settle() with no value, then mint whatever this actor is owed in that currency as claims
    TAKE_ALL // a = currency: take what this actor is owed in that currency, nothing if it owes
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

interface ICollector {
    function collect(address currency, uint256 amount) external returns (uint256);
    function collectTo(address recipient, address currency, uint256 amount) external returns (uint256);
}

interface IChanging {
    function rebase(uint256 bps) external;
    function sysCredit(address who, uint256 amount) external;
    function sysDebit(address who, uint256 amount) external;
}

contract Actor is IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    IPoolManager public immutable manager;
    uint256 public lastPaid;
    uint256[] public paidLog;
    bool public lastTryOk;
    bytes public lastTryErr;

    constructor(IPoolManager m) payable {
        manager = m;
    }

    receive() external payable {}

    function paidCount() external view returns (uint256) {
        return paidLog.length;
    }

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

    function approveClaims(address spender, uint256 id, uint256 amount) external {
        manager.approve(spender, id, amount);
    }

    function _exec(Op[] memory ops) internal {
        for (uint256 i = 0; i < ops.length; i++) {
            _one(ops[i]);
        }
    }

    function _settled(uint256 p) internal {
        lastPaid = p;
        paidLog.push(p);
    }

    function _one(Op memory op) internal {
        K k = op.k;
        if (k == K.SYNC) {
            manager.sync(Currency.wrap(op.a));
        } else if (k == K.SETTLE) {
            _settled(manager.settle{value: op.x}());
        } else if (k == K.SETTLE_FOR) {
            _settled(manager.settleFor{value: op.x}(op.a));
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
        } else if (k == K.FORCE_NATIVE) {
            new ForceSend{value: op.x}(payable(address(manager)));
        } else if (k == K.MODIFY) {
            (PoolKey memory key, ModifyLiquidityParams memory p) = abi.decode(op.data, (PoolKey, ModifyLiquidityParams));
            manager.modifyLiquidity(key, p, "");
        } else if (k == K.SWAP) {
            (PoolKey memory key, SwapParams memory p) = abi.decode(op.data, (PoolKey, SwapParams));
            manager.swap(key, p, "");
        } else if (k == K.CLOSE) {
            Currency c = Currency.wrap(op.a);
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) {
                manager.take(c, address(this), uint256(d));
            } else if (d < 0) {
                if (c.isAddressZero()) {
                    _settled(manager.settle{value: uint256(-d)}());
                } else {
                    manager.sync(c);
                    require(IERC20Minimal(op.a).transfer(address(manager), uint256(-d)), "close pay");
                    _settled(manager.settle());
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
            try this.sub(abi.decode(op.data, (Op[])), false) {
                lastTryOk = true;
                lastTryErr = "";
            } catch (bytes memory e) {
                lastTryOk = false;
                lastTryErr = e;
            }
        } else if (k == K.TRY_REVERT) {
            try this.sub(abi.decode(op.data, (Op[])), true) {
                revert("sub did not revert");
            } catch {}
        } else if (k == K.NESTED_UNLOCK) {
            manager.unlock("");
        } else if (k == K.COLLECT) {
            ICollector(op.a).collect(op.b, op.x);
        } else if (k == K.COLLECT_TO) {
            ICollector(op.a).collectTo(abi.decode(op.data, (address)), op.b, op.x);
        } else if (k == K.REBASE) {
            IChanging(op.a).rebase(op.x);
        } else if (k == K.SYS_CREDIT) {
            IChanging(op.a).sysCredit(op.b, op.x);
        } else if (k == K.SYS_DEBIT) {
            IChanging(op.a).sysDebit(op.b, op.x);
        } else if (k == K.SETTLE_TAKE || k == K.SETTLE_MINT) {
            Currency c = Currency.wrap(op.a);
            _settled(manager.settle());
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) {
                if (k == K.SETTLE_TAKE) manager.take(c, address(this), uint256(d));
                else manager.mint(address(this), c.toId(), uint256(d));
            }
        } else if (k == K.TAKE_ALL) {
            Currency c = Currency.wrap(op.a);
            int256 d = manager.currencyDelta(address(this), c);
            if (d > 0) manager.take(c, address(this), uint256(d));
        }
    }
}

/// The protocol fee controller of the local worlds. `collect` may be called by anyone and pays a fixed sink, which is
/// the shape finding F-014 of the review records for Ethereum. `collectTo` lets the caller name the recipient and is
/// open only when the test switches it on; it stands for a choice of the controller, a privileged role.
contract OpenCollector is ICollector {
    IPoolManager public immutable manager;
    address public immutable sink;
    address public immutable admin;
    bool public anyRecipient;

    constructor(IPoolManager m, address _sink) {
        manager = m;
        sink = _sink;
        admin = msg.sender;
    }

    function setAnyRecipient(bool v) external {
        require(msg.sender == admin, "admin");
        anyRecipient = v;
    }

    function setFee(PoolKey memory key, uint24 fee) external {
        require(msg.sender == admin, "admin");
        manager.setProtocolFee(key, fee);
    }

    function collect(address currency, uint256 amount) external returns (uint256) {
        return manager.collectProtocolFees(sink, Currency.wrap(currency), amount);
    }

    function collectTo(address recipient, address currency, uint256 amount) external returns (uint256) {
        require(anyRecipient || msg.sender == admin, "recipient is fixed");
        return manager.collectProtocolFees(recipient, Currency.wrap(currency), amount);
    }
}

contract Bomb {
    constructor(address to) payable {
        selfdestruct(payable(to));
    }
}

/// An ERC-20 face of the native asset whose transfers move value for real, so a reverted frame undoes them.
/// One face unit is `unit` wei. balanceOf rounds down. transfer takes no value and runs no code of the recipient:
/// it stands for a transfer precompile. unit = 1 is the same-unit shape, unit = 1e12 the shape that rounds down to 1e12 wei.
contract RealFace {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    uint256 public immutable unit;

    constructor(uint256 _unit) {
        unit = _unit;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / unit;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        uint256 w = v * unit;
        require(msg.sender.balance >= w, "face: balance");
        if (w == 0) return true;
        vm.prank(msg.sender);
        new Bomb{value: w}(to);
        return true;
    }
}

/// A currency whose balances change with no transfer. Balances are stored directly and transfers are exact.
/// rebase multiplies the balance of every registered holder (a rebase), sysCredit and sysDebit change one balance
/// (a protocol-level mint, a fee refund, a system contract move). None of the three emits Transfer. In the local
/// worlds anyone may call them, so the harness can place the change at every point; on a network the caller is
/// whoever the token or the chain names.
contract ChangingToken is IChanging {
    mapping(address => uint256) public balanceOf;
    address[] public holders;
    mapping(address => bool) public known;

    event Transfer(address indexed from, address indexed to, uint256 amount);

    function _touch(address a) internal {
        if (!known[a]) {
            known[a] = true;
            holders.push(a);
        }
    }

    function mint(address to, uint256 amount) external {
        _touch(to);
        balanceOf[to] += amount;
        emit Transfer(address(0), to, amount);
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        _touch(to);
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        emit Transfer(msg.sender, to, amount);
        return true;
    }

    function rebase(uint256 bps) external {
        for (uint256 i = 0; i < holders.length; i++) {
            address h = holders[i];
            balanceOf[h] = balanceOf[h] * bps / 10000;
        }
    }

    function sysCredit(address who, uint256 amount) external {
        _touch(who);
        balanceOf[who] += amount;
    }

    function sysDebit(address who, uint256 amount) external {
        balanceOf[who] -= amount;
    }
}
