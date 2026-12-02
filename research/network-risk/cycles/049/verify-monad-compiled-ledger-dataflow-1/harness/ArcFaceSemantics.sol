// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

interface IFaceT {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

contract PushOne {
    constructor(address to) payable {
        selfdestruct(payable(to));
    }
}

/// Code at helper A (pre-existing contract, overridden balance 1 wei): SELFDESTRUCT to `to`.
contract HelperA {
    function go(address to) external {
        selfdestruct(payable(to));
    }
}

/// Code at helper B (overridden balance 1 wei): creates PushOne{value:1} in this tx.
contract HelperB {
    function go(address to) external {
        new PushOne{value: 1}(to);
    }
}

/// Placed by state override at a scratch address with native balance 5e12 - 1 wei
/// (stand-in for a PoolManager one wei below a face unit boundary).
contract ArcFaceSemantics {
    function run(address a, address b) external returns (uint256[9] memory o) {
        IFaceT f = IFaceT(0x3600000000000000000000000000000000000000);
        address sink = address(0x00000000000000000000000000000000000DEaD1);
        uint256 s0 = sink.balance;
        o[0] = address(this).balance;
        o[1] = f.balanceOf(address(this));
        HelperA(a).go(address(this));
        o[2] = address(this).balance;
        o[3] = f.balanceOf(address(this));
        HelperB(b).go(address(this));
        o[4] = address(this).balance;
        o[5] = f.balanceOf(address(this));
        f.transfer(sink, 1);
        o[6] = sink.balance - s0;
        o[7] = address(this).balance;
        o[8] = f.balanceOf(address(this));
    }
}
