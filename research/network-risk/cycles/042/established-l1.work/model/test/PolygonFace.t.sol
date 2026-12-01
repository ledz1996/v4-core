// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;
import {Test, console2} from "forge-std/Test.sol";

interface IFace {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external payable returns (bool);
    function withdraw(uint256) external payable;
    function deposit(address, uint256) external;
    function owner() external view returns (address);
}
contract NoReceive { function ping() external pure returns (uint256) { return 1; } }
contract CheapReceive { receive() external payable {} }
contract RevertReceive { receive() external payable { revert("no"); } }
contract Bomb { constructor(address payable to) payable { selfdestruct(to); } }

/// Runs the bytecode fetched from Polygon address 0x1010 (code hash proven against a header state root) in the forge EVM.
contract PolygonFaceTest is Test {
    IFace constant face = IFace(0x0000000000000000000000000000000000001010);
    address alice = address(0xA11CE);
    address bob = address(0xB0B);

    function setUp() public {
        bytes memory code = vm.parseBytes(string.concat("0x", vm.readFile("../raw/polygon_face_code.hex")));
        assertEq(keccak256(code), 0x82c4ebd167e81e53bef0589ab868a9399ebc29b3d6dcbbe3c4cfe54644bf9d58);
        vm.etch(address(face), code);
        vm.deal(address(face), 1000 ether);
        vm.deal(alice, 10 ether);
    }
    function test_balanceOf_is_native_balance() public {
        assertEq(face.balanceOf(alice), 10 ether);
        assertEq(face.balanceOf(bob), 0);
        vm.deal(bob, 123456789);
        assertEq(face.balanceOf(bob), 123456789);
        assertEq(face.balanceOf(address(face)), 1000 ether);
    }
    function test_transfer_with_equal_value_to_eoa() public {
        vm.prank(alice);
        bool ok = face.transfer{value: 1 ether}(bob, 1 ether);
        assertTrue(ok);
        assertEq(alice.balance, 9 ether); assertEq(bob.balance, 1 ether); assertEq(address(face).balance, 1000 ether);
    }
    function test_transfer_zero_value_nonzero_amount_returns_false() public {
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call(abi.encodeWithSelector(IFace.transfer.selector, bob, 1 ether));
        assertTrue(s); assertEq(r.length, 32); assertEq(abi.decode(r, (uint256)), 0);
        assertEq(alice.balance, 10 ether); assertEq(bob.balance, 0);
    }
    function test_transfer_value_mismatch_returns_false_and_keeps_value_where() public {
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call{value: 2 ether}(abi.encodeWithSelector(IFace.transfer.selector, bob, 1 ether));
        assertTrue(s); assertEq(abi.decode(r, (uint256)), 0);
        console2.log("alice", alice.balance); console2.log("bob", bob.balance); console2.log("face", address(face).balance);
    }
    function test_transfer_zero_zero() public {
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call(abi.encodeWithSelector(IFace.transfer.selector, bob, 0));
        console2.log("zero transfer success", s); console2.logBytes(r);
    }
    function test_transfer_to_contract_without_receive() public {
        NoReceive n = new NoReceive();
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call{value: 1 ether}(abi.encodeWithSelector(IFace.transfer.selector, address(n), 1 ether));
        console2.log("to NoReceive: call success", s); console2.logBytes(r);
        console2.log("NoReceive balance", address(n).balance); console2.log("alice", alice.balance); console2.log("face", address(face).balance);
        assertEq(address(n).balance, 0);
    }
    function test_transfer_to_contract_with_receive() public {
        CheapReceive c = new CheapReceive();
        vm.prank(alice);
        bool ok = face.transfer{value: 1 ether}(address(c), 1 ether);
        assertTrue(ok); assertEq(address(c).balance, 1 ether);
    }
    function test_transfer_to_contract_with_reverting_receive() public {
        RevertReceive c = new RevertReceive();
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call{value: 1 ether}(abi.encodeWithSelector(IFace.transfer.selector, address(c), 1 ether));
        console2.log("to RevertReceive: call success", s); console2.logBytes(r);
        assertEq(address(c).balance, 0);
    }
    function test_transferWithSig_disabled() public {
        vm.prank(alice);
        (bool s, bytes memory r) = address(face).call(abi.encodeWithSignature("transferWithSig(bytes,uint256,bytes32,uint256,address)", hex"", 1 ether, bytes32(0), 0, bob));
        assertFalse(s); console2.logBytes(r);
    }
    function test_deposit_by_ordinary_account_reverts() public {
        NoReceive n = new NoReceive();
        vm.prank(alice);
        (bool s,) = address(face).call(abi.encodeWithSelector(IFace.deposit.selector, address(n), 1 ether));
        assertFalse(s);
    }
    function test_deposit_by_owner_to_contract_without_receive() public {
        // owner slot is unset in this model, so write the owner the way the chain has it: slot 0 holds the owner address in the deployed layout if owner() reads it
        NoReceive n = new NoReceive();
        address o = face.owner();
        console2.log("owner in model", o);
        vm.prank(o);
        (bool s, bytes memory r) = address(face).call(abi.encodeWithSelector(IFace.deposit.selector, address(n), 1 ether));
        console2.log("owner deposit to NoReceive success", s); console2.logBytes(r);
        console2.log("NoReceive balance", address(n).balance);
    }
    function test_deposit_by_owner_to_eoa_succeeds_in_model() public {
        address o = face.owner();
        vm.prank(o);
        (bool s,) = address(face).call(abi.encodeWithSelector(IFace.deposit.selector, bob, 1 ether));
        assertTrue(s); assertEq(bob.balance, 1 ether); assertEq(address(face).balance, 999 ether);
    }
    function test_withdraw_keeps_value_in_face() public {
        vm.prank(alice);
        (bool s,) = address(face).call{value: 1 ether}(abi.encodeWithSelector(IFace.withdraw.selector, 1 ether));
        console2.log("withdraw success", s); console2.log("alice", alice.balance); console2.log("face", address(face).balance);
    }
    function test_selfdestruct_raises_balance_and_face_reading() public {
        NoReceive n = new NoReceive();
        uint256 before = face.balanceOf(address(n));
        new Bomb{value: 1 ether}(payable(address(n)));
        assertEq(address(n).balance, 1 ether);
        assertEq(face.balanceOf(address(n)), before + 1 ether);
    }
}
