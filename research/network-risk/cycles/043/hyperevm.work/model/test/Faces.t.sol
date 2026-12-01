// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

import "forge-std/Test.sol";

/// Runs the code deployed at the three HyperEVM system addresses (fetched with eth_getCode at
/// block 52723712) in a local EVM and records what balanceOf and transfer do when the caller
/// stands at the PoolManager address.
contract FacesTest is Test {
    address constant PM = 0x12D4Fd9C5DeDd00ab8a0bCe2CF0167bbf94b6B1F;
    address constant HYPE_SYS = 0x2222222222222222222222222222222222222222;
    address constant CORE_WRITER = 0x3333333333333333333333333333333333333333;
    address constant WHYPE = 0x5555555555555555555555555555555555555555;
    address constant OTHER = address(0xC0FFEE);

    function _etch(address a) internal {
        string memory h = vm.readFile(string.concat("./codes/", vm.toString(a), ".hex"));
        vm.etch(a, vm.parseBytes(vm.trim(h)));
    }

    function setUp() public {
        _etch(HYPE_SYS);
        _etch(CORE_WRITER);
        _etch(WHYPE);
        vm.deal(PM, 9 ether);
        vm.deal(HYPE_SYS, 1000 ether);
    }

    function _balanceOf(address x, address who) internal view returns (bool ok, bytes memory ret) {
        (ok, ret) = x.staticcall(abi.encodeWithSelector(0x70a08231, who));
    }

    function _log(string memory tag, address x) internal {
        (bool ok, bytes memory ret) = _balanceOf(x, PM);
        emit log_named_string("case", tag);
        emit log_named_uint("  native balance of PM", PM.balance);
        emit log_named_string("  balanceOf(PM) ok", ok ? "true" : "false");
        emit log_named_bytes("  balanceOf(PM) returndata", ret);
    }

    function test_hypeSystemAddress() public {
        _log("0x2222 before", HYPE_SYS);
        (bool ok,) = _balanceOfOk(HYPE_SYS);
        assertFalse(ok, "balanceOf on 0x2222 must revert");
        // transfer selector with no value, from the PoolManager
        uint256 pmBefore = PM.balance;
        uint256 otherBefore = OTHER.balance;
        vm.prank(PM);
        (bool tok, bytes memory tret) = HYPE_SYS.call(abi.encodeWithSelector(0xa9059cbb, OTHER, 1 ether));
        assertFalse(tok, "transfer on 0x2222 must revert");
        assertEq(tret.length, 0);
        assertEq(PM.balance, pmBefore);
        assertEq(OTHER.balance, otherBefore);
        // value with empty calldata: a plain value transfer, PM falls, 0x2222 rises
        uint256 sysBefore = HYPE_SYS.balance;
        vm.recordLogs();
        vm.prank(PM);
        (bool vok,) = HYPE_SYS.call{value: 1 ether}("");
        assertTrue(vok);
        Vm.Log[] memory logs = vm.getRecordedLogs();
        assertEq(logs.length, 1);
        assertEq(logs[0].topics[0], keccak256("Received(address,uint256)"));
        assertEq(logs[0].topics[1], bytes32(uint256(uint160(PM))));
        assertEq(abi.decode(logs[0].data, (uint256)), 1 ether);
        assertEq(PM.balance, pmBefore - 1 ether);
        assertEq(HYPE_SYS.balance, sysBefore + 1 ether);
        // value with calldata reverts
        vm.prank(PM);
        (bool vok2,) = HYPE_SYS.call{value: 1 ether}(hex"00");
        assertFalse(vok2);
        // zero value, empty calldata: succeeds, moves nothing
        vm.prank(PM);
        (bool vok3,) = HYPE_SYS.call("");
        assertTrue(vok3);
        assertEq(PM.balance, pmBefore - 1 ether);
    }

    function _balanceOfOk(address x) internal view returns (bool, bytes memory) {
        return _balanceOf(x, PM);
    }

    function test_coreWriter() public {
        _log("0x3333", CORE_WRITER);
        (bool ok,) = _balanceOf(CORE_WRITER, PM);
        assertFalse(ok, "balanceOf on 0x3333 must revert");
        uint256 pmBefore = PM.balance;
        vm.prank(PM);
        (bool tok,) = CORE_WRITER.call(abi.encodeWithSelector(0xa9059cbb, OTHER, 1 ether));
        assertFalse(tok);
        vm.prank(PM);
        (bool vok,) = CORE_WRITER.call{value: 1}("");
        assertFalse(vok, "0x3333 takes no value");
        // sendRawAction with value reverts (non payable)
        vm.prank(PM);
        (bool sok,) = CORE_WRITER.call{value: 1}(abi.encodeWithSelector(0x17938e13, hex"01"));
        assertFalse(sok);
        assertEq(PM.balance, pmBefore);
    }

    function test_whypeIsItsOwnLedger() public {
        _log("0x5555, PM native 9 ether, no deposit", WHYPE);
        (bool ok, bytes memory ret) = _balanceOf(WHYPE, PM);
        assertTrue(ok);
        assertEq(abi.decode(ret, (uint256)), 0, "balanceOf does not read native balance");
        // native balance changes, ledger does not
        vm.deal(PM, 500 ether);
        (, ret) = _balanceOf(WHYPE, PM);
        assertEq(abi.decode(ret, (uint256)), 0);
        _log("0x5555, PM native 500 ether, no deposit", WHYPE);
        // transfer with nothing on the ledger: reverts, native untouched
        vm.prank(PM);
        (bool tok,) = WHYPE.call(abi.encodeWithSelector(0xa9059cbb, OTHER, 1 ether));
        assertFalse(tok, "transfer without ledger balance must revert");
        assertEq(PM.balance, 500 ether);
        // deposit needs msg.value; ledger rises, native falls by the same amount
        vm.prank(PM);
        (bool dok,) = WHYPE.call{value: 2 ether}(abi.encodeWithSelector(0xd0e30db0));
        assertTrue(dok);
        (, ret) = _balanceOf(WHYPE, PM);
        assertEq(abi.decode(ret, (uint256)), 2 ether);
        assertEq(PM.balance, 498 ether);
        // ledger transfer moves no native balance of either party
        uint256 whypeNative = WHYPE.balance;
        vm.prank(PM);
        (tok,) = WHYPE.call(abi.encodeWithSelector(0xa9059cbb, OTHER, 1 ether));
        assertTrue(tok);
        assertEq(PM.balance, 498 ether);
        assertEq(OTHER.balance, 0);
        assertEq(WHYPE.balance, whypeNative);
        (, ret) = _balanceOf(WHYPE, PM);
        assertEq(abi.decode(ret, (uint256)), 1 ether);
        // native balance of PM falls: ledger still 1 ether
        vm.deal(PM, 0);
        (, ret) = _balanceOf(WHYPE, PM);
        assertEq(abi.decode(ret, (uint256)), 1 ether);
        _log("0x5555, PM native 0, ledger 1 ether", WHYPE);
        // withdraw by OTHER sends native to OTHER only
        vm.prank(OTHER);
        (bool wok,) = WHYPE.call(abi.encodeWithSelector(0x2e1a7d4d, 1 ether));
        assertTrue(wok);
        assertEq(OTHER.balance, 1 ether);
        assertEq(PM.balance, 0);
    }
}
