// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Vm} from "forge-std/Vm.sol";

Vm constant VM = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

interface ITokenCallback {
    function onTokenTransfer(address from, address to, uint256 amount) external;
}

/// Plain, well behaved ERC-20 (honest currencies T0/T1). Only the deployer can mint.
contract HToken {
    string public name;
    uint8 public constant decimals = 18;
    uint256 public totalSupply;
    address immutable minter;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(string memory n) {
        name = n;
        minter = msg.sender;
    }

    function mint(address to, uint256 a) external {
        require(msg.sender == minter, "minter");
        balanceOf[to] += a;
        totalSupply += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        if (f != msg.sender) {
            uint256 al = allowance[f][msg.sender];
            if (al != type(uint256).max) allowance[f][msg.sender] = al - a;
        }
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// Attacker-issued token: anyone may mint; optional transfer callback (re-entry from a token callback).
/// mode: 0 normal, 1 returns nothing, 2 returns false and moves nothing, 3 returns 31 bytes
contract AToken {
    uint8 public constant decimals = 18;
    uint256 public totalSupply;
    uint8 public mode;
    address public callback;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(uint8 m) {
        mode = m;
    }

    function setCallback(address c) external {
        callback = c;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        totalSupply += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function _move(address f, address to, uint256 a) internal {
        balanceOf[f] -= a;
        balanceOf[to] += a;
        address cb = callback;
        if (cb != address(0) && cb.code.length > 0) {
            try ITokenCallback(cb).onTokenTransfer(f, to, a) {} catch {}
        }
    }

    function transfer(address to, uint256 a) external returns (bool) {
        uint8 m = mode;
        if (m == 2) return false;
        _move(msg.sender, to, a);
        if (m == 1) {
            assembly {
                return(0, 0)
            }
        }
        if (m == 3) {
            assembly {
                mstore(0, 1)
                return(1, 31)
            }
        }
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        if (f != msg.sender) {
            uint256 al = allowance[f][msg.sender];
            if (al != type(uint256).max) allowance[f][msg.sender] = al - a;
        }
        _move(f, to, a);
        return true;
    }
}

/// ERC-20 face of the native asset.
/// kind 1: Celo-style, same unit: balanceOf(x) = x.balance, transfer moves native.
/// kind 2: Arc-style, 6-decimal face over 18-decimal native: balanceOf rounds down by 1e12, transfer(n) moves n*1e12 wei.
/// kind 3: needs value attached: transfer is payable and requires msg.value == n (value is forwarded).
/// kind 4: inert: reports native balances, moves nothing, returns true.
contract NativeFace {
    uint8 public immutable kind;
    uint256 public immutable scale;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(uint8 k) {
        kind = k;
        scale = k == 2 ? 1e12 : 1;
    }

    function decimals() external view returns (uint8) {
        return kind == 2 ? 6 : 18;
    }

    function balanceOf(address a) external view returns (uint256) {
        return a.balance / scale;
    }

    function totalSupply() external pure returns (uint256) {
        return 1e30;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function _move(address f, address to, uint256 n) internal {
        if (kind == 4) return;
        uint256 wei_ = n * scale;
        require(f.balance >= wei_, "native bal");
        VM.deal(f, f.balance - wei_);
        VM.deal(to, to.balance + wei_);
    }

    function transfer(address to, uint256 n) external payable returns (bool) {
        if (kind == 3) {
            require(msg.value == n, "value");
            (bool ok,) = to.call{value: n}("");
            require(ok, "fwd");
            return true;
        }
        _move(msg.sender, to, n);
        return true;
    }

    function transferFrom(address f, address to, uint256 n) external returns (bool) {
        if (f != msg.sender) {
            uint256 al = allowance[f][msg.sender];
            if (al != type(uint256).max) allowance[f][msg.sender] = al - n;
        }
        require(kind != 3, "value");
        _move(f, to, n);
        return true;
    }
}

/// Native recipients for model f.
contract GasEater {
    receive() external payable {
        while (true) {}
    }
}

contract Reverter {
    receive() external payable {
        revert("no");
    }
}

contract ForceSend {
    constructor(address payable to) payable {
        selfdestruct(to);
    }
}
