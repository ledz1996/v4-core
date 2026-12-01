// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
// Probe driver. Its runtime code is placed (eth_call state override) at a network's PoolManager address,
// so msg.sender of every probe is the PoolManager. No immutables, no storage.
import {IHooks} from "../src/interfaces/IHooks.sol";
import {PoolKey} from "../src/types/PoolKey.sol";
import {Currency} from "../src/types/Currency.sol";
import {ModifyLiquidityParams, SwapParams} from "../src/types/PoolOperation.sol";
import {BalanceDelta} from "../src/types/BalanceDelta.sol";
import {Hooks} from "../src/libraries/Hooks.sol";


contract Driver {
    uint256 constant FIXED = 115; // 8 head + 48 transfers + 8 native calls + 42 hooks + 3 unlock + 6 sync-to-settle

    function layoutSize(uint256 nMisc) external pure returns (uint256) { return FIXED + nMisc * 4; }

    // PoolManager's exact Currency.transfer call shape; returns (ok, rds, firstword)
    function _xfer(address cur, address to, uint256 amount, uint256 g) internal returns (uint256 ok, uint256 rds, uint256 w) {
        assembly ("memory-safe") {
            let fmp := mload(0x40)
            mstore(fmp, 0xa9059cbb00000000000000000000000000000000000000000000000000000000)
            mstore(add(fmp, 4), and(to, 0xffffffffffffffffffffffffffffffffffffffff))
            mstore(add(fmp, 36), amount)
            mstore(0, 0)
            ok := call(g, cur, 0, fmp, 68, 0, 32)
            rds := returndatasize()
            w := mload(0)
            mstore(fmp, 0) mstore(add(fmp, 0x20), 0) mstore(add(fmp, 0x40), 0)
        }
    }
    // IERC20Minimal.balanceOf(address(this)) by STATICCALL; returns (ok, rds, firstword)
    function _bal(address cur, uint256 g) internal view returns (uint256 ok, uint256 rds, uint256 w) {
        assembly ("memory-safe") {
            let fmp := mload(0x40)
            mstore(fmp, 0x70a0823100000000000000000000000000000000000000000000000000000000)
            mstore(add(fmp, 4), address())
            mstore(0, 0)
            ok := staticcall(g, cur, fmp, 36, 0, 32)
            rds := returndatasize()
            w := mload(0)
            mstore(fmp, 0) mstore(add(fmp, 0x20), 0)
        }
    }
    function _raw(address t, uint256 val, bytes memory data, uint256 g) internal returns (uint256 ok, uint256 rds, uint256 w) {
        assembly ("memory-safe") {
            mstore(0, 0)
            ok := call(g, t, val, add(data, 32), mload(data), 0, 32)
            rds := returndatasize()
            w := mload(0)
        }
    }
    function _hash(address t) internal view returns (uint256 h) { assembly { h := extcodehash(t) } }
    function _size(address t) internal view returns (uint256 s) { assembly { s := extcodesize(t) } }


    function _hooks(uint256[] memory r, uint256 i, address t, uint256 g) internal returns (uint256) {
        IHooks h = IHooks(t);
        uint256 flags = uint256(uint160(t)) & Hooks.ALL_HOOK_MASK;
        bool valid = Hooks.isValidHookAddress(h, 3000);
        i = _put(r, i, flags);
        i = _put(r, i, valid ? 1 : 0);
        PoolKey memory key = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(0x1111)), 3000, 60, h);
        ModifyLiquidityParams memory add = ModifyLiquidityParams(-60, 60, 1e18, bytes32(0));
        ModifyLiquidityParams memory rem = ModifyLiquidityParams(-60, 60, -1e18, bytes32(0));
        SwapParams memory sp = SwapParams(true, -1e18, 4295128740);
        bytes[10] memory cd;
        cd[0] = abi.encodeCall(IHooks.beforeInitialize, (address(this), key, uint160(1 << 96)));
        cd[1] = abi.encodeCall(IHooks.afterInitialize, (address(this), key, uint160(1 << 96), int24(0)));
        cd[2] = abi.encodeCall(IHooks.beforeAddLiquidity, (address(this), key, add, ""));
        cd[3] = abi.encodeCall(IHooks.afterAddLiquidity, (address(this), key, add, BalanceDelta.wrap(0), BalanceDelta.wrap(0), ""));
        cd[4] = abi.encodeCall(IHooks.beforeRemoveLiquidity, (address(this), key, rem, ""));
        cd[5] = abi.encodeCall(IHooks.afterRemoveLiquidity, (address(this), key, rem, BalanceDelta.wrap(0), BalanceDelta.wrap(0), ""));
        cd[6] = abi.encodeCall(IHooks.beforeSwap, (address(this), key, sp, ""));
        cd[7] = abi.encodeCall(IHooks.afterSwap, (address(this), key, sp, BalanceDelta.wrap(0), ""));
        cd[8] = abi.encodeCall(IHooks.beforeDonate, (address(this), key, 1, 1, ""));
        cd[9] = abi.encodeCall(IHooks.afterDonate, (address(this), key, 1, 1, ""));
        // flag bit for each callback: 13,12,11,10,9,8,7,6,5,4
        for (uint256 c = 0; c < 10; c++) {
            bool on = valid && (flags & (1 << (13 - c))) != 0;
            if (on) {
                (uint256 ok, uint256 rds, uint256 w) = _raw(t, 0, cd[c], g);
                i = _put(r, i, 1); i = _put(r, i, ok); i = _put(r, i, rds); i = _put(r, i, w);
            } else {
                i = _put(r, i, 0); i = _put(r, i, 0); i = _put(r, i, 0); i = _put(r, i, 0);
            }
        }
        return i;
    }

    function _put(uint256[] memory r, uint256 i, uint256 v) private pure returns (uint256) { r[i] = v; return i + 1; }

    function run(address[] calldata targets, address recipient, bytes[] calldata misc, uint256 g)
        external payable returns (uint256[][] memory res)
    {
        res = new uint256[][](targets.length);
        // bit 200 of g is an alternative feed switch for networks whose RPC refuses eth_call with value (Tempo)
        bool feed = msg.value > 0 || (g >> 200) != 0;
        g = g & ((uint256(1) << 200) - 1);
        for (uint256 k = 0; k < targets.length; k++) {
            // feed > 0 selects the force-feed leg: funder k (state-override code CALLER SELFDESTRUCT) is used for target k
            res[k] = _one(targets[k], recipient, misc, g, feed ? 0xf00d0001 + k : 0);
        }
    }

    function _one(address t, address R, bytes[] calldata misc, uint256 g, uint256 fed) internal returns (uint256[] memory r) {
        r = new uint256[](FIXED + misc.length * 4);
        uint256 i;
        i = _put(r, i, uint256(uint160(t)));
        i = _put(r, i, _size(t));
        i = _put(r, i, _hash(t));
        { (uint256 a, uint256 b, uint256 c) = _bal(t, g); i = _put(r, i, a); i = _put(r, i, b); i = _put(r, i, c); }
        i = _put(r, i, address(this).balance);
        i = _put(r, i, R.balance);
        // transfers: to R then to PM itself; amounts 0, 1, max
        uint256[3] memory amts = [uint256(0), 1, type(uint256).max];
        for (uint256 d = 0; d < 2; d++) {
            address to = d == 0 ? R : address(this);
            for (uint256 j = 0; j < 3; j++) {
                (uint256 ok, uint256 rds, uint256 w) = _xfer(t, to, amts[j], g);
                (uint256 bok, uint256 brds, uint256 bw) = _bal(t, g);
                i = _put(r, i, ok); i = _put(r, i, rds); i = _put(r, i, w);
                i = _put(r, i, bok); i = _put(r, i, brds); i = _put(r, i, bw);
                i = _put(r, i, address(this).balance); i = _put(r, i, R.balance);
            }
        }
        // 6*8 above covers 2*3*8 = 48 ; (FIXED counts 6*8) ok
        // empty-calldata native CALL value 0 and 1
        for (uint256 v = 0; v < 2; v++) {
            (uint256 ok, uint256 rds,) = _raw(t, v, "", g);
            i = _put(r, i, ok); i = _put(r, i, rds); i = _put(r, i, address(this).balance); i = _put(r, i, t.balance);
        }
        i = _hooks(r, i, t, g);
        // unlockCallback(bytes)
        {
            (uint256 ok, uint256 rds, uint256 w) = _raw(t, 0, abi.encodeWithSignature("unlockCallback(bytes)", hex"deadbeef"), g);
            i = _put(r, i, ok); i = _put(r, i, rds); i = _put(r, i, w);
        }
        // step 3: sync-to-settle. balanceOf series
        {
            (uint256 b0ok,, uint256 b0) = _bal(t, g);
            i = _put(r, i, b0ok); i = _put(r, i, b0);
            uint256 bF = b0;
            uint256 n0 = address(this).balance;
            uint256 feedAddr = fed;
            if (fed > 0) {
                // FUNDER (state-override code `CALLER SELFDESTRUCT`, balance override) pushes its balance to us
                // with SELFDESTRUCT: native value arrives with no call value and no code run here.
                (bool fok,) = payable(address(uint160(fed))).call("");
                fok;
                (, , bF) = _bal(t, g);
            }
            fed = feedAddr > 0 ? address(this).balance - n0 : 0;
            i = _put(r, i, bF);
            _xfer(t, R, 0, g);
            (, , uint256 bT) = _bal(t, g);
            i = _put(r, i, bT);
            i = _put(r, i, address(this).balance);
            i = _put(r, i, fed);
        }
        // misc public functions: calldata supplied; value is encoded in first 32 bytes? no: pairs (value-flag in odd entries)
        for (uint256 m = 0; m < misc.length; m++) {
            (, , uint256 bb) = _bal(t, g);
            uint256 val = 0;
            bytes memory dat = misc[m];
            // convention: if misc[m] starts with 0xff,0xff,0xff,0xff the call carries value 1 and the first 4 bytes are stripped
            if (dat.length >= 4 && dat[0] == 0xff && dat[1] == 0xff && dat[2] == 0xff && dat[3] == 0xff) {
                val = 1;
                bytes memory d2 = new bytes(dat.length - 4);
                for (uint256 q = 0; q < d2.length; q++) d2[q] = dat[q + 4];
                dat = d2;
            }
            (uint256 ok, uint256 rds,) = _raw(t, val, dat, g);
            (, , uint256 ba) = _bal(t, g);
            i = _put(r, i, ok); i = _put(r, i, rds); i = _put(r, i, bb); i = _put(r, i, ba);
        }
    }
}

// Light scan used for enumeration: warmth of the account (gas of EXTCODESIZE before anything touches it:
// ~100 = warm = precompile or tx-level warm set, ~2600 = cold), code size, hash, and a STATICCALL with empty input.
contract Scanner {
    function scan(address[] calldata targets, uint256 g) external view returns (uint256[][] memory res) {
        res = new uint256[][](targets.length);
        for (uint256 k = 0; k < targets.length; k++) {
            address t = targets[k];
            uint256 sz; uint256 h; uint256 ok; uint256 rds; uint256 used; uint256 wg;
            assembly {
                let g0 := gas()
                sz := extcodesize(t)
                wg := sub(g0, gas())
                h := extcodehash(t)
                g0 := gas()
                ok := staticcall(g, t, 0, 0, 0, 0)
                used := sub(g0, gas())
                rds := returndatasize()
            }
            res[k] = new uint256[](7);
            res[k][0] = uint256(uint160(t)); res[k][1] = sz; res[k][2] = h; res[k][3] = ok; res[k][4] = rds; res[k][5] = used; res[k][6] = wg;
        }
    }
}
