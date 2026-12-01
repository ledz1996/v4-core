// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test} from "forge-std/Test.sol";
import {H} from "./H.sol";

/// Generic vector runner. Inputs: md/in/<NAME>.<k>.bin, rows of IN_WORDS abi words.
/// For each row calls H.<SIG>(row) and writes [status word][first OUT_WORDS*32 bytes of returndata/revertdata].
contract Run is Test {
    H h;

    function setUp() public {
        h = new H();
    }

    function test_run() public {
        string memory name = vm.envOr("MD_NAME", string(""));
        if (bytes(name).length == 0) return;
        uint256 chunks = vm.envUint("MD_CHUNKS");
        bytes4 sel = bytes4(keccak256(bytes(vm.envString("MD_SIG"))));
        uint256 inW = vm.envUint("MD_IN");
        uint256 outW = vm.envUint("MD_OUT");
        uint256 base;
        assembly ("memory-safe") { base := mload(0x40) }
        for (uint256 k = 0; k < chunks; k++) {
            string memory ks = vm.toString(k);
            bytes memory inp = vm.readFileBinary(string.concat("md/in/", name, ".", ks, ".bin"));
            bytes memory out = _chunk(inp, sel, inW, outW);
            vm.writeFileBinary(string.concat("md/out/", name, ".", ks, ".bin"), out);
            assembly ("memory-safe") { mstore(0x40, base) }
        }
    }

    function _chunk(bytes memory inp, bytes4 sel, uint256 inW, uint256 outW) internal returns (bytes memory out) {
            address target = address(h);
            uint256 n = inp.length / (32 * inW);
            uint256 rowOut = 32 * (outW + 1);
            out = new bytes(n * rowOut);
            assembly ("memory-safe") {
                let scratch := mload(0x40)
                mstore(0x40, add(scratch, add(4, mul(32, inW))))
                for { let i := 0 } lt(i, n) { i := add(i, 1) } {
                    mstore(scratch, sel)
                    let src := add(add(inp, 32), mul(i, mul(32, inW)))
                    for { let j := 0 } lt(j, inW) { j := add(j, 1) } {
                        mstore(add(add(scratch, 4), mul(j, 32)), mload(add(src, mul(j, 32))))
                    }
                    let ok := call(gas(), target, 0, scratch, add(4, mul(32, inW)), 0, 0)
                    let dst := add(add(out, 32), mul(i, rowOut))
                    mstore(dst, iszero(ok))
                    let rds := returndatasize()
                    let lim := mul(32, outW)
                    if gt(rds, lim) { rds := lim }
                    for { let j := 0 } lt(j, outW) { j := add(j, 1) } { mstore(add(add(dst, 32), mul(j, 32)), 0) }
                    returndatacopy(add(dst, 32), 0, rds)
                }
            }
    }

    /// Exhaustive TickMath dump: for t in [MIN_TICK, MAX_TICK] word = price<<96 | tickAt(price)<<24 | tickAt(price-1)
    function test_tickBulk() public {
        if (!vm.envOr("MD_TICKBULK", false)) return;
        uint256 base;
        assembly ("memory-safe") { base := mload(0x40) }
        int256 t = -887272;
        uint256 k = 0;
        while (t <= 887272) {
            uint256 n = 65536;
            if (t + int256(n) > 887273) n = uint256(887273 - t);
            bytes memory out = h.tm_bulk(int24(t), n);
            vm.writeFileBinary(string.concat("md/out/tickbulk.", vm.toString(k), ".bin"), out);
            assembly ("memory-safe") { mstore(0x40, base) }
            t += int256(n);
            k++;
        }
    }
}
