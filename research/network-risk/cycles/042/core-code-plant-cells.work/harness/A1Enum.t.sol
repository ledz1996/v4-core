// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 042, cell unlock-close under A1, second method. Exhaustive enumeration of orderings of top-level calls by
// two attacker contracts and one honest user, all in one transient storage (run WITHOUT --isolate), against the
// real PoolManager. Shares no code with Actor.sol, World.sol or A1SecondCaller.t.sol.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IPoolManager} from "../../src/interfaces/IPoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {BalanceDelta} from "../../src/types/BalanceDelta.sol";
import {ModifyLiquidityParams} from "../../src/types/PoolOperation.sol";

/// one attacker contract. step(b) is one top-level call.
contract Two {
    PoolManager immutable m;
    MockERC20 immutable t0;
    address immutable hon;
    Two public other;
    uint256 public guardBreaks; // guarded calls that went through with the manager locked

    constructor(PoolManager _m, MockERC20 _t0, address _hon) payable {
        m = _m;
        t0 = _t0;
        hon = _hon;
    }

    receive() external payable {}

    function setOther(Two o) external {
        other = o;
    }

    function delta(address c) public view returns (int256) {
        return int256(uint256(m.exttload(keccak256(abi.encode(address(this), c)))));
    }

    function _raw(bytes memory data, uint256 value) internal returns (bool ok) {
        (ok,) = address(m).call{value: value}(data);
    }

    function step(uint8 b) external returns (bool ok) {
        address self = address(this);
        uint256 id0 = uint256(uint160(address(t0)));
        if (b == 0) return _raw(abi.encodeWithSelector(IPoolManager.sync.selector, address(t0)), 0);
        if (b == 1) return _raw(abi.encodeWithSelector(IPoolManager.sync.selector, address(0)), 0);
        if (b == 2) return t0.transfer(address(m), 2 ether);
        if (b == 13) {
            // every guarded entry point with no unlock
            if (_raw(abi.encodeWithSelector(IPoolManager.take.selector, address(t0), self, 1 ether), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.take.selector, address(0), self, 1 ether), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.settle.selector), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.settleFor.selector, self), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.mint.selector, self, id0, 1 ether), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.burn.selector, hon, id0, 1 ether), 0)) guardBreaks++;
            if (_raw(abi.encodeWithSelector(IPoolManager.clear.selector, address(t0), 0), 0)) guardBreaks++;
            return true;
        }
        return _raw(abi.encodeWithSelector(IPoolManager.unlock.selector, abi.encode(b)), 0);
    }

    /// the other attacker calls this while it holds the unlock
    function pull(uint256 amt) external {
        m.take(Currency.wrap(address(t0)), address(this), amt);
    }

    function inner() external {
        require(msg.sender == address(this));
        m.sync(Currency.wrap(address(t0)));
        t0.transfer(address(m), 2 ether);
        m.settle();
        revert("inner call reverts on purpose");
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(m));
        uint8 b = abi.decode(data, (uint8));
        address self = address(this);
        Currency c0 = Currency.wrap(address(t0));
        Currency nat = Currency.wrap(address(0));
        uint256 id0 = uint256(uint160(address(t0)));
        bool skipClose;
        if (b == 3) {
            // unlock and return
        } else if (b == 4) {
            m.settle(); // whatever is synced, no value
        } else if (b == 5) {
            m.settle{value: 3 ether}(); // reverts when an ERC-20 is synced
        } else if (b == 6) {
            m.take(c0, self, 1 ether);
        } else if (b == 7) {
            m.take(nat, self, 1 ether);
        } else if (b == 8) {
            m.sync(c0);
            t0.transfer(address(m), 4 ether);
            m.settle();
            m.mint(self, id0, 4 ether);
        } else if (b == 9) {
            m.burn(self, id0, 4 ether); // own claims, reverts when it has none
        } else if (b == 10) {
            m.sync(c0);
            t0.transfer(address(m), 3 ether);
            m.settle();
            m.clear(c0, 3 ether);
        } else if (b == 11) {
            m.sync(c0);
            t0.transfer(address(m), 3 ether);
            m.settleFor(address(other));
            other.pull(3 ether);
        } else if (b == 12) {
            try this.inner() {} catch {}
        } else if (b == 14) {
            m.burn(hon, id0, 1 ether); // the honest user's claims
            m.burn(hon, 0, 1 ether);
        } else if (b == 15) {
            m.sync(c0); // a sync inside an unlock, never settled
            skipClose = true;
        } else if (b == 16) {
            m.take(c0, self, 1 ether); // take and leave without paying
            skipClose = true;
        } else if (b == 17) {
            other.pull(1 ether); // the other attacker takes inside this unlock, nobody pays
            skipClose = true;
        }
        if (!skipClose) {
            _close(address(t0));
            _close(address(0));
        }
        return "";
    }

    function _close(address c) internal {
        int256 d = delta(c);
        if (d > 0) {
            m.take(Currency.wrap(c), address(this), uint256(d));
        } else if (d < 0) {
            if (c == address(0)) {
                m.sync(Currency.wrap(address(0)));
                m.settle{value: uint256(-d)}();
            } else {
                m.sync(Currency.wrap(c));
                t0.transfer(address(m), uint256(-d));
                m.settle();
            }
        }
    }
}

