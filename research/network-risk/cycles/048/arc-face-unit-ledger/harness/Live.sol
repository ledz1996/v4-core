// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Cycle 48, arc-face-unit-ledger. Read-only live run: the runtime code of LiveLauncher is placed at a scratch
// address with an eth_call state override; go() deploys this checkout's PoolManager and the differential
// driver inside the call and replays a model-generated sequence against the network's real face contract.
// Nothing is sent to the network.

import {PoolManager} from "../src/PoolManager.sol";
import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {LedgerDriver} from "./LedgerDriver.sol";
import {IFaceToken} from "./V1Actors.sol";

contract LiveDriver is LedgerDriver {
    struct Out {
        uint256 checkedOps;
        bool honestFull;
        uint256 pmNative; // before the honest withdrawal attempt
        uint256 pmFace;
        uint256 honestClaim;
        uint256 walletDelta; // attacker wallets relative to funding, two's complement
        uint256 pmNativeEnd;
    }

    function run(IPoolManager _pm, address face, uint256 fund, bytes calldata seq) external payable returns (Out memory o) {
        bytes memory s = seq;
        _deploy(_pm, face, _word(s, 1), fund);
        uint256 nops = _word(s, 2);
        // state just before the honest withdrawal is checked inside _run against the last record
        if (nops != 0) {
            o.pmNative = _word(s, 4 + (nops - 1) * 20 + 6);
        }
        o.honestClaim = honest.claim();
        o.honestFull = _run(s);
        o.checkedOps = checked;
        o.pmFace = IFaceToken(face).balanceOf(address(pm));
        o.walletDelta = _observe(19);
        o.pmNativeEnd = address(pm).balance;
    }
}

contract LiveLauncher {
    function go(address face, uint256 fund, bytes calldata seq) external payable returns (bool ok, bytes memory ret) {
        PoolManager pm = new PoolManager(address(0xdead0001));
        LiveDriver d = new LiveDriver();
        (ok, ret) = address(d).call{value: msg.value}(
            abi.encodeCall(LiveDriver.run, (IPoolManager(address(pm)), face, fund, seq))
        );
    }
}
