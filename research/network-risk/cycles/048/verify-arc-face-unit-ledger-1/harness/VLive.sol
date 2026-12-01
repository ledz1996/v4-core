// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Verifier orchestrator for one read-only eth_call (cycle 48, verify-arc-face-unit-ledger-1).
// Every contract is placed by state override; nothing is deployed and nothing is sent.

import {IPM, Saver, Skim} from "./VActors.sol";

interface IFaceView {
    function balanceOf(address a) external view returns (uint256);
}

contract Orch {
    bytes32 constant LOCK_SLOT = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant NZD_SLOT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant CUR_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;

    struct In {
        address pm;
        address saver;
        address skim;
        address relay;
        address face;
        uint256 mode;
        uint256 n;
        uint256 firstTake;
        uint256 firstPush;
        uint256 take;
        uint256 push;
        uint256 deposit;
        uint256 float;
    }

    /// Returns 26 words, see v_live.py for the names.
    function go(In calldata a) external returns (uint256[] memory o) {
        o = new uint256[](26);
        IPM pm = IPM(a.pm);
        Saver saver = Saver(payable(a.saver));
        Skim skim = Skim(payable(a.skim));
        saver.deposit{value: a.deposit}(pm);
        if (a.float != 0) {
            (bool f,) = a.skim.call{value: a.float}("");
            require(f, "float");
        }
        Skim.Plan memory p;
        p.face = a.face;
        p.mode = uint8(a.mode);
        p.relay = a.relay;
        p.takeWei = new uint256[](a.n);
        p.pushWei = new uint256[](a.n);
        for (uint256 i = 0; i < a.n; i++) {
            p.takeWei[i] = i == 0 ? a.firstTake : a.take;
            p.pushWei[i] = i == 0 ? a.firstPush : a.push;
        }
        o[0] = a.pm.balance;
        o[1] = a.skim.balance;
        o[2] = pm.balanceOf(a.saver, 0);
        o[3] = IFaceView(a.face).balanceOf(a.pm);
        uint256 g = gasleft();
        try skim.run(pm, p) {
            o[4] = 1;
        } catch {}
        o[5] = g - gasleft();
        o[6] = a.pm.balance;
        o[7] = a.skim.balance;
        o[8] = pm.balanceOf(a.saver, 0);
        o[9] = IFaceView(a.face).balanceOf(a.pm);
        if (o[4] == 1) {
            uint256[] memory c = skim.creditedAll();
            o[10] = c.length;
            uint256 mn = type(uint256).max;
            for (uint256 i = 0; i < c.length; i++) {
                o[11] += c[i];
                if (c[i] < mn) mn = c[i];
                if (c[i] > o[13]) o[13] = c[i];
            }
            o[12] = c.length == 0 ? 0 : mn;
            o[14] = skim.roundsGas();
            o[15] = skim.settleGas();
            o[16] = skim.plainPushOk();
        }
        o[17] = uint256(pm.exttload(LOCK_SLOT));
        o[18] = uint256(pm.exttload(NZD_SLOT));
        o[19] = uint256(pm.exttload(CUR_SLOT));
        // the honest holder now tries to leave
        try saver.withdraw(pm, o[8]) {
            o[20] = 1;
        } catch {}
        if (o[20] == 0) {
            uint256 rest = a.pm.balance < o[8] ? a.pm.balance : o[8];
            try saver.withdraw(pm, rest) {
                o[21] = 1;
            } catch {}
            try saver.withdraw(pm, 1) {
                o[22] = 1;
            } catch {}
        }
        o[23] = a.pm.balance;
        o[24] = pm.balanceOf(a.saver, 0);
        o[25] = a.saver.balance;
    }

    receive() external payable {}
}
