// SPDX-License-Identifier: UNLICENSED
// eth_call-only fixture: unlocks the PoolManager, calls donate, reads the two fee growth words, and
// reverts with them so nothing settles. Placed by state override; never deployed.
pragma solidity 0.8.26;
interface IPM { function unlock(bytes calldata) external returns (bytes memory); function extsload(bytes32) external view returns (bytes32); }
contract Probe {
    address constant PM = 0x188d586Ddcf52439676Ca21A244753fA19F9Ea8e;
    function run(bytes calldata donateCall, bytes32 s1, bytes32 s2) external { IPM(PM).unlock(abi.encode(donateCall, s1, s2)); }
    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        (bytes memory d, bytes32 s1, bytes32 s2) = abi.decode(data, (bytes, bytes32, bytes32));
        (bool ok, bytes memory r) = PM.call(d);
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        bytes memory out = abi.encode(uint256(0xD0), abi.decode(r, (bytes32)), IPM(PM).extsload(s1), IPM(PM).extsload(s2));
        assembly { revert(add(out, 32), mload(out)) }
    }
}
