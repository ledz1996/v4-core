// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.24;

// Cycle 043, cell unlock-close under A2, second method. Exhaustive enumeration of orderings of top-level calls in one
// transient storage (run WITHOUT --isolate, block gas limit off). This file shares no code with Kit43.sol, A2World.sol
// or A2Rebase.t.sol: it has its own driver with fixed actions, its own honest user and its own changing currency,
// which keeps shares and an index (a rebase moves the index) where the first method stores balances directly.
// ENUM_LEN sets the length (default 3). ENUM_PREFIX fixes the first symbol (0 to 24) or the first two
// (first + 25 * (second + 1)), so a longer length can be split over several forge runs.
import {Test} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "../../src/PoolManager.sol";
import {IHooks} from "../../src/interfaces/IHooks.sol";
import {Currency} from "../../src/types/Currency.sol";
import {PoolKey} from "../../src/types/PoolKey.sol";
import {BalanceDelta} from "../../src/types/BalanceDelta.sol";
import {ModifyLiquidityParams} from "../../src/types/PoolOperation.sol";

contract IdxToken {
    mapping(address => uint256) public sharesOf;
    uint256 public index = 1e18;

    function balanceOf(address a) public view returns (uint256) {
        return sharesOf[a] * index / 1e18;
    }

    function give(address to, uint256 amount) external {
        sharesOf[to] += amount * 1e18 / index;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        uint256 sh = (amount * 1e18 + index - 1) / index;
        sharesOf[msg.sender] -= sh;
        sharesOf[to] += sh;
        return true;
    }

    function moveIndex(uint256 bps) external {
        index = index * bps / 10000;
    }

    function bump(address who, uint256 amount) external {
        sharesOf[who] += amount * 1e18 / index;
    }

    function cut(address who, uint256 amount) external {
        uint256 sh = (amount * 1e18 + index - 1) / index;
        // a debit cannot take more than the account holds
        sharesOf[who] -= sh > sharesOf[who] ? sharesOf[who] : sh;
    }
}

