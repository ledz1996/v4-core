// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
// Verifier's driver: runs a canary sequence inside unlock and reverts with the observed values.
// Used only by eth_call with a state override. Sends nothing.
struct PoolKey { address c0; address c1; uint24 fee; int24 ts; address hooks; }
struct MLP { int24 lo; int24 hi; int256 dl; bytes32 salt; }
struct SP { bool zf; int256 amt; uint160 lim; }
interface IPM {
    function initialize(PoolKey memory k, uint160 p) external returns (int24);
    function unlock(bytes calldata d) external returns (bytes memory);
    function modifyLiquidity(PoolKey memory k, MLP memory p, bytes calldata h) external returns (int256, int256);
    function swap(PoolKey memory k, SP memory p, bytes calldata h) external returns (int256);
    function donate(PoolKey memory k, uint256 a0, uint256 a1, bytes calldata h) external returns (int256);
    function extsload(bytes32 s) external view returns (bytes32);
}
contract Drv {
    IPM pm;
    uint160 constant P0 = 249814948681787730560168832654246943025507189998;
    uint160 constant MAXL = 1461446703485210103287273052203988822378723970341;
    uint160 constant MINL = 4295128740;
    function run(address _pm, uint8 which) external returns (bytes memory r) {
        pm = IPM(_pm);
        try pm.unlock(abi.encode(which)) returns (bytes memory x) { return x; } catch (bytes memory e) { return e; }
    }
    function key(uint24 fee) internal view returns (PoolKey memory k) {
        k = PoolKey(address(0), address(uint160(0xAa)), fee, 32767, address(0));
    }
    function st(PoolKey memory k) internal view returns (uint256[5] memory o) {
        bytes32 base = keccak256(abi.encode(keccak256(abi.encode(k)), uint256(6)));
        for (uint256 i = 0; i < 4; i++) o[i] = uint256(pm.extsload(bytes32(uint256(base) + i)));
    }
    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        uint8 which = abi.decode(d, (uint8));
        uint24 fee = which == 0 ? 3000 : 0;
        PoolKey memory k = key(fee);
        bytes memory out;
        int24 t0 = pm.initialize(k, P0);
        (int256 cd, int256 fa) = pm.modifyLiquidity(k, MLP(851942, 884709, 111784961187105461123044393390, 0), "");
        out = abi.encode(t0, cd, fa);
        if (which == 0) {
            out = abi.encode(out, pm.swap(k, SP(false, -2000, MAXL), ""), st(k));
            out = abi.encode(out, pm.donate(k, 1, 1, ""), st(k));
            out = abi.encode(out, pm.swap(k, SP(true, 1000, MINL), ""), st(k));
            out = abi.encode(out, pm.donate(k, 0, 1 << 97, ""), st(k));
        } else if (which == 1 || which == 2) {
            int256 a = which == 1 ? -int256((1 << 127) - 1) : -int256(1 << 127);
            out = abi.encode(out, pm.swap(k, SP(false, a, MAXL), ""), st(k));
            out = abi.encode(out, pm.donate(k, 1, 1, ""), st(k));
            out = abi.encode(out, pm.donate(k, 0, 1 << 97, ""), st(k));
            out = abi.encode(out, pm.swap(k, SP(true, 1000, MINL), ""), st(k));
        } else {
            out = abi.encode(out, pm.swap(k, SP(false, -int256((1 << 127) - 1), MAXL), ""), st(k));
            out = abi.encode(out, pm.donate(k, 1, 1, ""), st(k));
            try pm.swap(k, SP(false, int256((1 << 127) - 1), MAXL), "") returns (int256 z) {
                out = abi.encode(out, uint256(1), z);
            } catch (bytes memory e) {
                out = abi.encode(out, uint256(2), e);
            }
        }
        bytes memory o2 = abi.encode(uint256(0x5eed), out);
        assembly { revert(add(o2, 32), mload(o2)) }
    }
}
