// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

import {Test, Vm} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../src/interfaces/callback/IUnlockCallback.sol";
import {IHooks} from "../src/interfaces/IHooks.sol";
import {Currency, CurrencyLibrary} from "../src/types/Currency.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {PoolId} from "../src/types/PoolId.sol";
import {BalanceDelta} from "../src/types/BalanceDelta.sol";
import {SwapParams, ModifyLiquidityParams} from "../src/types/PoolOperation.sol";
import {StateLibrary} from "../src/libraries/StateLibrary.sol";
import {TransientStateLibrary} from "../src/libraries/TransientStateLibrary.sol";
import {CurrencyReserves} from "../src/libraries/CurrencyReserves.sol";
import {NonzeroDeltaCount} from "../src/libraries/NonzeroDeltaCount.sol";
import {Lock} from "../src/libraries/Lock.sol";
import {Position} from "../src/libraries/Position.sol";
import {TickMath} from "../src/libraries/TickMath.sol";

contract Router is IUnlockCallback {
    using TransientStateLibrary for IPoolManager;

    IPoolManager immutable pm;
    PoolKey key;
    // observations taken inside the callback
    int256 public obsDelta0;
    int256 public obsDelta1;
    uint256 public obsCount;
    bool public obsUnlocked;
    address public obsSynced;
    uint256 public obsReserves;
    int256 public rawDelta0;

    constructor(IPoolManager _pm) {
        pm = _pm;
    }

    function setKey(PoolKey memory k) external {
        key = k;
    }

    function run(bytes memory data) external returns (bytes memory) {
        return pm.unlock(data);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        (uint8 kind, int256 a, int24 tl, int24 tu, bytes32 salt) = abi.decode(data, (uint8, int256, int24, int24, bytes32));
        BalanceDelta d;
        if (kind == 0) {
            (d,) = pm.modifyLiquidity(key, ModifyLiquidityParams(tl, tu, a, salt), "");
        } else {
            d = pm.swap(key, SwapParams(kind == 1, a, kind == 1 ? TickMath.MIN_SQRT_PRICE + 1 : TickMath.MAX_SQRT_PRICE - 1), "");
        }
        // observe transient state through the library and directly
        obsDelta0 = pm.currencyDelta(address(this), key.currency0);
        obsDelta1 = pm.currencyDelta(address(this), key.currency1);
        obsCount = pm.getNonzeroDeltaCount();
        obsUnlocked = pm.isUnlocked();
        rawDelta0 = int256(uint256(pm.exttload(keccak256(abi.encode(address(this), key.currency0)))));
        require(obsDelta0 == d.amount0() && obsDelta1 == d.amount1(), "delta mismatch");
        _settleAll(key.currency0, obsDelta0);
        _settleAll(key.currency1, obsDelta1);
        return "";
    }

    function _settleAll(Currency c, int256 delta) internal {
        if (delta < 0) {
            pm.sync(c);
            obsSynced = Currency.unwrap(pm.getSyncedCurrency());
            obsReserves = pm.getSyncedReserves();
            require(obsSynced == Currency.unwrap(c), "sync currency");
            require(obsReserves == c.balanceOf(address(pm)), "sync reserves");
            MockERC20(Currency.unwrap(c)).transfer(address(pm), uint256(-delta));
            pm.settle();
            require(Currency.unwrap(pm.getSyncedCurrency()) == address(0), "reset");
        } else if (delta > 0) {
            pm.take(c, address(this), uint256(delta));
        }
    }
}

