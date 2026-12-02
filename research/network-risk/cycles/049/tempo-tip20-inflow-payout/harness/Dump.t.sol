// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
import {Test, console} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {Driver, Exec, FaceToken} from "./Driver.sol";

contract Dump is Test {
    address constant PM = 0x00000000000000000000000000000000C0049001;
    function test_dump() public {
        deployCodeTo("PoolManager.sol:PoolManager", abi.encode(address(0xC0049000)), PM);
        console.log("PMCODE");
        console.logBytes(PM.code);
        console.log("DRVCODE");
        console.logBytes(type(Driver).runtimeCode);
        console.log("EXECCODE");
        console.logBytes(type(Exec).runtimeCode);
        console.log("FACECODE");
        console.logBytes(type(FaceToken).runtimeCode);
    }
}
