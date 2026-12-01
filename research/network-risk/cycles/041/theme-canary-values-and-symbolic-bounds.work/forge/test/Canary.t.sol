// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Route D of cycle 41 unit theme-canary-values-and-symbolic-bounds.
// The repository's own src/ compiled by solc 0.8.26 (via_ir, 44444444 runs, as foundry.toml of the repo) and run in revm.
// Each canary step is its own call to unlock (its own transaction on a real chain); every delta is settled with real
// token transfers, so the minted test token and the native currency take part as they would on chain.
// PLANT=<n> plants one wrong constant in this route for the harness (0 = none).

import {Test, Vm} from "forge-std/Test.sol";
import {PoolManager} from "v4/PoolManager.sol";
import {IPoolManager} from "v4/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "v4/interfaces/callback/IUnlockCallback.sol";
import {IHooks} from "v4/interfaces/IHooks.sol";
import {PoolKey} from "v4/types/PoolKey.sol";
import {PoolId} from "v4/types/PoolId.sol";
import {Currency} from "v4/types/Currency.sol";
import {BalanceDelta} from "v4/types/BalanceDelta.sol";
import {ModifyLiquidityParams, SwapParams} from "v4/types/PoolOperation.sol";
import {StateLibrary} from "v4/libraries/StateLibrary.sol";
import {TransientStateLibrary} from "v4/libraries/TransientStateLibrary.sol";
import {TestERC20} from "v4/test/TestERC20.sol";

contract Runner is IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    IPoolManager immutable pm;
    TestERC20 public token;

    constructor(IPoolManager _pm, TestERC20 _t) payable {
        pm = _pm;
        token = _t;
    }

    receive() external payable {}

    function go(bytes calldata data) external returns (bytes memory) {
        return pm.unlock(data);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm));
        (uint8 op, PoolKey memory key, bytes memory p) = abi.decode(data, (uint8, PoolKey, bytes));
        BalanceDelta d;
        if (op == 2) {
            ModifyLiquidityParams memory mp = abi.decode(p, (ModifyLiquidityParams));
            (d,) = pm.modifyLiquidity(key, mp, "");
        } else if (op == 3) {
            SwapParams memory sp = abi.decode(p, (SwapParams));
            d = pm.swap(key, sp, "");
        } else if (op == 4) {
            (uint256 a0, uint256 a1) = abi.decode(p, (uint256, uint256));
            d = pm.donate(key, a0, a1, "");
        }
        _settle(key.currency0);
        _settle(key.currency1);
        return abi.encode(d);
    }

    function _settle(Currency c) internal {
        int256 delta = pm.currencyDelta(address(this), c);
        if (delta < 0) {
            uint256 owed = uint256(-delta);
            if (Currency.unwrap(c) == address(0)) {
                pm.settle{value: owed}();
            } else {
                // PoolManager.sol:364 casts paid to int128, so pay in parts of at most 2^127 - 1
                while (owed > 0) {
                    uint256 part = owed > type(uint128).max >> 1 ? type(uint128).max >> 1 : owed;
                    pm.sync(c);
                    token.transfer(address(pm), part);
                    pm.settle();
                    owed -= part;
                }
            }
        } else if (delta > 0) {
            pm.take(c, address(this), uint256(delta));
        }
    }
}