contract Drv {
    bytes32 constant DELTA_SLOT_SEED = 0;
    PoolManager immutable m;
    IdxToken immutable r;
    MockERC20 immutable s;
    Drv public other;
    PoolKey key;

    constructor(PoolManager _m, IdxToken _r, MockERC20 _s) {
        m = _m;
        r = _r;
        s = _s;
        key = PoolKey(Currency.wrap(address(0)), Currency.wrap(address(_s)), 3000, 60, IHooks(address(0)));
    }

    receive() external payable {}

    function setOther(Drv o) external {
        other = o;
    }

    function go(uint8 act) external returns (bool ok) {
        try m.unlock(abi.encode(act)) {
            ok = true;
        } catch {
            ok = false;
        }
    }

    function syncOnly(address c) external {
        m.sync(Currency.wrap(c));
    }

    /// every guarded entry point, called with the manager locked. Returns true if any of them went through.
    function guarded() external returns (bool any) {
        Currency R = Currency.wrap(address(r));
        try m.take(R, address(this), 1) {
            any = true;
        } catch {}
        try m.settle() {
            any = true;
        } catch {}
        try m.settleFor(address(this)) {
            any = true;
        } catch {}
        try m.mint(address(this), uint160(address(r)), 1) {
            any = true;
        } catch {}
        try m.burn(address(this), uint160(address(r)), 1) {
            any = true;
        } catch {}
        try m.clear(R, 0) {
            any = true;
        } catch {}
    }

    function _delta(address c) internal view returns (int256 d) {
        bytes32 slot;
        address me = address(this);
        assembly {
            mstore(0, me)
            mstore(32, c)
            slot := keccak256(0, 64)
        }
        d = int256(uint256(m.exttload(slot)));
    }

    function _takeAll(address c) internal {
        int256 d = _delta(c);
        if (d > 0) {
            uint256 want = uint256(d);
            if (c == address(r)) {
                uint256 have = r.balanceOf(address(m));
                if (want > have) {
                    m.mint(address(this), uint160(c), want - have);
                    want = have;
                }
            }
            if (want > 0) m.take(Currency.wrap(c), address(this), want);
        }
    }

    function _min(uint256 a, uint256 b) internal pure returns (uint256) {
        return a < b ? a : b;
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(m));
        uint8 act = abi.decode(data, (uint8));
        Currency R = Currency.wrap(address(r));
        Currency S = Currency.wrap(address(s));
        if (act == 0) {
            // settle whatever bracket is open and take every credit
            m.settle();
            _takeAll(address(r));
            _takeAll(address(s));
            _takeAll(address(0));
        } else if (act == 1) {
            m.sync(R);
            m.settle();
            _takeAll(address(r));
        } else if (act == 2) {
            m.take(R, address(this), 1 ether);
        } else if (act == 3) {
            m.take(S, address(this), 1 ether);
        } else if (act == 4) {
            m.sync(R);
            r.transfer(address(m), 2 ether);
            uint256 c = m.settle();
            m.mint(address(this), uint160(address(r)), c);
        } else if (act == 5) {
            uint256 x = _min(m.balanceOf(address(this), uint160(address(r))), r.balanceOf(address(m)));
            if (x > 0) {
                m.burn(address(this), uint160(address(r)), x);
                m.take(R, address(this), x);
            }
        } else if (act == 6) {
            m.sync(R);
            r.moveIndex(11000);
            m.settle();
            _takeAll(address(r));
        } else if (act == 7) {
            uint256 b = r.balanceOf(address(m));
            m.take(R, address(this), b);
            r.moveIndex(11000);
            m.sync(R);
            r.transfer(address(m), b + 2);
            m.settle();
            _takeAll(address(r));
        } else if (act == 8) {
            m.sync(R);
            r.transfer(address(m), 20 ether);
            m.settle();
            r.moveIndex(9000);
            _takeAll(address(r));
        } else if (act == 9) {
            m.sync(R);
            r.bump(address(m), 1 ether);
            m.settleFor(address(other));
        } else if (act == 20) {
            m.sync(S);
            s.transfer(address(m), 1 ether);
            uint256 c = m.settle();
            m.mint(address(this), uint160(address(s)), c);
        } else if (act == 21) {
            m.burn(address(this), uint160(address(s)), 1 ether);
            m.take(S, address(this), 1 ether);
        } else if (act == 22) {
            uint256 c = m.settle{value: 1 ether}();
            m.mint(address(this), 0, c);
        } else if (act == 23) {
            m.sync(R);
            r.transfer(address(m), 1 ether);
            uint256 c = m.settle();
            m.mint(address(this), uint160(address(r)), c);
        } else if (act == 24) {
            uint256 x = _min(_min(1 ether, m.balanceOf(address(this), uint160(address(r)))), r.balanceOf(address(m)));
            if (x > 0) {
                m.burn(address(this), uint160(address(r)), x);
                m.take(R, address(this), x);
            }
        } else if (act == 30) {
            // honest setup: liquidity in native/S, claims of S, native and R
            (BalanceDelta d,) = m.modifyLiquidity(key, ModifyLiquidityParams(-120, 120, 100 ether, 0), "");
            m.sync(Currency.wrap(address(0)));
            m.settle{value: uint256(uint128(-d.amount0()))}();
            m.sync(S);
            s.transfer(address(m), uint256(uint128(-d.amount1())) + 4 ether);
            m.settle();
            m.mint(address(this), uint160(address(s)), 4 ether);
            m.sync(Currency.wrap(address(0)));
            m.settle{value: 3 ether}();
            m.mint(address(this), 0, 3 ether);
            m.sync(R);
            r.transfer(address(m), 5 ether);
            uint256 c = m.settle();
            m.mint(address(this), uint160(address(r)), c);
        } else if (act == 31) {
            // honest exit of S and native: remove the position, burn every S and native claim
            m.modifyLiquidity(key, ModifyLiquidityParams(-120, 120, -100 ether, 0), "");
            uint256 cs = m.balanceOf(address(this), uint160(address(s)));
            if (cs > 0) m.burn(address(this), uint160(address(s)), cs);
            uint256 cn = m.balanceOf(address(this), 0);
            if (cn > 0) m.burn(address(this), 0, cn);
            _takeAll(address(s));
            _takeAll(address(0));
        } else if (act == 32) {
            // honest exit of R: as much of its claims as the PoolManager can pay
            uint256 x = _min(m.balanceOf(address(this), uint160(address(r))), r.balanceOf(address(m)));
            if (x > 0) {
                m.burn(address(this), uint160(address(r)), x);
                m.take(R, address(this), x);
            }
        }
        return "";
    }
}

