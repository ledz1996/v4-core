// SPDX-License-Identifier: MIT
pragma solidity 0.8.26;
import {CurrencyDelta} from "src/libraries/CurrencyDelta.sol";
import {Currency, CurrencyLibrary} from "src/types/Currency.sol";
import {Hooks} from "src/libraries/Hooks.sol";
import {IHooks} from "src/interfaces/IHooks.sol";
import {ParseBytes} from "src/libraries/ParseBytes.sol";
contract Sites {
    using ParseBytes for bytes;
    function slot(Currency c, address t, int128 d) external returns (int256 p, int256 n) {
        (p, n) = CurrencyDelta.applyDelta(c, t, d);
    }
    function pay(Currency c, address to, uint256 a) external { c.transfer(to, a); }
    function hook(IHooks h, bytes calldata data) external returns (int256 r, uint24 f) {
        bytes memory res = Hooks.callHook(h, data);
        r = res.parseReturnDelta(); f = res.parseFee();
    }
}