contract StateSpec is Test {
    using StateLibrary for IPoolManager;

    PoolManager pm;
    Router r;
    PoolKey key;
    PoolId id;

    function setUp() public {
        pm = new PoolManager(address(this));
        r = new Router(IPoolManager(address(pm)));
        MockERC20 a = new MockERC20("A", "A", 18);
        MockERC20 b = new MockERC20("B", "B", 18);
        if (address(a) > address(b)) (a, b) = (b, a);
        a.mint(address(r), 1e30);
        b.mint(address(r), 1e30);
        key = PoolKey(Currency.wrap(address(a)), Currency.wrap(address(b)), 3000, 60, IHooks(address(0)));
        id = key.toId();
        r.setKey(key);
        pm.initialize(key, TickMath.getSqrtPriceAtTick(0));
        pm.setProtocolFeeController(address(this));
        pm.setProtocolFee(key, (300 << 12) | 200);
    }

    function test_constants_match_layout() public view {
        assertEq(StateLibrary.POOLS_SLOT, bytes32(uint256(6)));
        assertEq(CurrencyReserves.RESERVES_OF_SLOT, bytes32(uint256(keccak256("ReservesOf")) - 1));
        assertEq(CurrencyReserves.CURRENCY_SLOT, bytes32(uint256(keccak256("Currency")) - 1));
        assertEq(Lock.IS_UNLOCKED_SLOT, bytes32(uint256(keccak256("Unlocked")) - 1));
        assertEq(NonzeroDeltaCount.NONZERO_DELTA_COUNT_SLOT, bytes32(uint256(keccak256("NonzeroDeltaCount")) - 1));
    }

    function _slotState() internal view returns (bytes32) {
        return keccak256(abi.encode(PoolId.unwrap(id), uint256(6)));
    }

    function testFuzz_state_roundtrip(int24 tl, int24 tu, uint128 liq, bytes32 salt, int128 swapAmt, bool z) public {
        tl = int24(bound(tl, -887220 / 60, -1)) * 60;
        tu = int24(bound(tu, 1, 887220 / 60)) * 60;
        liq = uint128(bound(liq, 1e6, 1e24));
        vm.record();
        r.run(abi.encode(uint8(0), int256(uint256(liq)), tl, tu, salt));
        (, bytes32[] memory writes) = vm.accesses(address(pm));
        bytes32 st = _slotState();
        bytes32 posKey = keccak256(abi.encodePacked(address(r), tl, tu, salt));
        bytes32 posSlot = keccak256(abi.encode(posKey, uint256(st) + 6));
        bytes32 tickLSlot = keccak256(abi.encode(tl, uint256(st) + 4));
        bytes32 tickUSlot = keccak256(abi.encode(tu, uint256(st) + 4));
        _assertWritten(writes, posSlot);
        _assertWritten(writes, tickLSlot);
        _assertWritten(writes, tickUSlot);
        (uint128 pl,,) = IPoolManager(address(pm)).getPositionInfo(id, address(r), tl, tu, salt);
        assertEq(pl, liq);
        assertEq(uint256(vm.load(address(pm), posSlot)), liq);
        (uint128 g, int128 n) = IPoolManager(address(pm)).getTickLiquidity(id, tl);
        assertEq(g, liq);
        assertEq(n, int128(liq));
        (g, n) = IPoolManager(address(pm)).getTickLiquidity(id, tu);
        assertEq(g, liq);
        assertEq(n, -int128(liq));
        bytes32 w = vm.load(address(pm), tickUSlot);
        assertEq(uint256(w) & type(uint128).max, liq);
        assertEq(int256(uint256(w)) >> 128, -int256(uint256(liq)));
        // bitmap bits
        _bitmapBit(tl);
        _bitmapBit(tu);
        // swap
        swapAmt = int128(bound(swapAmt, -1e18, -1e6));
        r.run(abi.encode(z ? uint8(1) : uint8(2), int256(swapAmt), int24(0), int24(0), bytes32(0)));
        (uint160 sp, int24 t, uint24 pf, uint24 lf) = IPoolManager(address(pm)).getSlot0(id);
        bytes32 s0 = vm.load(address(pm), st);
        assertEq(uint256(sp), uint256(s0) & ((1 << 160) - 1));
        assertEq(int256(t), int256(int24(uint24(uint256(s0) >> 160))));
        assertEq(pf, (300 << 12) | 200);
        assertEq(lf, 3000);
        assertEq(uint256(s0) >> 232, 0, "empty top bits");
        assertEq(t, TickMath.getTickAtSqrtPrice(sp) - ((TickMath.getSqrtPriceAtTick(t + 1) == sp) ? int24(1) : int24(0)));
        (uint256 f0, uint256 f1) = IPoolManager(address(pm)).getFeeGrowthGlobals(id);
        assertEq(f0, uint256(vm.load(address(pm), bytes32(uint256(st) + 1))));
        assertEq(f1, uint256(vm.load(address(pm), bytes32(uint256(st) + 2))));
        assertTrue(z ? f0 > 0 : f1 > 0);
        assertEq(IPoolManager(address(pm)).getLiquidity(id), uint256(vm.load(address(pm), bytes32(uint256(st) + 3))));
        // protocol fees accrued mapping is at slot 1 of the layout
        uint256 pfa = pm.protocolFeesAccrued(z ? key.currency0 : key.currency1);
        assertEq(pfa, uint256(vm.load(address(pm), keccak256(abi.encode(z ? key.currency0 : key.currency1, uint256(1))))));
        // transient state is clean after unlock returns
        assertEq(uint256(pm.exttload(NonzeroDeltaCount.NONZERO_DELTA_COUNT_SLOT)), 0);
        assertEq(uint256(pm.exttload(Lock.IS_UNLOCKED_SLOT)), 0);
        assertEq(uint256(pm.exttload(CurrencyReserves.CURRENCY_SLOT)), 0);
        assertEq(r.obsCount(), 2);
        assertTrue(r.obsUnlocked());
        assertEq(r.rawDelta0(), r.obsDelta0());
    }

    function _bitmapBit(int24 tick) internal view {
        int24 c = tick / 60;
        int16 wp = int16(c >> 8);
        uint8 bp = uint8(uint24(c) & 0xff);
        uint256 word = IPoolManager(address(pm)).getTickBitmap(id, wp);
        assertTrue(word & (1 << bp) != 0);
        bytes32 slot = keccak256(abi.encode(wp, uint256(_slotState()) + 5));
        assertEq(uint256(vm.load(address(pm), slot)), word);
    }

    function _assertWritten(bytes32[] memory writes, bytes32 s) internal pure {
        for (uint256 i; i < writes.length; i++) if (writes[i] == s) return;
        revert("slot not written");
    }

    // ERC6909 balance mapping at slot 4, operator at 3, allowance at 5 (from forge inspect)
    function test_erc6909_layout() public {
        address o = address(0xAA);
        vm.prank(o);
        pm.setOperator(address(0xBB), true);
        vm.prank(o);
        pm.approve(address(0xBB), 7, 99);
        assertEq(uint256(vm.load(address(pm), keccak256(abi.encode(address(0xBB), keccak256(abi.encode(o, uint256(3))))))), 1);
        assertEq(
            uint256(vm.load(address(pm), keccak256(abi.encode(uint256(7), keccak256(abi.encode(address(0xBB), keccak256(abi.encode(o, uint256(5))))))))),
            99
        );
    }
}