/// honest user: a position in the native/t0 pool and claims of both currencies
contract HonA1 {
    PoolManager immutable m;
    MockERC20 immutable t0;
    uint8 mode;
    PoolKey key;

    constructor(PoolManager _m, MockERC20 _t0) payable {
        m = _m;
        t0 = _t0;
        key = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(_t0)), 3000, 60, IHooks(address(0)));
    }

    receive() external payable {}

    /// 1 initial deposit, 2 withdraw everything, 3 native deposit with settle{value} and no sync (as CurrencySettler),
    /// 4 token deposit with sync, transfer, settle, 5 burn 1 token claim and take it
    function act(uint8 md) external returns (bool ok) {
        mode = md;
        (ok,) = address(m).call(abi.encodeWithSelector(IPoolManager.unlock.selector, ""));
    }

    function unlockCallback(bytes calldata) external returns (bytes memory) {
        require(msg.sender == address(m));
        Currency c0 = Currency.wrap(address(t0));
        Currency nat = Currency.wrap(address(0));
        uint256 id0 = uint256(uint160(address(t0)));
        if (mode == 1) {
            (BalanceDelta d,) = m.modifyLiquidity(key, ModifyLiquidityParams(-60, 60, 1000 ether, 0), "");
            m.settle{value: uint256(uint128(-d.amount0()))}();
            m.sync(c0);
            t0.transfer(address(m), uint256(uint128(-d.amount1())));
            m.settle();
            m.settle{value: 10 ether}();
            m.mint(address(this), 0, 10 ether);
            m.sync(c0);
            t0.transfer(address(m), 10 ether);
            m.settle();
            m.mint(address(this), id0, 10 ether);
        } else if (mode == 2) {
            (BalanceDelta d,) = m.modifyLiquidity(key, ModifyLiquidityParams(-60, 60, -1000 ether, 0), "");
            m.take(nat, address(this), uint256(uint128(d.amount0())));
            m.take(c0, address(this), uint256(uint128(d.amount1())));
            uint256 n = m.balanceOf(address(this), 0);
            m.burn(address(this), 0, n);
            m.take(nat, address(this), n);
            uint256 k = m.balanceOf(address(this), id0);
            m.burn(address(this), id0, k);
            m.take(c0, address(this), k);
        } else if (mode == 3) {
            m.settle{value: 2 ether}();
            m.mint(address(this), 0, 2 ether);
        } else if (mode == 4) {
            m.sync(c0);
            t0.transfer(address(m), 2 ether);
            uint256 paid = m.settle();
            require(paid == 2 ether, "honest deposit credited a different amount");
            m.mint(address(this), id0, 2 ether);
        } else if (mode == 5) {
            m.burn(address(this), id0, 1 ether);
            m.take(c0, address(this), 1 ether);
        }
        return "";
    }
}