contract CanaryTest is Test {
    using StateLibrary for IPoolManager;

    bytes32 constant SWAP_TOPIC = keccak256("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)");
    bytes32 constant INIT_TOPIC = keccak256("Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)");
    uint160 constant MINP = 4295128739;
    uint160 constant MAXP = 1461446703485210103287273052203988822378723970342;

    PoolManager pm;
    Runner r;
    TestERC20 tok;
    string json;
    uint256 nrec;

    function _rec(string memory k, int256 v) internal {
        json = vm.serializeString("o", k, vm.toString(v));
    }

    function _recU(string memory k, uint256 v) internal {
        json = vm.serializeString("o", k, vm.toString(v));
    }

    function _setup() internal {
        pm = new PoolManager(address(0xBEEF));
        tok = new TestERC20(0);
        // the token must sort above the native currency; any address does
        r = new Runner{value: 0}(IPoolManager(address(pm)), tok);
        tok.mint(address(r), 1 << 200);
        vm.deal(address(r), 1e30);
    }

    function _key(uint24 fee) internal view returns (PoolKey memory) {
        return PoolKey(Currency.wrap(address(0)), Currency.wrap(address(tok)), fee, 32767, IHooks(address(0)));
    }

    function _fg(PoolKey memory key, string memory tag) internal {
        (uint256 g0, uint256 g1) = IPoolManager(address(pm)).getFeeGrowthGlobals(key.toId());
        _recU(string.concat(tag, ".feeGrowthGlobal0X128"), g0);
        _recU(string.concat(tag, ".feeGrowthGlobal1X128"), g1);
        _recU(string.concat(tag, ".liquidity"), IPoolManager(address(pm)).getLiquidity(key.toId()));
        (uint160 sp, int24 t,,) = IPoolManager(address(pm)).getSlot0(key.toId());
        _recU(string.concat(tag, ".slot0.sqrtPriceX96"), sp);
        _rec(string.concat(tag, ".slot0.tick"), t);
    }

    function _swapLog(string memory tag) internal {
        Vm.Log[] memory logs = vm.getRecordedLogs();
        uint256 found;
        for (uint256 i; i < logs.length; i++) {
            if (logs[i].emitter == address(pm) && logs[i].topics[0] == SWAP_TOPIC) {
                (int128 a0, int128 a1, uint160 sp, uint128 liq, int24 t, uint24 f) =
                    abi.decode(logs[i].data, (int128, int128, uint160, uint128, int24, uint24));
                _rec(string.concat(tag, ".log.amount0"), a0);
                _rec(string.concat(tag, ".log.amount1"), a1);
                _recU(string.concat(tag, ".log.sqrtPriceX96"), sp);
                _recU(string.concat(tag, ".log.liquidity"), liq);
                _rec(string.concat(tag, ".log.tick"), t);
                _recU(string.concat(tag, ".log.fee"), f);
                json = vm.serializeBytes32("o", string.concat(tag, ".log.data.keccak"), keccak256(logs[i].data));
                found++;
            }
            if (logs[i].emitter == address(pm) && logs[i].topics[0] == INIT_TOPIC) {
                (,,, uint160 sp, int24 t) = abi.decode(logs[i].data, (uint24, int24, address, uint160, int24));
                _rec(string.concat(tag, ".initialize.tick"), t);
                _recU(string.concat(tag, ".initialize.sqrtPriceX96"), sp);
            }
        }
        require(found <= 1);
    }

    function _delta(string memory tag, bytes memory ret) internal {
        BalanceDelta d = abi.decode(ret, (BalanceDelta));
        _rec(string.concat(tag, ".callerDelta.amount0"), d.amount0());
        _rec(string.concat(tag, ".callerDelta.amount1"), d.amount1());
    }

    function _run(string memory name, uint24 fee, int256 amountIn, bool donateBig) internal {
        _setup();
        uint256 plant = vm.envOr("PLANT", uint256(0));
        json = "";
        PoolKey memory key = _key(fee);
        uint160 p0 = 249814948681787730560168832654246943025507189998;
        int256 L = 111784961187105461123044393390;
        if (plant == 1) L += 1; // harness: one wrong constant in this route
        json = vm.serializeBytes32("o", "poolId", PoolId.unwrap(key.toId()));
        json = vm.serializeAddress("o", "currency1", address(tok));
        vm.recordLogs();
        pm.initialize(key, p0);
        _swapLog("s1");
        uint256 nb = address(r).balance;
        uint256 tb = tok.balanceOf(address(r));
        bytes memory ret;
        ret = r.go(abi.encode(uint8(2), key, abi.encode(ModifyLiquidityParams(851942, 884709, L, bytes32(0)))));
        _delta("s2", ret);
        _fg(key, "s2");
        vm.recordLogs();
        ret = r.go(abi.encode(uint8(3), key, abi.encode(SwapParams(false, amountIn, MAXP - 1))));
        _delta("s3", ret);
        _swapLog("s3");
        _fg(key, "s3");
        ret = r.go(abi.encode(uint8(4), key, abi.encode(uint256(1), uint256(1))));
        _delta("s4", ret);
        _fg(key, "s4");
        if (donateBig) {
            ret = r.go(abi.encode(uint8(4), key, abi.encode(uint256(0), uint256(1) << 97)));
            _delta("s4b", ret);
            _fg(key, "s4b");
        }
        vm.recordLogs();
        ret = r.go(abi.encode(uint8(3), key, abi.encode(SwapParams(true, 1000, MINP + 1))));
        _delta("s5", ret);
        _swapLog("s5");
        _fg(key, "s5");
        if (!donateBig) {
            ret = r.go(abi.encode(uint8(4), key, abi.encode(uint256(0), uint256(1) << 97)));
            _delta("s6", ret);
            _fg(key, "s6");
        }
        _recU("native.spentByRunner", nb - address(r).balance);
        _rec("token.netSpentByRunner", int256(tb) - int256(tok.balanceOf(address(r))));
        string memory path = string.concat("./results/", name, plant == 0 ? "" : string.concat("-plant", vm.toString(plant)), ".json");
        vm.writeJson(json, path);
    }

    function test_current() public {
        _run("current", 3000, -2000, false);
    }

    function test_tight() public {
        _run("tight", 0, -int256((uint256(1) << 127) - 1), true);
    }

    function test_tight128() public {
        _run("tight128", 0, -int256(uint256(1) << 127), true);
    }
}
