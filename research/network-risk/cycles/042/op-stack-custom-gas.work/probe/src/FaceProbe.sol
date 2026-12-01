// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;

interface IFace {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

/// Selfdestructs in its constructor and sends its endowment to the target.
contract Bomb {
    constructor(address payable target) payable {
        selfdestruct(target);
    }
}

/// Read-only probe. It is placed at an address by an eth_call state override and never deployed.
contract FaceProbe {
    struct Out {
        uint256 nativeBefore; // target.balance before anything
        uint256 faceBefore; // face.balanceOf(target) before anything
        bool faceBalanceCallOk;
        bool plainSendOk; // target.call{value: amount}("")
        uint256 nativeAfterPlainSend;
        bool faceTransferOk; // face.transfer(target, amount), msg.value 0
        bytes faceTransferRet;
        uint256 nativeAfterFaceTransfer;
        uint256 faceAfterFaceTransfer;
        uint256 probeNativeAfterFaceTransfer;
        bool faceTransferWithValueOk; // face.transfer{value: 1}(target, amount)
        uint256 nativeAfterSelfdestruct; // after new Bomb{value: amount}(target)
        uint256 faceAfterSelfdestruct;
        uint256 targetCodeSize;
    }

    function run(address face, address payable target, uint256 amount) external returns (Out memory o) {
        o.targetCodeSize = target.code.length;
        o.nativeBefore = target.balance;
        (bool ok, bytes memory ret) = face.staticcall(abi.encodeCall(IFace.balanceOf, (target)));
        o.faceBalanceCallOk = ok && ret.length == 32;
        if (o.faceBalanceCallOk) o.faceBefore = abi.decode(ret, (uint256));

        (o.plainSendOk,) = target.call{value: amount}("");
        o.nativeAfterPlainSend = target.balance;

        (o.faceTransferOk, o.faceTransferRet) = face.call(abi.encodeCall(IFace.transfer, (target, amount)));
        o.nativeAfterFaceTransfer = target.balance;
        (ok, ret) = face.staticcall(abi.encodeCall(IFace.balanceOf, (target)));
        if (ok && ret.length == 32) o.faceAfterFaceTransfer = abi.decode(ret, (uint256));
        o.probeNativeAfterFaceTransfer = address(this).balance;

        (o.faceTransferWithValueOk,) = face.call{value: 1}(abi.encodeCall(IFace.transfer, (target, amount)));

        new Bomb{value: amount}(target);
        o.nativeAfterSelfdestruct = target.balance;
        (ok, ret) = face.staticcall(abi.encodeCall(IFace.balanceOf, (target)));
        if (ok && ret.length == 32) o.faceAfterSelfdestruct = abi.decode(ret, (uint256));
    }
}
