// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Verifier harness for cycle 43, unit core-code-plant-cells. Written from src/ only.
// It does not use ActionsRouter, CurrencySettler, Deployers, NativeERC20 or any test double of the repository.

import {Test, Vm, console2} from "forge-std/Test.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../../src/interfaces/callback/IUnlockCallback.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {ModifyLiquidityParams, SwapParams} from "../../src/types/PoolOperation.sol";
import {BalanceDelta} from "../../src/types/BalanceDelta.sol";

interface ICoin {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

/// Ordinary token. Balances change only through transfer and mint.
contract PlainCoin {
    mapping(address => uint256) internal _bal;

    function balanceOf(address a) public view virtual returns (uint256) {
        return _bal[a];
    }

    function mint(address to, uint256 a) external virtual {
        _bal[to] += a;
    }

    function transfer(address to, uint256 a) external virtual returns (bool) {
        _bal[msg.sender] -= a;
        _bal[to] += a;
        return true;
    }
}

/// A2 route one. A system actor changes one holder's balance with no transfer
/// (protocol-level mint, chain refund, system burn).
contract GrantCoin is PlainCoin {
    function systemAdjust(address who, int256 change) external {
        if (change >= 0) _bal[who] += uint256(change);
        else _bal[who] -= uint256(-change);
    }
}

/// A2 route two. Every balance is shares times a global index (a rebase). The index moves with no transfer.
contract IndexCoin is PlainCoin {
    uint256 public index = 1e27;

    function balanceOf(address a) public view override returns (uint256) {
        return _bal[a] * index / 1e27;
    }

    function mint(address to, uint256 a) external override {
        _bal[to] += a * 1e27 / index;
    }

    function transfer(address to, uint256 a) external override returns (bool) {
        uint256 s = (a * 1e27 + index - 1) / index;
        _bal[msg.sender] -= s;
        _bal[to] += s;
        return true;
    }

    function setIndex(uint256 i) external {
        index = i;
    }
}

/// Transient slots, taken from the comments in src/libraries (keccak256(name) - 1) and recomputed with cast.
library Peek {
    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    bytes32 constant RES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;

    function lock(IPoolManager m) internal view returns (uint256) {
        return uint256(m.exttload(LOCK));
    }

    function count(IPoolManager m) internal view returns (uint256) {
        return uint256(m.exttload(COUNT));
    }

    function cur(IPoolManager m) internal view returns (address) {
        return address(uint160(uint256(m.exttload(CUR))));
    }

    function res(IPoolManager m) internal view returns (uint256) {
        return uint256(m.exttload(RES));
    }

    function delta(IPoolManager m, address who, address currency) internal view returns (int256) {
        return int256(uint256(m.exttload(keccak256(abi.encode(who, currency)))));
    }
}

/// The honest user. It syncs before every payment, pays what it owes, takes what it is owed.
/// If the PoolManager cannot pay a currency in full, it takes what is there and keeps the rest as claims.
contract Honest is IUnlockCallback {
    IPoolManager immutable m;
    address immutable owner;

    constructor(IPoolManager _m) {
        m = _m;
        owner = msg.sender;
    }

    receive() external payable {}

    function enter(PoolKey calldata key, int256 liq) external {
        require(msg.sender == owner);
        m.unlock(abi.encode(uint8(1), abi.encode(key, liq)));
    }

    function claim(address currency, uint256 amount) external {
        require(msg.sender == owner);
        m.unlock(abi.encode(uint8(2), abi.encode(currency, amount)));
    }

    function trade(PoolKey calldata key, bool zeroForOne, int256 amountSpecified) external {
        require(msg.sender == owner);
        m.unlock(abi.encode(uint8(3), abi.encode(key, zeroForOne, amountSpecified)));
    }

    function leave(PoolKey[] calldata keys, int256[] calldata liqs, address[] calldata curs) external {
        require(msg.sender == owner);
        m.unlock(abi.encode(uint8(4), abi.encode(keys, liqs, curs)));
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(m));
        (uint8 op, bytes memory arg) = abi.decode(data, (uint8, bytes));
        if (op == 1) {
            (PoolKey memory key, int256 liq) = abi.decode(arg, (PoolKey, int256));
            m.modifyLiquidity(key, ModifyLiquidityParams(-600, 600, liq, bytes32(0)), "");
            _square(Currency.unwrap(key.currency0));
            _square(Currency.unwrap(key.currency1));
        } else if (op == 2) {
            (address c, uint256 amount) = abi.decode(arg, (address, uint256));
            m.mint(address(this), uint256(uint160(c)), amount);
            _square(c);
        } else if (op == 3) {
            (PoolKey memory key, bool zf1, int256 amt) = abi.decode(arg, (PoolKey, bool, int256));
            m.swap(
                key,
                SwapParams(zf1, amt, zf1 ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341)),
                ""
            );
            _square(Currency.unwrap(key.currency0));
            _square(Currency.unwrap(key.currency1));
        } else {
            (PoolKey[] memory keys, int256[] memory liqs, address[] memory curs) =
                abi.decode(arg, (PoolKey[], int256[], address[]));
            for (uint256 i = 0; i < keys.length; i++) {
                m.modifyLiquidity(keys[i], ModifyLiquidityParams(-600, 600, -liqs[i], bytes32(0)), "");
            }
            for (uint256 i = 0; i < curs.length; i++) {
                uint256 held = m.balanceOf(address(this), uint256(uint160(curs[i])));
                if (held > 0) m.burn(address(this), uint256(uint160(curs[i])), held);
            }
            for (uint256 i = 0; i < curs.length; i++) {
                _square(curs[i]);
            }
        }
        return "";
    }

    /// Pays or takes until the delta of `c` is zero. The loop matters only for a token whose balance moves by
    /// one wei more or less than the amount transferred (share rounding of a rebasing token).
    function _square(address c) internal {
        for (uint256 i = 0; i < 4; i++) {
            int256 d = Peek.delta(m, address(this), c);
            if (d == 0) return;
            if (d < 0) {
                uint256 owe = uint256(-d);
                m.sync(Currency.wrap(c));
                if (c == address(0)) {
                    m.settle{value: owe}();
                } else {
                    ICoin(c).transfer(address(m), owe);
                    m.settle();
                }
            } else {
                uint256 want = uint256(d);
                uint256 there = c == address(0) ? address(m).balance : ICoin(c).balanceOf(address(m));
                if (want > there) {
                    m.mint(address(this), uint256(uint160(c)), want - there);
                    want = there;
                }
                if (want > 0) m.take(Currency.wrap(c), address(this), want);
            }
        }
    }
}

