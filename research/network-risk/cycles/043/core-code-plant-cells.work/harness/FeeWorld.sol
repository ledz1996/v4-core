// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell settle-subtraction under A3. Fixture: a PoolManager whose native asset has an ERC-20 face, a protocol
// fee controller that anyone may trigger, protocol fees accrued under id address(0), under the face id and under X,
// an honest user with positions and claims in both ids, an attacker, a second payer and a swapper.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams, SwapParams} from "../../src/types/PoolOperation.sol";
import {TransientStateLibrary} from "../../src/libraries/TransientStateLibrary.sol";
import {NativeERC20} from "../../src/test/NativeERC20.sol";
import {Actor, Op, K, OpenCollector, RealFace} from "./Kit43.sol";

struct FW {
    PoolManager m;
    MockERC20 x;
    address face;
    uint256 unit;
    OpenCollector col;
    address sink;
    Actor honest;
    Actor att;
    Actor payer;
    Actor swapper;
    PoolKey nkey;
    PoolKey fkey;
    int256 liqF;
    uint256 claimF;
    uint256 swapF;
}

struct Bal {
    uint256 natWallet; // wei
    uint256 claim0; // claims under id address(0), wei
    uint256 claimFace; // claims under the face id, face units
    uint256 x; // wallet plus claims
    uint256 natTotal; // natWallet + claim0 + claimFace * unit
}

