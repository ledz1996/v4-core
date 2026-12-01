// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;
// Read-only probe. It is placed with a state override in eth_call and never deployed.
contract Bomb { constructor(address payable t) payable { selfdestruct(t); } }
contract Probe {
    function bal(address face, address a) internal view returns (uint256 r) {
        (bool ok, bytes memory d) = face.staticcall(abi.encodeWithSelector(0x70a08231, a));
        r = ok && d.length >= 32 ? abi.decode(d, (uint256)) : type(uint256).max;
    }
    // face transfer from this probe to target, optional value attached to the face call
    function viaFace(address face, address target, uint256 amt, uint256 val) external payable
        returns (uint256 n0, uint256 f0, bool ok, bytes memory ret, uint256 n1, uint256 f1, uint256 me0, uint256 me1) {
        n0 = target.balance; f0 = bal(face, target); me0 = address(this).balance;
        (ok, ret) = face.call{value: val}(abi.encodeWithSelector(0xa9059cbb, target, amt));
        n1 = target.balance; f1 = bal(face, target); me1 = address(this).balance;
    }
    function plain(address target, uint256 val) external payable returns (uint256 n0, bool ok, bytes memory ret, uint256 n1) {
        n0 = target.balance; (ok, ret) = target.call{value: val}(""); n1 = target.balance;
    }
    function boom(address face, address payable target, uint256 val) external payable returns (uint256 n0, uint256 f0, uint256 n1, uint256 f1) {
        n0 = target.balance; f0 = bal(face, target);
        new Bomb{value: val}(target);
        n1 = target.balance; f1 = bal(face, target);
    }
    receive() external payable {}
}