struct Out {
    uint256 honS;
    uint256 honNat;
    uint256 honR;
    uint256 honRUnpaid;
    uint256 attS;
    uint256 attNat;
    uint256 attR;
    uint256 pmR;
    bool sExit;
    uint256 flags; // bit 0 guarded call went through, bit 1 unpaid take went through, bit 2 lock or delta count left,
        // bit 3 honest S call reverted, bit 4 honest native deposit reverted, bit 5 it reverted with no currency synced
}

contract A2EnumTest is Test {
    uint256 constant NSYM = 25;
    bytes32 constant LOCK_SLOT = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;
    bytes32 constant COUNT_SLOT = 0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 constant CUR_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    uint256 constant FUND = 1000 ether;

    PoolManager m;
    IdxToken r;
    MockERC20 s;
    Drv d1;
    Drv d2;
    Drv hon;

    function setUp() public {
        m = new PoolManager(address(this));
        r = new IdxToken();
        s = new MockERC20("S", "S", 18);
        d1 = new Drv(m, r, s);
        d2 = new Drv(m, r, s);
        hon = new Drv(m, r, s);
        d1.setOther(d2);
        d2.setOther(d1);
        Drv[3] memory all = [d1, d2, hon];
        for (uint256 i = 0; i < 3; i++) {
            r.give(address(all[i]), FUND);
            s.mint(address(all[i]), FUND);
            vm.deal(address(all[i]), FUND);
        }
        m.initialize(PoolKey(Currency.wrap(address(0)), Currency.wrap(address(s)), 3000, 60, IHooks(address(0))), 79228162514264337593543950336);
        require(hon.go(30), "honest setup");
    }

    function _isFall(uint256 sym) internal pure returns (bool) {
        return sym == 1 || sym == 3 || sym == 15;
    }

    /// one top-level call. attacked = false replays only the network events and the honest calls.
    function _step(uint256 sym, bool attacked) internal returns (uint256 flags) {
        if (sym == 0) r.moveIndex(11000);
        else if (sym == 1) r.moveIndex(9000);
        else if (sym == 2) r.bump(address(m), 1 ether);
        else if (sym == 3) r.cut(address(m), 0.5 ether);
        else if (sym >= 20) {
            bool synced = uint256(m.exttload(CUR_SLOT)) != 0;
            bool ok = hon.go(uint8(sym));
            if (!ok && (sym == 20 || sym == 21)) flags |= 8;
            if (!ok && sym == 22) {
                flags |= 16;
                if (!synced) flags |= 32;
            }
        } else if (!attacked) {
            // the control keeps the event an attacker call carries
            if (sym == 13 || sym == 14) r.moveIndex(11000);
            else if (sym == 15) r.moveIndex(9000);
        } else if (sym == 4) {
            d1.syncOnly(address(r));
        } else if (sym == 5) {
            d1.syncOnly(address(s));
        } else if (sym == 6) {
            d1.syncOnly(address(0));
        } else if (sym == 7) {
            d1.go(0);
        } else if (sym == 8) {
            d1.go(1);
        } else if (sym == 9) {
            if (d1.go(2)) flags |= 2;
        } else if (sym == 10) {
            if (d1.go(3)) flags |= 2;
        } else if (sym == 11) {
            d1.go(4);
        } else if (sym == 12) {
            d1.go(5);
        } else if (sym == 13) {
            if (!d1.go(6)) r.moveIndex(11000); // the event happens whether or not the attacker's call went through
        } else if (sym == 14) {
            if (!d1.go(7)) r.moveIndex(11000);
        } else if (sym == 15) {
            if (!d1.go(8)) r.moveIndex(9000);
        } else if (sym == 16) {
            if (d1.guarded()) flags |= 1;
        } else if (sym == 17) {
            if (d1.go(9)) flags |= 2;
        } else if (sym == 18) {
            d2.go(0);
        } else if (sym == 19) {
            d2.syncOnly(address(r));
        }
        if (uint256(m.exttload(LOCK_SLOT)) != 0 || uint256(m.exttload(COUNT_SLOT)) != 0) flags |= 4;
    }

    function _held(Drv d) internal view returns (uint256 hr, uint256 hs, uint256 hn) {
        hr = r.balanceOf(address(d)) + m.balanceOf(address(d), uint160(address(r)));
        hs = s.balanceOf(address(d)) + m.balanceOf(address(d), uint160(address(s)));
        hn = address(d).balance + m.balanceOf(address(d), 0);
    }

    function one(uint256[] calldata seq, bool attacked) external returns (Out memory o) {
        uint256 snap = vm.snapshotState();
        for (uint256 i = 0; i < seq.length; i++) {
            o.flags |= _step(seq[i], attacked);
        }
        m.sync(Currency.wrap(address(0)));
        o.sExit = hon.go(31);
        hon.go(32);
        o.honS = s.balanceOf(address(hon));
        o.honNat = address(hon).balance;
        o.honR = r.balanceOf(address(hon));
        o.honRUnpaid = m.balanceOf(address(hon), uint160(address(r)));
        (uint256 r1, uint256 s1, uint256 n1) = _held(d1);
        (uint256 r2, uint256 s2, uint256 n2) = _held(d2);
        o.attR = r1 + r2;
        o.attS = s1 + s2;
        o.attNat = n1 + n2;
        o.pmR = r.balanceOf(address(m));
        vm.revertToStateAndDelete(snap);
    }

    struct Stat {
        uint256 total;
        uint256 withFall;
        uint256 bad; // an invariant that must hold in every ordering failed
        uint256 firstBad;
        uint256 nativeDepositBlocked;
        uint256 riseGainOrderings; // no fall in the ordering, attackers above the control in R
        uint256 maxRiseGain;
        uint256 overSurplus; // no fall, attackers' R gain above the control's PoolManager surplus plus 10 wei
        uint256 honRShortNoFall; // no fall, honest R out below the control by more than 10 wei
        uint256 fallGainOrderings; // a fall in the ordering, attackers above the control in R
        uint256 maxFallGain;
        uint256 fallHonestWorse; // a fall in the ordering, honest R out below the control by more than 10 wei
        uint256 maxFallHonestLoss;
    }

    function test_enum() public {
        uint256 len = vm.envOr("ENUM_LEN", uint256(3));
        int256 prefix = vm.envOr("ENUM_PREFIX", int256(-1));
        uint256 free = prefix >= int256(NSYM) ? len - 2 : (prefix >= 0 ? len - 1 : len);
        uint256 n = NSYM ** free;
        Stat memory st;
        for (uint256 i = 0; i < n; i++) {
            uint256[] memory seq = new uint256[](len);
            uint256 v = i;
            bool fall = false;
            for (uint256 j = 0; j < len; j++) {
                if (j == 0 && prefix >= 0) {
                    seq[j] = uint256(prefix) % NSYM;
                } else if (j == 1 && prefix >= int256(NSYM)) {
                    seq[j] = uint256(prefix) / NSYM - 1;
                } else {
                    seq[j] = v % NSYM;
                    v /= NSYM;
                }
                if (_isFall(seq[j])) fall = true;
            }
            Out memory c = this.one(seq, false);
            Out memory a = this.one(seq, true);
            st.total++;
            if (fall) st.withFall++;
            bool bad = (a.flags & 7) != 0 // guarded call, unpaid take, lock or delta count
                || ((a.flags & 8) != 0 && (c.flags & 8) == 0) // an honest S call reverted only in the attacked world
                || (a.flags & 32) != 0 // native deposit reverted with nothing synced
                || a.attS > 2 * FUND || a.attNat > 2 * FUND || !a.sExit || a.honS != c.honS || a.honNat != c.honNat;
            if (bad) {
                if (st.bad == 0) st.firstBad = i;
                st.bad++;
            }
            if ((a.flags & 16) != 0) st.nativeDepositBlocked++;
            uint256 gain = a.attR > c.attR ? a.attR - c.attR : 0;
            uint256 honLoss = c.honR > a.honR ? c.honR - a.honR : 0;
            if (!fall) {
                if (gain > 0) {
                    st.riseGainOrderings++;
                    if (gain > st.maxRiseGain) st.maxRiseGain = gain;
                }
                if (gain > c.pmR + 10) st.overSurplus++;
                if (honLoss > 10) st.honRShortNoFall++;
            } else {
                if (gain > 0) {
                    st.fallGainOrderings++;
                    if (gain > st.maxFallGain) st.maxFallGain = gain;
                }
                if (honLoss > 10) {
                    st.fallHonestWorse++;
                    if (honLoss > st.maxFallHonestLoss) st.maxFallHonestLoss = honLoss;
                }
            }
        }
        emit log_named_uint("sequence length", len);
        emit log_named_int("fixed first symbol (-1 = none)", prefix);
        emit log_named_uint("orderings run, each in a control world and an attacked world", st.total);
        emit log_named_uint("orderings that hold a fall", st.withFall);
        emit log_named_uint("orderings where an invariant failed", st.bad);
        emit log_named_uint("index of the first such ordering", st.firstBad);
        emit log_named_uint("orderings where an honest native deposit reverted while another currency was synced", st.nativeDepositBlocked);
        emit log_named_uint("no fall: orderings where the attackers hold more R than in the control", st.riseGainOrderings);
        emit log_named_decimal_uint("no fall: largest such gain in R", st.maxRiseGain, 18);
        emit log_named_uint("no fall: orderings where that gain is above the surplus the control PoolManager kept", st.overSurplus);
        emit log_named_uint("no fall: orderings where the honest user got less R out than in the control", st.honRShortNoFall);
        emit log_named_uint("fall: orderings where the attackers hold more R than in the control", st.fallGainOrderings);
        emit log_named_decimal_uint("fall: largest such gain in R", st.maxFallGain, 18);
        emit log_named_uint("fall: orderings where the honest user got less R out than in the control", st.fallHonestWorse);
        emit log_named_decimal_uint("fall: largest such honest shortfall in R", st.maxFallHonestLoss, 18);
        assertEq(st.bad, 0, "an invariant failed");
        assertEq(st.overSurplus, 0, "a gain above the rise");
        assertEq(st.honRShortNoFall, 0, "honest R short with no fall");
    }

    /// third look, same driver: random orderings of 12 top-level calls. Run with FOUNDRY_FUZZ_RUNS set, without --isolate.
    function testFuzz_long(uint256 seed) public {
        uint256[] memory seq = new uint256[](12);
        bool fall = false;
        for (uint256 j = 0; j < 12; j++) {
            seq[j] = uint256(keccak256(abi.encode(seed, j))) % NSYM;
            if (_isFall(seq[j])) fall = true;
        }
        Out memory c = this.one(seq, false);
        Out memory a = this.one(seq, true);
        assertEq(a.flags & 7, 0, "guarded call, unpaid take, lock or delta count");
        assertTrue((a.flags & 8) == 0 || (c.flags & 8) != 0, "an honest S call reverted only in the attacked world");
        assertEq(a.flags & 32, 0, "native deposit reverted with nothing synced");
        assertLe(a.attS, 2 * FUND, "attackers S");
        assertLe(a.attNat, 2 * FUND, "attackers native");
        assertTrue(a.sExit, "honest S and native exit");
        assertEq(a.honS, c.honS, "honest S against control");
        assertEq(a.honNat, c.honNat, "honest native against control");
        if (!fall) {
            uint256 gain = a.attR > c.attR ? a.attR - c.attR : 0;
            assertLe(gain, c.pmR + 40, "attackers R gain above the surplus the control PoolManager kept");
            assertGe(a.honR + 40, c.honR, "honest R short with no fall");
        }
    }
}
