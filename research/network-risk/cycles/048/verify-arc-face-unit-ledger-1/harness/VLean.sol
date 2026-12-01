// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Verifier's own lean round, to price the sequence independently (cycle 48, verify-arc-face-unit-ledger-1).
// A round is: take(native, this, 1) -> receive() { sync(face); SELFDESTRUCT(manager) } -> settle().

import {IPM} from "./VActors.sol";

contract SkimLean {
    function run(IPM pm, address face, uint256 n) external returns (uint256 roundsGas) {
        return abi.decode(pm.unlock(abi.encode(face, n)), (uint256));
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        (address face, uint256 n) = abi.decode(data, (address, uint256));
        IPM pm = IPM(msg.sender);
        assembly ("memory-safe") {
            tstore(0, face)
        }
        uint256 g0 = gasleft();
        for (uint256 i = 0; i < n; ++i) {
            pm.take(address(0), address(this), 1);
            pm.settle();
        }
        uint256 g = g0 - gasleft();
        assembly ("memory-safe") {
            tstore(0, 0)
        }
        if (n != 0) {
            pm.take(face, address(this), n);
            pm.settle{value: n}();
        }
        return abi.encode(g);
    }

    receive() external payable {
        address f;
        assembly ("memory-safe") {
            f := tload(0)
        }
        if (f != address(0)) {
            IPM(msg.sender).sync(f);
            selfdestruct(payable(msg.sender));
        }
    }
}

contract OrchLean {
    /// returns pm0, pm1, skim1, roundsGas, runGas
    function go(IPM pm, SkimLean skim, address face, uint256 n) external returns (uint256[5] memory o) {
        o[0] = address(pm).balance;
        uint256 g = gasleft();
        o[3] = skim.run(pm, face, n);
        o[4] = g - gasleft();
        o[1] = address(pm).balance;
        o[2] = address(skim).balance;
    }
}
