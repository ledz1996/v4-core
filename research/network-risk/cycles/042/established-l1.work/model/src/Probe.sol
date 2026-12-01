// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;
// Read-only probe. Its runtime code is placed at an unused address with a state override in eth_call. Nothing is deployed or sent.
interface IERC20Like { function balanceOf(address) external view returns (uint256); }
contract Bomb { constructor(address payable to) payable { selfdestruct(to); } }
contract Probe {
    struct Out {
        uint256 pmNative0; uint256 faceBal0; bool faceBalOk;
        bool plainOk; uint256 pmNative1;
        bool faceXferOk; bytes faceXferRet; uint256 pmNative2; uint256 probeNative2;
        bool faceXferNoValueOk; bytes faceXferNoValueRet; uint256 pmNative3;
        bool eoaXferOk; bytes eoaXferRet; uint256 eoaNative;
        bool bombOk; uint256 pmNative4; uint256 faceBal4;
        bool wrapDepositOk; bool wrapXferOk; uint256 pmNative5; uint256 wrapBalOfPm0; uint256 wrapBalOfPm1; uint256 wrapNative0; uint256 wrapNative1;
    }
    function bal(address t, address a) internal view returns (bool ok, uint256 v) {
        if (t.code.length == 0) return (false, 0);
        (bool s, bytes memory r) = t.staticcall(abi.encodeWithSelector(0x70a08231, a));
        if (s && r.length >= 32) return (true, abi.decode(r, (uint256)));
    }
    function run(address pm, address face, address wrap) external returns (Out memory o) {
        uint256 one = 1 ether;
        o.pmNative0 = pm.balance; (o.faceBalOk, o.faceBal0) = bal(face, pm);
        (o.plainOk,) = pm.call{value: one}(""); o.pmNative1 = pm.balance;
        if (face != address(0)) {
            (o.faceXferOk, o.faceXferRet) = face.call{value: one}(abi.encodeWithSelector(0xa9059cbb, pm, one));
            o.pmNative2 = pm.balance; o.probeNative2 = address(this).balance;
            (o.faceXferNoValueOk, o.faceXferNoValueRet) = face.call(abi.encodeWithSelector(0xa9059cbb, pm, one));
            o.pmNative3 = pm.balance;
            address eoa = address(uint160(uint256(keccak256("established-l1 probe eoa"))));
            (o.eoaXferOk, o.eoaXferRet) = face.call{value: one}(abi.encodeWithSelector(0xa9059cbb, eoa, one));
            o.eoaNative = eoa.balance;
        }
        try new Bomb{value: one}(payable(pm)) { o.bombOk = true; } catch {}
        o.pmNative4 = pm.balance; (, o.faceBal4) = bal(face, pm);
        if (wrap != address(0)) {
            (, o.wrapBalOfPm0) = bal(wrap, pm); o.wrapNative0 = wrap.balance;
            (o.wrapDepositOk,) = wrap.call{value: one}(abi.encodeWithSelector(0xd0e30db0));
            (o.wrapXferOk,) = wrap.call(abi.encodeWithSelector(0xa9059cbb, pm, one));
            (, o.wrapBalOfPm1) = bal(wrap, pm); o.wrapNative1 = wrap.balance; o.pmNative5 = pm.balance;
        }
    }
}
