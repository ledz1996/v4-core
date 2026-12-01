// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";

contract TStore {
    function put(uint256 v) external {
        assembly {
            tstore(1, v)
        }
    }

    function get() external view returns (uint256 v) {
        assembly {
            v := tload(1)
        }
    }
}

contract ProbeHandler {
    TStore public t;
    uint256 public calls;
    uint256 public seenNonzeroAtStart;

    constructor(TStore _t) {
        t = _t;
    }

    function poke(uint256 v) external {
        if (t.get() != 0) seenNonzeroAtStart++;
        t.put(v | 1);
        calls++;
    }
}

/// Does transient storage written in one invariant handler call survive into the next call?
contract ProbeTransientTest is Test {
    ProbeHandler h;

    function setUp() public {
        h = new ProbeHandler(new TStore());
        targetContract(address(h));
    }

    function invariant_probe() public view {
        // fails (reporting persistence) once a call has observed a value written by an earlier call
        require(h.seenNonzeroAtStart() == 0, "TRANSIENT PERSISTS ACROSS HANDLER CALLS");
    }
}