contract A1EnumTest is Test {
    uint256 constant NA = 18; // attacker steps per attacker
    uint256 constant NSYM = 2 * NA + 3; // plus three honest steps
    PoolManager m;
    MockERC20 t0;
    HonA1 hon;
    Two f;
    Two s;
    uint256 honEndNative;
    uint256 honEndT0;
    uint256 attStartNative;
    uint256 attStartT0;
    bytes32 constant LOCK = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant CUR = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;

    struct Res {
        uint256 seqs;
        uint256 stepsOk;
        uint256 stepsReverted;
        uint256 honestBlocked; // honest native deposits that reverted
        uint256 honestOther; // honest token deposits or withdrawals that reverted
        uint256 maxAttackerLossT0;
        uint256 secondGainFromFirst; // sequences in which one attacker ended above its start (paid for by the other)
    }

    function setUp() public {
        m = new PoolManager(address(this));
        t0 = new MockERC20("T", "T", 18);
        hon = new HonA1{value: 100 ether}(m, t0);
        t0.mint(address(hon), 100 ether);
        f = new Two{value: 100 ether}(m, t0, address(hon));
        s = new Two{value: 100 ether}(m, t0, address(hon));
        t0.mint(address(f), 100 ether);
        t0.mint(address(s), 100 ether);
        f.setOther(s);
        s.setOther(f);
        m.initialize(PoolKey(Currency.wrap(address(0)), Currency.wrap(address(t0)), 3000, 60, IHooks(address(0))), 79228162514264337593543950336);
        require(hon.act(1), "honest deposit");
        uint256 snap = vm.snapshotState();
        require(hon.act(2), "honest withdraw");
        uint256 n = address(hon).balance;
        uint256 k = t0.balanceOf(address(hon));
        vm.revertToStateAndDelete(snap);
        honEndNative = n;
        honEndT0 = k;
        attStartNative = 200 ether;
        attStartT0 = 200 ether;
    }

    function _valN(address w) internal view returns (uint256) {
        return w.balance + m.balanceOf(w, 0);
    }

    function _valT(address w) internal view returns (uint256) {
        return t0.balanceOf(w) + m.balanceOf(w, uint256(uint160(address(t0))));
    }

    function _do(uint8 sym, Res memory r) internal {
        bool ok;
        if (sym < NA) ok = f.step(sym);
        else if (sym < 2 * NA) ok = s.step(uint8(sym - NA));
        else {
            ok = hon.act(uint8(sym - 2 * NA + 3)); // modes 3, 4, 5
            if (!ok) {
                if (sym == 2 * NA) r.honestBlocked++;
                else r.honestOther++;
            }
        }
        if (ok) r.stepsOk++;
        else r.stepsReverted++;
        // after every top-level call: lock closed, no delta outstanding
        require(m.exttload(LOCK) == bytes32(0), "lock left open");
        require(m.exttload(COUNT) == bytes32(0), "nonzero delta count left");
    }

    function chunk(uint8 a, uint256 len) external returns (Res memory r) {
        require(msg.sender == address(this));
        uint8[] memory seq = new uint8[](len);
        seq[0] = a;
        uint256 n = NSYM ** (len - 1);
        for (uint256 k = 0; k < n; k++) {
            uint256 t = k;
            for (uint256 i = 1; i < len; i++) {
                seq[i] = uint8(t % NSYM);
                t /= NSYM;
            }
            uint256 snap = vm.snapshotState();
            m.sync(Currency.wrap(address(0)));
            for (uint256 i = 0; i < len; i++) {
                _do(seq[i], r);
            }
            r.seqs++;
            require(f.guardBreaks() == 0 && s.guardBreaks() == 0, "a guarded call went through with the manager locked");
            // the two attackers together hold no more than they started with
            uint256 vn = _valN(address(f)) + _valN(address(s));
            uint256 vt = _valT(address(f)) + _valT(address(s));
            require(vn <= attStartNative, "attackers gained native");
            require(vt <= attStartT0, "attackers gained t0");
            if (attStartT0 - vt > r.maxAttackerLossT0) r.maxAttackerLossT0 = attStartT0 - vt;
            if (_valT(address(f)) > 100 ether || _valT(address(s)) > 100 ether) r.secondGainFromFirst++;
            // the honest user takes everything, with whatever is still synced left in place
            require(hon.act(2), "FREEZE: honest withdrawal reverted");
            require(address(hon).balance == honEndNative, "honest native differs from the untouched world");
            require(t0.balanceOf(address(hon)) == honEndT0, "honest t0 differs from the untouched world");
            vm.revertToStateAndDelete(snap);
        }
    }

    function _all(uint256 len, uint8 from, uint8 to) internal {
        Res memory tot;
        for (uint8 a = from; a < to; a++) {
            Res memory r = this.chunk(a, len);
            tot.seqs += r.seqs;
            tot.stepsOk += r.stepsOk;
            tot.stepsReverted += r.stepsReverted;
            tot.honestBlocked += r.honestBlocked;
            tot.honestOther += r.honestOther;
            tot.secondGainFromFirst += r.secondGainFromFirst;
            if (r.maxAttackerLossT0 > tot.maxAttackerLossT0) tot.maxAttackerLossT0 = r.maxAttackerLossT0;
        }
        emit log_named_uint("sequence length", len);
        emit log_named_uint("sequences", tot.seqs);
        emit log_named_uint("top-level calls that completed", tot.stepsOk);
        emit log_named_uint("top-level calls that reverted", tot.stepsReverted);
        emit log_named_uint("honest native deposits that reverted (blocked deposit)", tot.honestBlocked);
        emit log_named_uint("honest token deposits or claim withdrawals that reverted", tot.honestOther);
        emit log_named_uint("sequences in which one attacker ended above its start, paid for by the other", tot.secondGainFromFirst);
        emit log_named_decimal_uint("largest combined attacker loss of t0", tot.maxAttackerLossT0, 18);
        assertEq(tot.honestOther, 0, "an honest token deposit or a withdrawal was blocked");
    }

    function _len() internal view returns (uint256) {
        return vm.envOr("ENUM_LEN", uint256(3));
    }

    function test_a1enum_part0() public { _all(_len(), 0, 10); }
    function test_a1enum_part1() public { _all(_len(), 10, 20); }
    function test_a1enum_part2() public { _all(_len(), 20, 30); }
    function test_a1enum_part3() public { _all(_len(), 30, uint8(NSYM)); }
}
