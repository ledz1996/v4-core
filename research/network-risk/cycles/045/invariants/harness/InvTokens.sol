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

interface IFacePayer {
    function facePay(uint256 weiAmount) external;
}

/// ERC-20 face of the native asset.
/// kind 1: Celo-style, same unit: balanceOf(x) = x.balance, transfer moves native.
/// kind 2: Arc-style, 6-decimal face over 18-decimal native: balanceOf rounds down by 1e12, transfer(n) moves n*1e12 wei.
/// kind 3: needs value attached: transfer is payable and requires msg.value == n (the attached value is what moves).
/// kind 4: inert: reports native balances, moves nothing, returns true.
///
/// Journal safety: forge's vm.deal is not undone when the calling frame reverts, so every native move is
/// done with real CALLs (journaled) except the leg into or out of the PoolManager, which has no payable
/// fallback. That leg is a vm.deal between the PoolManager and this contract's own reserve, so the two
/// non-journaled writes always cancel; repair() (called by the harness after every top-level action)
/// restores the reserve to RESERVE and moves the difference back to the PoolManager, which exactly undoes
/// the PoolManager-side leg of any move whose frame later reverted.
contract NativeFace {
    uint8 public immutable kind;
    uint256 public immutable scale;
    address public immutable pm;
    uint256 public constant RESERVE = 1e30;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(uint8 k, address _pm) {
        kind = k;
        scale = k == 2 ? 1e12 : 1;
        pm = _pm;
    }

    receive() external payable {}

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

    function repair() external {
        uint256 b = address(this).balance;
        if (b > RESERVE) {
            uint256 d = b - RESERVE;
            VM.deal(address(this), RESERVE);
            VM.deal(pm, pm.balance + d);
        } else if (b < RESERVE) {
            uint256 d = RESERVE - b;
            VM.deal(address(this), RESERVE);
            VM.deal(pm, pm.balance - d);
        }
    }

    function _move(address f, address to, uint256 w, bool prepaid) internal {
        // 1. collect w from f into this contract
        if (!prepaid) {
            if (f == pm) {
                require(pm.balance >= w, "native bal");
                VM.deal(pm, pm.balance - w);
                VM.deal(address(this), address(this).balance + w);
            } else {
                require(f.balance >= w, "native bal");
                uint256 b0 = address(this).balance;
                IFacePayer(f).facePay(w); // f sends w with a real call (contracts in this harness implement it)
                require(address(this).balance == b0 + w, "facePay");
            }
        }
        // 2. deliver w to `to`
        if (to == pm) {
            VM.deal(address(this), address(this).balance - w);
            VM.deal(pm, pm.balance + w);
        } else {
            (bool ok,) = to.call{value: w}("");
            require(ok, "deliver");
        }
    }

    function transfer(address to, uint256 n) external payable returns (bool) {
        if (kind == 4) return true;
        if (kind == 3) {
            require(msg.value == n, "value");
            _move(msg.sender, to, n, true);
            return true;
        }
        _move(msg.sender, to, n * scale, false);
        return true;
    }

    function transferFrom(address f, address to, uint256 n) external returns (bool) {
        if (f != msg.sender) {
            uint256 al = allowance[f][msg.sender];
            if (al != type(uint256).max) allowance[f][msg.sender] = al - n;
        }
        if (kind == 4) return true;
        require(kind != 3, "value");
        _move(f, to, n * scale, false);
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
