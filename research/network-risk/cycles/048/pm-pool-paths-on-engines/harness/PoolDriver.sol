// SPDX-License-Identifier: UNLICENSED
// cycle 048 / pm-pool-paths-on-engines. Extends the cycle-047 lifecycle driver idea (script in calldata, digest in
// memory, returned) to the pool-state paths: initialize, setProtocolFee, modifyLiquidity (two owners, salts),
// swap, donate, ERC-6909 mint/burn, collectProtocolFees, settlement. Runs inside ONE eth_call with a state override.
//
// program bytes (big-endian):
//   01 p:1 sqrtP:20                       INIT    pm.initialize(key p, sqrtP)                -> ok, tick
//   02 p:1 fee:3                          PFEE    pm.setProtocolFee(key p, fee)              -> ok
//   03 who:1 p:1 tl:3 tu:3 dL:16 salt:32  ML      modifyLiquidity by driver (0) or helper (1) -> ok, callerDelta, feesAccrued
//   04 p:1 zfo:1 amt:16 limit:20          SWAP    pm.swap                                    -> ok, delta
//   05 p:1 a0:16 a1:16                    DONATE  pm.donate                                  -> ok, delta
//   06 cur:1 amt:16                       MINT    pm.mint(driver, id(cur), amt)              -> ok
//   07 cur:1 amt:16                       BURN    pm.burn(driver, id(cur), amt)              -> ok
//   08 tag:2                              SNAP    extsload(all slots), exttload(all tslots), balances
//   09                                    SETTLE  driver squares its deltas in the 3 currencies -> 3 words (delta before)
//   0a cur:1                              COLLECT pm.collectProtocolFees(driver, cur, 0)     -> ok, amount
// currency index: 0 native, 1 tA, 2 tB. Pools: 0 (native,tA,3000,1), 1 (tA,tB,500,60), 2 (tA,tB,10000,32767).
// Every op pushes 0xC0DE0000+opcode first. A failing PoolManager call pushes ok=0 and its selector; the script goes on.
pragma solidity 0.8.26;

struct PoolKey {
    address currency0;
    address currency1;
    uint24 fee;
    int24 tickSpacing;
    address hooks;
}

struct MLP {
    int24 tickLower;
    int24 tickUpper;
    int256 liquidityDelta;
    bytes32 salt;
}

struct SP {
    bool zeroForOne;
    int256 amountSpecified;
    uint160 sqrtPriceLimitX96;
}

interface IPM {
    function unlock(bytes calldata) external returns (bytes memory);
    function initialize(PoolKey memory, uint160) external returns (int24);
    function modifyLiquidity(PoolKey memory, MLP memory, bytes calldata) external returns (int256, int256);
    function swap(PoolKey memory, SP memory, bytes calldata) external returns (int256);
    function donate(PoolKey memory, uint256, uint256, bytes calldata) external returns (int256);
    function setProtocolFee(PoolKey memory, uint24) external;
    function collectProtocolFees(address, address, uint256) external returns (uint256);
    function sync(address) external;
    function settle() external payable returns (uint256);
    function take(address, address, uint256) external;
    function mint(address, uint256, uint256) external;
    function burn(address, uint256, uint256) external;
    function extsload(bytes32[] calldata) external view returns (bytes32[] memory);
    function exttload(bytes32[] calldata) external view returns (bytes32[] memory);
    function balanceOf(address, uint256) external view returns (uint256);
}

