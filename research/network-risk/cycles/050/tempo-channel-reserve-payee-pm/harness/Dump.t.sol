// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
import {Test, console} from "forge-std/Test.sol";
import {PoolManager} from "../src/PoolManager.sol";
import {Driver, FaceToken, StubReserve} from "./Driver.sol";

contract Dump is Test {
    address constant PM = 0x00000000000000000000000000000000c0050001;
    function test_dump() public {
        deployCodeTo("PoolManager.sol:PoolManager", abi.encode(address(0xC0050000)), PM);
        console.log("PMCODE");
        console.logBytes(PM.code);
        console.log("DRVCODE");
        console.logBytes(type(Driver).runtimeCode);
        console.log("FACECODE");
        console.logBytes(type(FaceToken).runtimeCode);
        console.log("STUBCODE");
        console.logBytes(type(StubReserve).runtimeCode);
    }
}