/// The attacker's second account. It does what the boss (the test contract) tells it.
contract Mole is IUnlockCallback {
    address immutable boss;
    IPoolManager immutable m;

    constructor(IPoolManager _m) {
        boss = msg.sender;
        m = _m;
    }

    receive() external payable {}

    function exec(address t, uint256 v, bytes calldata d) external returns (bytes memory r) {
        require(msg.sender == boss);
        bool ok;
        (ok, r) = t.call{value: v}(d);
        if (!ok) {
            assembly {
                revert(add(r, 32), mload(r))
            }
        }
    }

    function open(bytes calldata d) external {
        require(msg.sender == boss);
        m.unlock(d);
    }

    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        require(msg.sender == address(m));
        (bool ok, bytes memory r) = boss.call(d);
        if (!ok) {
            assembly {
                revert(add(r, 32), mload(r))
            }
        }
        return "";
    }
}

/// A contract that forces native value onto an address with no call to it.
contract Pusher {
    constructor(address payable to) payable {
        selfdestruct(to);
    }
}

struct Purse {
    uint256 x;
    uint256 y;
    uint256 z;
    uint256 n;
    uint256 cx;
    uint256 cy;
    uint256 cz;
    uint256 cn;
}

abstract contract VBase is Test, IUnlockCallback {
    IPoolManager m;
    address constant OWNER = address(0xA11CE);
    address constant CONTROLLER = address(0xFEE5);

    PlainCoin X; // the changing currency in the A2 tests (GrantCoin or IndexCoin)
    PlainCoin Y;
    PlainCoin Z;
    PoolKey kXY;
    PoolKey kYZ;
    PoolKey kNY;

    Honest hana; // positions in X/Y, Y/Z, native/Y and claims in X, Y, Z, native
    Honest yuki; // positions in Y/Z only and claims in Y, Z: a user of the other currencies
    Mole mole;

    int256 constant LIQ = 10_000e18;
    uint160 constant P11 = 79228162514264337593543950336;
    uint160 constant PMIN = 4295128740;
    uint160 constant PMAX = 1461446703485210103287273052203988822378723970341;

    receive() external payable {
        _onReceive();
    }

    function _onReceive() internal virtual {}

    function _key(address a, address b) internal pure returns (PoolKey memory k) {
        (address lo, address hi) = a < b ? (a, b) : (b, a);
        k = PoolKey(Currency.wrap(lo), Currency.wrap(hi), 3000, 60, IHooks(address(0)));
    }

    function _world(PlainCoin x) internal {
        m = IPoolManager(address(new PoolManager(OWNER)));
        vm.prank(OWNER);
        m.setProtocolFeeController(CONTROLLER);
        X = x;
        Y = new PlainCoin();
        Z = new PlainCoin();
        kXY = _key(address(X), address(Y));
        kYZ = _key(address(Y), address(Z));
        kNY = _key(address(0), address(Y));
        m.initialize(kXY, P11);
        m.initialize(kYZ, P11);
        m.initialize(kNY, P11);

        hana = new Honest(m);
        yuki = new Honest(m);
        mole = new Mole(m);
        X.mint(address(hana), 1000e18);
        Y.mint(address(hana), 2000e18);
        Z.mint(address(hana), 1000e18);
        vm.deal(address(hana), 1000 ether);
        Y.mint(address(yuki), 1000e18);
        Z.mint(address(yuki), 1000e18);

        hana.enter(kXY, LIQ);
        hana.enter(kYZ, LIQ);
        hana.enter(kNY, LIQ);
        hana.claim(address(X), 10e18);
        hana.claim(address(Y), 10e18);
        hana.claim(address(Z), 10e18);
        hana.claim(address(0), 10 ether);
        yuki.enter(kYZ, LIQ);
        yuki.claim(address(Y), 10e18);
        yuki.claim(address(Z), 10e18);

        // the attacker: this contract and its mole
        X.mint(address(this), 1000e18);
        Y.mint(address(this), 1000e18);
        Z.mint(address(this), 1000e18);
        vm.deal(address(this), 100 ether);
        vm.deal(address(mole), 0);
    }

    function _purse(address who) internal view returns (Purse memory p) {
        p.x = X.balanceOf(who);
        p.y = Y.balanceOf(who);
        p.z = Z.balanceOf(who);
        p.n = who.balance;
        p.cx = m.balanceOf(who, uint256(uint160(address(X))));
        p.cy = m.balanceOf(who, uint256(uint160(address(Y))));
        p.cz = m.balanceOf(who, uint256(uint160(address(Z))));
        p.cn = m.balanceOf(who, 0);
    }

    function _hanaLeaves() internal {
        PoolKey[] memory keys = new PoolKey[](3);
        keys[0] = kXY;
        keys[1] = kYZ;
        keys[2] = kNY;
        int256[] memory liqs = new int256[](3);
        liqs[0] = LIQ;
        liqs[1] = LIQ;
        liqs[2] = LIQ;
        address[] memory curs = new address[](4);
        curs[0] = address(X);
        curs[1] = address(Y);
        curs[2] = address(Z);
        curs[3] = address(0);
        hana.leave(keys, liqs, curs);
    }

    function _yukiLeaves() internal {
        PoolKey[] memory keys = new PoolKey[](1);
        keys[0] = kYZ;
        int256[] memory liqs = new int256[](1);
        liqs[0] = LIQ;
        address[] memory curs = new address[](2);
        curs[0] = address(Y);
        curs[1] = address(Z);
        yuki.leave(keys, liqs, curs);
    }

    function _closed() internal view {
        assertEq(Peek.lock(m), 0, "lock slot is not 0 after the top-level call");
        assertEq(Peek.count(m), 0, "nonzero delta count is not 0 after the top-level call");
    }

    function _same(Purse memory a, Purse memory b, string memory who) internal pure {
        assertEq(a.x, b.x, string.concat(who, ": X"));
        assertEq(a.y, b.y, string.concat(who, ": Y"));
        assertEq(a.z, b.z, string.concat(who, ": Z"));
        assertEq(a.n, b.n, string.concat(who, ": native"));
        assertEq(a.cx, b.cx, string.concat(who, ": X claims"));
        assertEq(a.cy, b.cy, string.concat(who, ": Y claims"));
        assertEq(a.cz, b.cz, string.concat(who, ": Z claims"));
        assertEq(a.cn, b.cn, string.concat(who, ": native claims"));
    }

    function _show(string memory tag, Purse memory p) internal view {
        console2.log(
            string.concat(
                tag,
                " X=",
                vm.toString(p.x),
                " Y=",
                vm.toString(p.y),
                " Z=",
                vm.toString(p.z),
                " native=",
                vm.toString(p.n),
                " claims(X,Y,Z,native)=",
                vm.toString(p.cx),
                ",",
                vm.toString(p.cy),
                ",",
                vm.toString(p.cz),
                ",",
                vm.toString(p.cn)
            )
        );
    }

    /// The attacker's callback: run the step named in `d` as a call to itself, so each step is one function here.
    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        require(msg.sender == address(m), "not manager");
        (bool ok, bytes memory r) = address(this).call(d);
        if (!ok) {
            assembly {
                revert(add(r, 32), mload(r))
            }
        }
        return r;
    }

    modifier self() {
        require(msg.sender == address(this) || msg.sender == address(mole), "self only");
        _;
    }
}