contract MiniToken {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

library Settle {
    function delta(IPM pm, address who, address cur) internal view returns (int256) {
        bytes32[] memory q = new bytes32[](1);
        q[0] = keccak256(abi.encode(who, cur));
        return int256(uint256(pm.exttload(q)[0]));
    }

    function square(IPM pm, address cur) internal returns (int256 d) {
        d = delta(pm, address(this), cur);
        if (d < 0) {
            pm.sync(cur);
            if (cur == address(0)) {
                pm.settle{value: uint256(-d)}();
            } else {
                MiniToken(cur).transfer(address(pm), uint256(-d));
                pm.settle();
            }
        } else if (d > 0) {
            pm.take(cur, address(this), uint256(d));
        }
    }
}

/// second position owner: modifies liquidity as itself and settles its own deltas at once
contract Helper {
    function ml(IPM pm, PoolKey memory key, MLP memory p) external returns (int256 cd, int256 fa) {
        (cd, fa) = pm.modifyLiquidity(key, p, "");
        Settle.square(pm, key.currency0);
        Settle.square(pm, key.currency1);
    }

    receive() external payable {}
}

contract PoolDriver {
    uint256 constant OPMARK = 0xC0DE0000;
    uint256 constant MAGIC = 0x504f4f4c; // "POOL"

    struct Ctx {
        IPM pm;
        address tA;
        address tB;
        address helper;
        bytes32[] slots;
        bytes32[] tslots;
    }

    receive() external payable {}

    /// no storage of its own: everything travels in calldata and memory (storage writes are priced very
    /// differently on some networks, and the digest must not depend on them)
    function runAll(
        address _pm,
        address _tA,
        address _tB,
        address _helper,
        bytes32[] calldata _slots,
        bytes32[] calldata _tslots,
        bytes calldata prog
    ) external returns (uint256[] memory) {
        MiniToken(_tA).mint(address(this), 1 << 126);
        MiniToken(_tB).mint(address(this), 1 << 126);
        MiniToken(_tA).mint(_helper, 1 << 126);
        MiniToken(_tB).mint(_helper, 1 << 126);
        MiniToken(_tA).mint(_pm, 1e21);
        MiniToken(_tB).mint(_pm, 1e21);
        (bool ok, bytes memory r) =
            _pm.call(abi.encodeCall(IPM.unlock, (abi.encode(_pm, _tA, _tB, _helper, _slots, _tslots, prog))));
        if (ok) return abi.decode(abi.decode(r, (bytes)), (uint256[]));
        // the callback ends with an open delta (only in a broken local copy): its digest comes back as revert data
        uint256 mg;
        if (r.length >= 64) {
            assembly ("memory-safe") {
                mg := mload(add(r, 32))
            }
        }
        if (mg == MAGIC) {
            (, uint256[] memory w) = abi.decode(r, (uint256, uint256[]));
            return w;
        }
        assembly ("memory-safe") {
            revert(add(r, 32), mload(r))
        }
    }

    /// SETTLE step in its own frame so that a failing payment is recorded instead of ending the script
    function sq(IPM pm, address cur) external returns (int256) {
        require(msg.sender == address(this), "self");
        return Settle.square(pm, cur);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        Ctx memory c;
        bytes memory prog;
        address p_;
        (p_, c.tA, c.tB, c.helper, c.slots, c.tslots, prog) =
            abi.decode(data, (address, address, address, address, bytes32[], bytes32[], bytes));
        c.pm = IPM(p_);
        require(msg.sender == p_, "pm");
        uint256[] memory b = new uint256[](12000);
        uint256 n = _run(c, b, 0, prog);
        bytes32[] memory q = new bytes32[](1);
        q[0] = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b; // NonzeroDeltaCount slot
        uint256 open = uint256(c.pm.exttload(q)[0]);
        b[n++] = 0xE0D00000 + open; // end marker with the number of open deltas
        assembly ("memory-safe") {
            mstore(b, n)
        }
        if (open != 0) {
            bytes memory rv = abi.encode(MAGIC, b);
            assembly ("memory-safe") {
                revert(add(rv, 32), mload(rv))
            }
        }
        return abi.encode(b);
    }

    function _cur(Ctx memory c, uint256 i) internal pure returns (address) {
        return i == 0 ? address(0) : (i == 1 ? c.tA : c.tB);
    }

    function _key(Ctx memory c, uint256 p) internal pure returns (PoolKey memory k) {
        if (p == 0) k = PoolKey(address(0), c.tA, 3000, 1, address(0));
        else if (p == 1) k = PoolKey(c.tA, c.tB, 500, 60, address(0));
        else k = PoolKey(c.tA, c.tB, 10000, 32767, address(0));
    }

    function _u(bytes memory p, uint256 at, uint256 n) internal pure returns (uint256 v) {
        for (uint256 i; i < n; i++) v = (v << 8) | uint8(p[at + i]);
    }

    function _s(uint256 v, uint256 bytes_) internal pure returns (int256) {
        uint256 bits = bytes_ * 8;
        if (v >> (bits - 1) == 1) return int256(v) - int256(1 << bits);
        return int256(v);
    }

    function _call(Ctx memory c, uint256[] memory b, uint256 n, bytes memory cd, uint256 nret) internal returns (uint256) {
        (bool ok, bytes memory r) = address(c.pm).call(cd);
        b[n++] = ok ? 1 : 0;
        if (ok) {
            for (uint256 i; i < nret; i++) {
                uint256 w;
                assembly ("memory-safe") {
                    w := mload(add(r, mul(add(i, 1), 32)))
                }
                b[n++] = w;
            }
        } else {
            uint256 w;
            if (r.length >= 4) {
                assembly ("memory-safe") {
                    w := shr(224, mload(add(r, 32)))
                }
            }
            b[n++] = w;
            for (uint256 i = 1; i < nret; i++) b[n++] = 0;
        }
        return n;
    }

    function _snap(Ctx memory c, uint256[] memory b, uint256 n, uint256 tag) internal view returns (uint256) {
        b[n++] = 0x5A5A0000 + tag;
        bytes32[] memory v = c.pm.extsload(c.slots);
        for (uint256 i; i < v.length; i++) b[n++] = uint256(v[i]);
        v = c.pm.exttload(c.tslots);
        for (uint256 i; i < v.length; i++) b[n++] = uint256(v[i]);
        address[3] memory who = [address(c.pm), address(this), c.helper];
        for (uint256 i; i < 3; i++) {
            b[n++] = who[i].balance;
            b[n++] = MiniToken(c.tA).balanceOf(who[i]);
            b[n++] = MiniToken(c.tB).balanceOf(who[i]);
        }
        for (uint256 j; j < 3; j++) b[n++] = c.pm.balanceOf(address(this), uint256(uint160(_cur(c, j))));
        return n;
    }

    function _run(Ctx memory c, uint256[] memory b, uint256 n, bytes memory p) internal returns (uint256) {
        uint256 i;
        while (i < p.length) {
            uint256 op = uint8(p[i]);
            b[n++] = OPMARK + op;
            if (op == 1) {
                n = _call(c, b, n, abi.encodeCall(IPM.initialize, (_key(c, _u(p, i + 1, 1)), uint160(_u(p, i + 2, 20)))), 1);
                i += 22;
            } else if (op == 2) {
                n = _call(c, b, n, abi.encodeCall(IPM.setProtocolFee, (_key(c, _u(p, i + 1, 1)), uint24(_u(p, i + 2, 3)))), 0);
                i += 5;
            } else if (op == 3) {
                PoolKey memory k = _key(c, _u(p, i + 2, 1));
                MLP memory m = MLP(
                    int24(_s(_u(p, i + 3, 3), 3)), int24(_s(_u(p, i + 6, 3), 3)), _s(_u(p, i + 9, 16), 16),
                    bytes32(_u(p, i + 25, 32))
                );
                if (_u(p, i + 1, 1) == 0) {
                    n = _call(c, b, n, abi.encodeCall(IPM.modifyLiquidity, (k, m, "")), 2);
                } else {
                    (bool ok, bytes memory r) = c.helper.call(abi.encodeCall(Helper.ml, (c.pm, k, m)));
                    b[n++] = ok ? 1 : 0;
                    if (ok) {
                        (int256 cd, int256 fa) = abi.decode(r, (int256, int256));
                        b[n++] = uint256(cd);
                        b[n++] = uint256(fa);
                    } else {
                        uint256 w;
                        if (r.length >= 4) {
                            assembly ("memory-safe") {
                                w := shr(224, mload(add(r, 32)))
                            }
                        }
                        b[n++] = w;
                        b[n++] = 0;
                    }
                }
                i += 57;
            } else if (op == 4) {
                SP memory s = SP(_u(p, i + 2, 1) == 1, _s(_u(p, i + 3, 16), 16), uint160(_u(p, i + 19, 20)));
                n = _call(c, b, n, abi.encodeCall(IPM.swap, (_key(c, _u(p, i + 1, 1)), s, "")), 1);
                i += 39;
            } else if (op == 5) {
                n = _call(
                    c, b, n, abi.encodeCall(IPM.donate, (_key(c, _u(p, i + 1, 1)), _u(p, i + 2, 16), _u(p, i + 18, 16), "")), 1
                );
                i += 34;
            } else if (op == 6) {
                n = _call(
                    c, b, n, abi.encodeCall(IPM.mint, (address(this), uint256(uint160(_cur(c, _u(p, i + 1, 1)))), _u(p, i + 2, 16))), 0
                );
                i += 18;
            } else if (op == 7) {
                n = _call(
                    c, b, n, abi.encodeCall(IPM.burn, (address(this), uint256(uint160(_cur(c, _u(p, i + 1, 1)))), _u(p, i + 2, 16))), 0
                );
                i += 18;
            } else if (op == 8) {
                n = _snap(c, b, n, _u(p, i + 1, 2));
                i += 3;
            } else if (op == 9) {
                for (uint256 j; j < 3; j++) {
                    try this.sq(c.pm, _cur(c, j)) returns (int256 d) {
                        b[n++] = uint256(d);
                    } catch {
                        b[n++] = 0xFA11ED;
                    }
                }
                i += 1;
            } else if (op == 10) {
                n = _call(c, b, n, abi.encodeCall(IPM.collectProtocolFees, (address(this), _cur(c, _u(p, i + 1, 1)), 0)), 1);
                i += 2;
            } else {
                revert("bad op");
            }
        }
        return n;
    }
}