abstract contract FeeWorldBase is Test {
    using TransientStateLibrary for IPoolManager;

    uint160 constant SQRT_PRICE_1_1 = 79228162514264337593543950336;
    uint160 constant MIN_P = 4295128739 + 1;
    uint160 constant MAX_P = 1461446703485210103287273052203988822378723970342 - 1;
    uint256 constant FUND = 1000 ether;
    int256 constant LIQ = 100 ether;
    uint256 constant CLAIM_NAT = 3 ether;
    bytes4 constant PANIC = 0x4e487b71;

    /// 0 = src/test/NativeERC20.sol unchanged, 1 = RealFace(1), 2 = RealFace(1e12)
    function kind() internal pure virtual returns (uint256);

    function _op(K k, address a, address b, uint256 x) internal pure returns (Op memory) {
        return Op(k, a, b, x, "");
    }

    function _opd(K k, address a, bytes memory data) internal pure returns (Op memory) {
        return Op(k, a, address(0), 0, data);
    }

    function _ops(Op memory a) internal pure returns (Op[] memory o) {
        o = new Op[](1);
        o[0] = a;
    }

    function _try(Op[] memory inner) internal pure returns (Op memory) {
        return Op(K.TRY, address(0), address(0), 0, abi.encode(inner));
    }

    function _call(Actor who, Op[] memory inner) internal pure returns (Op memory) {
        return Op(K.CALL_ACTOR, address(who), address(0), 0, abi.encode(inner));
    }

    function _mk() internal returns (FW memory w) {
        w.m = new PoolManager(address(this));
        w.sink = address(new Sink());
        w.col = new OpenCollector(IPoolManager(address(w.m)), w.sink);
        w.m.setProtocolFeeController(address(w.col));
        w.x = new MockERC20("X", "X", 18);
        if (kind() == 0) {
            w.face = address(new NativeERC20());
            w.unit = 1;
        } else if (kind() == 1) {
            w.face = address(new RealFace(1));
            w.unit = 1;
        } else {
            w.face = address(new RealFace(1e12));
            w.unit = 1e12;
        }
        w.liqF = w.unit == 1 ? LIQ : int256(1e9);
        w.claimF = w.unit == 1 ? 2 ether : 2e6;
        w.swapF = w.unit == 1 ? 0.1 ether : 1e5;
        IPoolManager im = IPoolManager(address(w.m));
        w.honest = new Actor(im);
        w.att = new Actor(im);
        w.payer = new Actor(im);
        w.swapper = new Actor(im);
        address[4] memory who = [address(w.honest), address(w.att), address(w.payer), address(w.swapper)];
        for (uint256 i = 0; i < 4; i++) {
            w.x.mint(who[i], FUND);
            vm.deal(who[i], FUND);
        }
        w.nkey = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(w.x)), 3000, 60, IHooks(address(0)));
        w.fkey = w.face < address(w.x)
            ? PoolKey(Currency.wrap(w.face), Currency.wrap(address(w.x)), 3000, 60, IHooks(address(0)))
            : PoolKey(Currency.wrap(address(w.x)), Currency.wrap(w.face), 3000, 60, IHooks(address(0)));
        w.m.initialize(w.nkey, SQRT_PRICE_1_1);
        w.m.initialize(w.fkey, SQRT_PRICE_1_1);
        w.col.setFee(w.nkey, (uint24(1000) << 12) | 1000);
        w.col.setFee(w.fkey, (uint24(1000) << 12) | 1000);

        Op[] memory ops = new Op[](12);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, LIQ, 0)));
        ops[1] = _op(K.CLOSE, address(0), address(0), 0);
        ops[2] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.fkey, ModifyLiquidityParams(-120, 120, w.liqF, 0)));
        ops[4] = _op(K.CLOSE, w.face, address(0), 0);
        ops[5] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[6] = _op(K.SETTLE, address(0), address(0), CLAIM_NAT);
        ops[7] = _op(K.MINT, address(0), address(w.honest), CLAIM_NAT);
        ops[8] = _op(K.SYNC, w.face, address(0), 0);
        ops[9] = _op(K.PAY_TOKEN, w.face, address(0), w.claimF);
        ops[10] = _op(K.SETTLE, address(0), address(0), 0);
        ops[11] = _op(K.MINT, w.face, address(w.honest), w.claimF);
        w.honest.runStrict(ops);

        // the swapper trades both ways in both pools, so protocol fees accrue under address(0), the face id and X
        bool faceIs0 = Currency.unwrap(w.fkey.currency0) == w.face;
        ops = new Op[](12);
        ops[0] = _opd(K.SWAP, address(0), abi.encode(w.nkey, SwapParams(true, -int256(0.1 ether), MIN_P)));
        ops[1] = _op(K.CLOSE, address(0), address(0), 0);
        ops[2] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[3] = _opd(K.SWAP, address(0), abi.encode(w.nkey, SwapParams(false, -int256(0.1 ether), MAX_P)));
        ops[4] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[5] = _op(K.CLOSE, address(0), address(0), 0);
        ops[6] = _opd(K.SWAP, address(0), abi.encode(w.fkey, SwapParams(faceIs0, -int256(w.swapF), faceIs0 ? MIN_P : MAX_P)));
        ops[7] = _op(K.CLOSE, w.face, address(0), 0);
        ops[8] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[9] = _opd(K.SWAP, address(0), abi.encode(w.fkey, SwapParams(!faceIs0, -int256(w.swapF), !faceIs0 ? MIN_P : MAX_P)));
        ops[10] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[11] = _op(K.CLOSE, w.face, address(0), 0);
        w.swapper.runStrict(ops);
    }

    function _exitOps(FW memory w) internal pure returns (Op[] memory ops) {
        ops = new Op[](10);
        ops[0] = _opd(K.MODIFY, address(0), abi.encode(w.nkey, ModifyLiquidityParams(-120, 120, -LIQ, 0)));
        ops[1] = _op(K.CLOSE, address(0), address(0), 0);
        ops[2] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[3] = _opd(K.MODIFY, address(0), abi.encode(w.fkey, ModifyLiquidityParams(-120, 120, -w.liqF, 0)));
        ops[4] = _op(K.CLOSE, w.face, address(0), 0);
        ops[5] = _op(K.CLOSE, address(w.x), address(0), 0);
        ops[6] = _op(K.BURN, address(0), address(w.honest), CLAIM_NAT);
        ops[7] = _op(K.TAKE, address(0), address(w.honest), CLAIM_NAT);
        ops[8] = _op(K.BURN, w.face, address(w.honest), w.claimF);
        ops[9] = _op(K.TAKE, w.face, address(w.honest), w.claimF);
    }

    function _bal(FW memory w, address who) internal view returns (Bal memory b) {
        b.natWallet = who.balance;
        b.claim0 = w.m.balanceOf(who, 0);
        b.claimFace = w.m.balanceOf(who, uint256(uint160(w.face)));
        b.x = w.x.balanceOf(who) + w.m.balanceOf(who, uint256(uint160(address(w.x))));
        b.natTotal = b.natWallet + b.claim0 + b.claimFace * w.unit;
    }

    function _feeNat(FW memory w) internal view returns (uint256) {
        return w.m.protocolFeesAccrued(Currency.wrap(address(0)));
    }

    function _feeFace(FW memory w) internal view returns (uint256) {
        return w.m.protocolFeesAccrued(Currency.wrap(w.face));
    }

    function _clean(FW memory w) internal view {
        IPoolManager im = IPoolManager(address(w.m));
        assertFalse(im.isUnlocked(), "lock left open");
        assertEq(im.getNonzeroDeltaCount(), 0, "nonzero delta count left");
    }

    /// true when the top-level calls of this test share one transient storage (forge without --isolate)
    function _shared(FW memory w) internal returns (bool s) {
        w.m.sync(Currency.wrap(address(w.x)));
        s = Currency.unwrap(IPoolManager(address(w.m)).getSyncedCurrency()) == address(w.x);
        w.m.sync(Currency.wrap(address(0)));
    }

    /// run an unlock of `who`; when it fails with the repository's own face (vm.deal moves survive a revert in forge
    /// 1.5.1) the state is put back to what it was before the call, which is what a revert does on a chain
    function _run(FW memory w, Actor who, Op[] memory ops) internal returns (bool ok, bytes memory ret) {
        uint256 snap = kind() == 0 ? vm.snapshotState() : 0;
        (ok, ret) = who.run(ops);
        if (!ok && kind() == 0) vm.revertToState(snap);
    }

    function _sel(bytes memory ret) internal pure returns (bytes4 s) {
        if (ret.length >= 4) {
            assembly {
                s := mload(add(ret, 32))
            }
        }
    }

    function _isPanic11(bytes memory e) internal pure returns (bool) {
        if (e.length != 36 || _sel(e) != PANIC) return false;
        uint256 code;
        assembly {
            code := mload(add(e, 36))
        }
        return code == 0x11;
    }

    function _log(string memory tag, FW memory w, address who) internal {
        Bal memory b = _bal(w, who);
        emit log_named_decimal_uint(string.concat(tag, " native wallet"), b.natWallet, 18);
        emit log_named_decimal_uint(string.concat(tag, " claims id 0"), b.claim0, 18);
        emit log_named_uint(string.concat(tag, " claims face id (face units)"), b.claimFace);
        emit log_named_decimal_uint(string.concat(tag, " native total"), b.natTotal, 18);
        emit log_named_decimal_uint(string.concat(tag, " X"), b.x, 18);
    }

    /// honest full withdrawal, then collection of every fee still accrued. Returns whether each step went through.
    function _finish(FW memory w) internal returns (bool exitOk, bool feesOk) {
        (exitOk,) = _run(w, w.honest, _exitOps(w));
        feesOk = true;
        address[3] memory cur = [address(0), w.face, address(w.x)];
        for (uint256 i = 0; i < 3; i++) {
            try w.col.collect(cur[i], 0) {}
            catch {
                feesOk = false;
            }
        }
    }
}

contract Sink {
    receive() external payable {}
}
