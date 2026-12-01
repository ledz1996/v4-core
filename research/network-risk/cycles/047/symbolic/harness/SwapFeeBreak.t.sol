// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// COMPILED ProtocolFeeLibrary.calculateSwapFee vs the first-principles spec (p + ceil(l*(1e6-p)/1e6)) at every
// breakpoint of floor(p*l/1e6) (l = ceil(k*1e6/p) - 1, +0, +1 for k = 0..p) plus l = 1e6, for p in
// [SF_PLO, SF_PHI] within [0, 1000]. Between breakpoints both sides are affine in l with slope... the code is
// p + l - const; the full-domain statement rests on swapfee_exhaustive.py (model) + this differential (compiled).
// SF_FAULT=1 checks the planted 8-bit-mask copy instead (negative control).
import {Test} from "forge-std/Test.sol";
import {ProtocolFeeLibrary} from "../src/libraries/ProtocolFeeLibrary.sol";
import {Mut} from "./HalmosSym.t.sol";

contract SwapFeeBreakTest is Test {
    uint256 constant E = 1_000_000;

    function _ok(uint256 p, uint256 l, uint256 c) internal pure returns (bool) {
        uint256 X = p * E + l * (E - p);
        return c * E >= X && (c == 0 || (c - 1) * E < X) && c <= E && c >= p;
    }

    function test_swapfee_breakpoints() public {
        uint256 lo = vm.envOr("SF_PLO", uint256(0));
        uint256 hi = vm.envOr("SF_PHI", uint256(1000));
        bool f = vm.envOr("SF_FAULT", uint256(0)) == 1;
        uint256 n;
        uint256 bad;
        for (uint256 p = lo; p <= hi; p++) {
            uint256 kmax = p == 0 ? 0 : p;
            for (uint256 k; k <= kmax; k++) {
                uint256 b = p == 0 ? 0 : (k * E + p - 1) / p;
                for (uint256 j; j < 3; j++) {
                    if (b + j == 0) continue;
                    uint256 l = b + j - 1;
                    if (l > E) continue;
                    uint256 c = f ? Mut.swapFeeMask(uint16(p), uint24(l)) : ProtocolFeeLibrary.calculateSwapFee(uint16(p), uint24(l));
                    n++;
                    if (!_ok(p, l, c)) bad++;
                }
            }
            uint256 c2 = f ? Mut.swapFeeMask(uint16(p), uint24(E)) : ProtocolFeeLibrary.calculateSwapFee(uint16(p), uint24(E));
            n++;
            if (!_ok(p, E, c2)) bad++;
        }
        emit log_named_uint("cases", n);
        emit log_named_uint("bad", bad);
        assertEq(bad, 0);
    }
}
