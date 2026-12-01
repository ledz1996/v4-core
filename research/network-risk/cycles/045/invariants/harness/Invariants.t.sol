// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {StdInvariant} from "forge-std/StdInvariant.sol";
import {PoolManager} from "src/PoolManager.sol";
import {IPoolManager} from "src/interfaces/IPoolManager.sol";
import {IHooks} from "src/interfaces/IHooks.sol";
import {PoolKey} from "src/types/PoolKey.sol";
import {Currency} from "src/types/Currency.sol";
import {TickMath} from "src/libraries/TickMath.sol";
import {StateLibrary} from "src/libraries/StateLibrary.sol";
import {TransientStateLibrary} from "src/libraries/TransientStateLibrary.sol";
import {Registry, Engine, Honest, Op, Pos} from "./InvCore.sol";
import {HToken, AToken, NativeFace, GasEater, Reverter} from "./InvTokens.sol";

contract Handler is Test {
    using StateLibrary for IPoolManager;
    using TransientStateLibrary for IPoolManager;

    Registry public R;
    IPoolManager public pm;
    Engine public atk;
    Honest public lp;
    Honest public sw;
    Honest public ch;
    address public eoa;
    bool public pfee;
    address public treasury = address(0x7EA5);
    mapping(bytes4 => uint256) public honestFailSel;
    bytes4[] public failSels;

    constructor(Registry r, Engine a, Honest l, Honest s, Honest c, address e, bool p) {
        R = r;
        pm = r.pm();
        atk = a;
        lp = l;
        sw = s;
        ch = c;
        eoa = e;
        pfee = p;
    }

    function _repair() internal {
        address f = R.face();
        if (f != address(0)) NativeFace(payable(f)).repair();
    }

    function _after() internal {
        _repair();
        R.noteCall();
    }

    // ------------------------------------------------------------ honest actors
    function _honest(Honest h, Honest.Act memory a, bool withdrawal) internal {
        (bool ok, bytes memory err) = h.act(a);
        if (!ok) {
            bytes4 sel = err.length >= 4 ? bytes4(err) : bytes4(0);
            if (honestFailSel[sel] == 0) failSels.push(sel);
            honestFailSel[sel]++;
            if (!withdrawal && sel == IPoolManager.NonzeroNativeValue.selector) R.flagDepositDoS();
            else if (withdrawal || _bad(sel)) R.flagBadRevert(err);
        }
    }

    function _bad(bytes4 sel) internal pure returns (bool) {
        return sel == IPoolManager.ManagerLocked.selector || sel == IPoolManager.AlreadyUnlocked.selector
            || sel == IPoolManager.CurrencyNotSettled.selector || sel == IPoolManager.NonzeroNativeValue.selector;
    }

    function _range(uint8 pool, uint8 r) internal view returns (int24, int24) {
        int24 ts = R.key(pool).tickSpacing;
        r = r % 5;
        if (r == 0) return (TickMath.minUsableTick(ts), TickMath.maxUsableTick(ts));
        if (r == 1) return (-10 * ts, 10 * ts);
        if (r == 2) return (ts, 20 * ts);
        if (r == 3) return (-20 * ts, -ts);
        return (-ts, ts);
    }

    function honestAdd(uint8 pool, uint8 r, uint256 liq) public {
        pool = pool % 2;
        (int24 tl, int24 tu) = _range(pool, r);
        Honest.Act memory a;
        a.kind = 0;
        a.pool = pool;
        a.tl = tl;
        a.tu = tu;
        a.liq = int256(_bound(liq, 1, 1e21));
        _honest(lp, a, false);
        _after();
    }

    function honestRemove(uint8 pool, uint8 r, uint256 frac) public {
        pool = pool % 2;
        (int24 tl, int24 tu) = _range(pool, r);
        (uint128 L,,) = pm.getPositionInfo(R.key(pool).toId(), address(lp), tl, tu, bytes32(0));
        if (L == 0) return;
        Honest.Act memory a;
        a.kind = 0;
        a.pool = pool;
        a.tl = tl;
        a.tu = tu;
        a.liq = -int256(_bound(frac, 1, L));
        _honest(lp, a, true);
        _after();
    }

    function honestSwap(uint8 pool, bool zf1, bool exactIn, uint256 amt) public {
        pool = pool % 2;
        Honest.Act memory a;
        a.kind = 1;
        a.pool = pool;
        a.zf1 = zf1;
        uint256 m = _bound(amt, 1, 1e20);
        a.amount = exactIn ? -int256(m) : int256(m);
        a.limit = zf1 ? TickMath.MIN_SQRT_PRICE + 1 : TickMath.MAX_SQRT_PRICE - 1;
        _honest(sw, a, false);
        _after();
    }

    function honestDeposit(uint8 c, uint256 amt) public {
        PoolKey memory k = R.key(1);
        address cur = c % 2 == 0 ? Currency.unwrap(k.currency0) : Currency.unwrap(k.currency1);
        Honest.Act memory a;
        a.kind = 2;
        a.cur = cur;
        a.camt = _bound(amt, 1, 1e22);
        _honest(ch, a, false);
        _after();
    }

    function honestWithdraw(uint8 c, uint256 amt) public {
        PoolKey memory k = R.key(1);
        address cur = c % 2 == 0 ? Currency.unwrap(k.currency0) : Currency.unwrap(k.currency1);
        uint256 b = pm.balanceOf(address(ch), uint256(uint160(cur)));
        if (b == 0) return;
        Honest.Act memory a;
        a.kind = 3;
        a.cur = cur;
        a.camt = _bound(amt, 1, b);
        _honest(ch, a, true);
        _after();
    }

    // ------------------------------------------------------------ attacker
    uint256 public unlockOk;
    uint256 public unlockFail;

    function _unlock(Op[] memory ops) internal {
        if (atk.startUnlock(ops)) unlockOk++;
        else unlockFail++;
        _repair();
    }

    function attack(Op[] calldata ops) public {
        _unlock(ops);
        _after();
    }

    function attackOne(Op calldata op) public {
        Op[] memory ops = new Op[](1);
        ops[0] = op;
        _unlock(ops);
        _after();
    }

    function attackTwo(Op calldata op1, Op calldata op2) public {
        Op[] memory ops = new Op[](2);
        ops[0] = op1;
        ops[1] = op2;
        _unlock(ops);
        _after();
    }

    /// direct PoolManager calls outside any unlock (sync, settle, collect, initialize, ...)
    function attackDirect(Op calldata op) public {
        atk.direct(op);
        _after();
    }

    /// shared-transaction model: attacker operations, possibly leaving synced state, then an honest operation
    function bundle(Op[] calldata ops, Op calldata tail, uint8 honestKind, uint256 seed) public {
        _unlock(ops);
        atk.direct(tail);
        _repair();
        uint8 hk = honestKind % 5;
        if (hk == 0) honestSwap(uint8(seed), seed % 3 == 0, seed % 5 < 3, seed >> 8);
        else if (hk == 1) honestAdd(uint8(seed), uint8(seed >> 8), seed >> 16);
        else if (hk == 2) honestRemove(uint8(seed), uint8(seed >> 8), seed >> 16);
        else if (hk == 3) honestDeposit(uint8(seed), seed >> 8);
        else honestWithdraw(uint8(seed), seed >> 8);
        _after();
    }

    /// shared-transaction model: several user operations (attacker and honest, interleaved) in ONE call,
    /// so all of them share the transaction's transient storage (as in a bundle / batched transaction type)
    function sharedTx(Op[] calldata ops) public {
        uint256 n = ops.length > 8 ? 8 : ops.length;
        for (uint256 q = 0; q < n; q++) {
            Op memory op = ops[q];
            uint256 who = (op.kind / 24) % 5;
            if (who == 0) {
                Op[] memory one = new Op[](1);
                one[0] = op;
                _unlock(one);
            } else if (who == 1) {
                atk.direct(op);
                _repair();
            } else if (who == 2) {
                uint8 hk = op.i % 5;
                uint256 seed = op.x;
                if (hk == 0) honestSwap(uint8(seed), seed % 3 == 0, seed % 5 < 3, seed >> 8);
                else if (hk == 1) honestAdd(uint8(seed), uint8(seed >> 8), seed >> 16);
                else if (hk == 2) honestRemove(uint8(seed), uint8(seed >> 8), seed >> 16);
                else if (hk == 3) honestDeposit(uint8(seed), seed >> 8);
                else honestWithdraw(uint8(seed), seed >> 8);
            } else if (who == 3 && eoa != address(0)) {
                vm.prank(eoa, eoa);
                Engine(payable(eoa)).direct(op);
                _repair();
            } else {
                Op[] memory two = new Op[](2);
                two[0] = op;
                two[1] = ops[(q + 1) % ops.length];
                _unlock(two);
            }
        }
        _after();
    }

    /// 7702-style account: an address with code that also originates transactions itself
    function eoaUnlock(Op[] calldata ops) public {
        if (eoa == address(0)) return;
        vm.prank(eoa, eoa);
        Engine(payable(eoa)).startUnlock(ops);
        _after();
    }

    function eoaDirect(Op calldata op) public {
        if (eoa == address(0)) return;
        vm.prank(eoa, eoa);
        Engine(payable(eoa)).direct(op);
        _after();
    }

    // ------------------------------------------------------------ owner configuration (legitimate)
    function ownerProtocolFee(uint8 pool, uint16 f0, uint16 f1) public {
        if (!pfee) return;
        uint24 fee = uint24(f0 % 1001) | (uint24(f1 % 1001) << 12);
        pm.setProtocolFee(R.key(pool % 2), fee);
        _after();
    }

    function ownerCollect(uint8 c) public {
        if (!pfee) return;
        PoolKey memory k = R.key(c % 2);
        Currency cur = c % 4 < 2 ? k.currency0 : k.currency1;
        try pm.collectProtocolFees(treasury, cur, 0) {} catch {}
        _after();
    }

    function nFailSels() external view returns (uint256) {
        return failSels.length;
    }
}

contract InvariantsTest is Test {
    using StateLibrary for IPoolManager;
    using TransientStateLibrary for IPoolManager;

    uint160 constant SQ1 = 1 << 96;
    uint24 constant DYN = 0x800000;

    IPoolManager pm;
    Registry R;
    Handler H;
    Engine atk;
    Honest lp;
    Honest sw;
    Honest ch;
    HToken T0;
    HToken T1;
    AToken A0;
    AToken A1;
    address eoa;
    uint256 model;
    address[3] honestCurs;
    mapping(address => uint256) startHold;
    address[] allAddrs;
    uint256 public seedFailures; // nonzero only under a planted fault

    function _sort(address a, address b) internal pure returns (Currency, Currency) {
        return a < b ? (Currency.wrap(a), Currency.wrap(b)) : (Currency.wrap(b), Currency.wrap(a));
    }

    function _key(address a, address b, uint24 fee, int24 ts, address hk) internal pure returns (PoolKey memory k) {
        (Currency c0, Currency c1) = _sort(a, b);
        k = PoolKey(c0, c1, fee, ts, IHooks(hk));
    }

    function _fund(address who, uint256 amt) internal {
        T0.mint(who, amt);
        T1.mint(who, amt);
        vm.deal(who, amt);
    }

    function _hookAt(Engine impl, uint160 flags, uint160 salt) internal returns (address h) {
        h = address(uint160(0x4444) << 144 | (salt << 14) | flags);
        vm.etch(h, address(impl).code);
        _fund(h, 1e24);
    }

    function _addAddr(address a, bool attackerSide) internal {
        R.addAddr(a);
        R.addClaimHolder(a);
        allAddrs.push(a);
        if (attackerSide) R.addAttackerSide(a);
    }

    function _init(PoolKey memory k) internal {
        R.addKey(k);
        try pm.initialize(k, SQ1) {} catch {}
    }

    function setUp() public {
        model = vm.envOr("MODEL", uint256(0));
        bool pfee = vm.envOr("PFEE", uint256(0)) == 1;
        pm = IPoolManager(address(new PoolManager(address(this))));
        R = new Registry();
        R.init(pm);
        HToken ta = new HToken("TA");
        HToken tb = new HToken("TB");
        (T0, T1) = address(ta) < address(tb) ? (ta, tb) : (tb, ta);
        A0 = new AToken(0);
        A1 = new AToken(0);
        R.setAttackerToken(address(A0));
        R.setAttackerToken(address(A1));
        honestCurs = [address(0), address(T0), address(T1)];

        // honest pools: index 0 and 1
        PoolKey memory K0 = _key(address(T0), address(T1), 3000, 60, address(0));
        PoolKey memory K1 = _key(address(0), address(T0), 500, 10, address(0));
        _init(K0);
        _init(K1);

        lp = new Honest(R);
        sw = new Honest(R);
        ch = new Honest(R);
        _fund(address(lp), 1e30);
        _fund(address(sw), 1e30);
        _fund(address(ch), 1e30);

        atk = new Engine(R);
        _fund(address(atk), 1e25);
        Engine impl = new Engine(R);
        address HA = _hookAt(impl, 0x3FFF, 1);
        address HB = _hookAt(impl, 0x5CF, 2);
        address HC = _hookAt(impl, 0, 3);
        R.addHook(HA);
        R.addHook(HB);
        R.addHook(HC);

        R.addCur(Currency.wrap(address(0)));
        R.addCur(Currency.wrap(address(T0)));
        R.addCur(Currency.wrap(address(T1)));
        R.addCur(Currency.wrap(address(A0)));
        R.addCur(Currency.wrap(address(A1)));

        // attacker pools
        _init(_key(address(A0), address(A1), 3000, 60, address(0)));
        _init(_key(address(A0), address(A1), DYN, 60, HB));
        _init(_key(address(A0), address(A1), 3000, 1, HA));
        _init(_key(address(T0), address(A0), 3000, 60, HA));
        _init(_key(address(0), address(A0), 3000, 60, HB));
        _init(_key(address(A0), address(A1), DYN, 60, HC));
        _init(_key(address(T0), address(T1), 3000, 60, HA));
        _init(_key(address(0), address(T0), DYN, 10, HB));
        _init(_key(address(A0), address(A1), 3000, 32767, address(0)));
        R.addKey(_key(address(T1), address(A1), DYN, 60, HA)); // left uninitialised

        _addAddr(address(atk), true);
        _addAddr(HA, true);
        _addAddr(HB, true);
        _addAddr(HC, true);
        _addAddr(address(lp), false);
        _addAddr(address(sw), false);
        _addAddr(address(ch), false);

        // ---------------------------------------------------------------- environment models
        if (model >= 1 && model <= 4) {
            NativeFace F = new NativeFace(uint8(model), address(pm));
            vm.deal(address(F), F.RESERVE());
            R.addCur(Currency.wrap(address(F)));
            R.setFace(address(F), model == 4 ? 0 : (model == 2 ? 1e12 : 1));
            _init(_key(address(F), address(A0), 3000, 60, address(0)));
            _init(_key(address(0), address(F), 3000, 60, address(0)));
            _init(_key(address(F), address(A1), 3000, 60, HB));
            _init(_key(address(F), address(T0), 3000, 60, address(0)));
        } else if (model == 5) {
            AToken w1 = new AToken(1);
            AToken w2 = new AToken(2);
            AToken w3 = new AToken(3);
            address[6] memory ws = [address(w1), address(w2), address(w3), address(0x04), address(0x02), address(0xDEaD0000000000000000000000000000000000aA)];
            for (uint256 q = 0; q < 6; q++) {
                if (q < 3) R.setAttackerToken(ws[q]);
                R.addCur(Currency.wrap(ws[q]));
                _init(_key(ws[q], address(A0), 3000, 60, address(0)));
                _init(_key(ws[q], address(0), 3000, 60, address(0)));
            }
        } else if (model == 6) {
            // EOA with code at an address with hook flags: search a private key whose address has low 14 bits == 0x0C0 | 0x30
            uint160 want = 0x00F0; // beforeSwap|afterSwap|beforeDonate|afterDonate
            uint256 pk = 1;
            while ((uint160(vm.addr(pk)) & 0x3FFF) != want) pk++;
            eoa = vm.addr(pk);
            vm.etch(eoa, address(impl).code);
            _fund(eoa, 1e24);
            R.addHook(eoa);
            _addAddr(eoa, true);
            _init(_key(address(A0), address(A1), 3000, 60, eoa));
            _init(_key(address(T0), address(A0), 3000, 60, eoa));
            // precompile-addressed hooks: 0x10 (afterDonate flag), 0x100 (afterRemoveLiquidity flag: P256VERIFY on many L2s)
            _init(_key(address(A0), address(A1), 3000, 60, address(0x10)));
            _init(_key(address(A0), address(A1), 3000, 60, address(0x100)));
            _init(_key(address(0), address(A0), 3000, 60, address(0x100)));
            R.addHook(address(0x100));
        } else if (model == 7) {
            GasEater ge = new GasEater();
            Reverter rv = new Reverter();
            Engine re = new Engine(R);
            _fund(address(re), 1e24);
            _addAddr(address(ge), true);
            _addAddr(address(rv), true);
            _addAddr(address(re), true);
            R.addHook(address(re));
        }

        // honest seed state (NOSEED=1 starts empty so that every state change is made by the fuzzed campaign)
        bool noseed = vm.envOr("NOSEED", uint256(0)) == 1;
        for (uint8 p = 0; p < 2 && !noseed; p++) {
            PoolKey memory k = R.key(p);
            int24 ts = k.tickSpacing;
            _seed(p, TickMath.minUsableTick(ts), TickMath.maxUsableTick(ts), 1e22);
            _seed(p, -10 * ts, 10 * ts, 1e21);
            _seed(p, ts, 20 * ts, 1e20);
        }
        if (!noseed) {
            _seedClaims(address(0), 1e21);
            _seedClaims(address(T0), 1e21);
        }
        // start holdings for invariant 1 (before the attacker seeds its own pools)
        for (uint256 c = 0; c < 3; c++) {
            startHold[honestCurs[c]] = _attackerHolding(honestCurs[c]);
        }
        // attacker liquidity in its own pools so swaps there do something
        Op memory op;
        Op[] memory ops = new Op[](1);
        uint256 nk = R.nKeys();
        for (uint256 q = 2; q < nk && !noseed; q++) {
            op.kind = 2;
            op.i = uint8(q);
            op.j = 0;
            op.k = 2; // full range
            op.x = 256000000000000000002; // liq selector 2, about 1e18
            ops[0] = op;
            atk.startUnlock(ops);
        }

        H = new Handler(R, atk, lp, sw, ch, eoa, pfee);
        if (pfee) {
            pm.setProtocolFeeController(address(H));
            vm.startPrank(address(H));
            pm.setProtocolFee(R.key(0), 1000 | (1000 << 12));
            pm.setProtocolFee(R.key(1), 500 | (250 << 12));
            vm.stopPrank();
        }
        _addAddr(address(H), false);
        _addAddr(H.treasury(), false);

        targetContract(address(H));
        bytes4[] memory sels = new bytes4[](15);
        sels[14] = Handler.sharedTx.selector;
        sels[0] = Handler.honestAdd.selector;
        sels[1] = Handler.honestRemove.selector;
        sels[2] = Handler.honestSwap.selector;
        sels[3] = Handler.honestDeposit.selector;
        sels[4] = Handler.honestWithdraw.selector;
        sels[5] = Handler.attack.selector;
        sels[6] = Handler.attackOne.selector;
        sels[7] = Handler.attackTwo.selector;
        sels[8] = Handler.attackDirect.selector;
        sels[9] = Handler.bundle.selector;
        sels[10] = Handler.eoaUnlock.selector;
        sels[11] = Handler.eoaDirect.selector;
        sels[12] = Handler.ownerProtocolFee.selector;
        sels[13] = Handler.ownerCollect.selector;
        targetSelector(FuzzSelector(address(H), sels));
    }

    function _seed(uint8 p, int24 tl, int24 tu, int256 liq) internal {
        Honest.Act memory a;
        a.kind = 0;
        a.pool = p;
        a.tl = tl;
        a.tu = tu;
        a.liq = liq;
        (bool ok,) = lp.act(a);
        if (!ok) seedFailures++;
    }

    function _seedClaims(address c, uint256 amt) internal {
        Honest.Act memory a;
        a.kind = 2;
        a.cur = c;
        a.camt = amt;
        (bool ok,) = ch.act(a);
        if (!ok) seedFailures++;
    }

    // ------------------------------------------------------------------ measurement
    function _bal(address c, address who) internal view returns (uint256) {
        if (c == address(0)) return who.balance;
        return HToken(c).balanceOf(who);
    }

    function _attackerHolding(address c) internal view returns (uint256 s) {
        uint256 n = R.nAttackerSide();
        address f = R.face();
        uint256 sc = R.faceScale();
        for (uint256 q = 0; q < n; q++) {
            address a = R.attackerSide(q);
            s += _bal(c, a) + pm.balanceOf(a, uint256(uint160(c)));
            if (c == address(0) && f != address(0) && sc != 0) s += pm.balanceOf(a, uint256(uint160(f))) * sc;
        }
    }

    function _claimsSupply(address c) internal view returns (uint256 s) {
        uint256 n = R.nClaimHolders();
        for (uint256 q = 0; q < n; q++) {
            s += pm.balanceOf(R.claimHolders(q), uint256(uint160(c)));
        }
    }

    // ------------------------------------------------------------------ invariant 1
    function check1_attackerNoGain() public {
        for (uint256 c = 0; c < 3; c++) {
            address cur = honestCurs[c];
            int256 allowed = int256(startHold[cur]) + R.legit(cur);
            int256 have = int256(_attackerHolding(cur));
            if (have > allowed) {
                emit log_named_address("currency", cur);
                emit log_named_int("holding", have);
                emit log_named_int("allowed", allowed);
            }
            assertLe(have, allowed, "INV1 attacker gained");
        }
    }

    // ------------------------------------------------------------------ invariant 2
    function check2_solvency() public {
        uint256[3] memory need;
        int256[2][2] memory poolNeed;
        uint256 np = R.nPos();
        for (uint256 q = 0; q < np; q++) {
            Pos memory p = R.pos(q);
            (uint256 a0, uint256 a1, uint256 f0, uint256 f1,) = R.posValue(q);
            PoolKey memory k = R.key(p.pool);
            need[_ci(Currency.unwrap(k.currency0))] += a0 + f0;
            need[_ci(Currency.unwrap(k.currency1))] += a1 + f1;
            poolNeed[p.pool][0] += int256(a0 + f0);
            poolNeed[p.pool][1] += int256(a1 + f1);
        }
        for (uint256 c = 0; c < 3; c++) {
            address cur = honestCurs[c];
            uint256 claims = _claimsSupply(cur);
            if (cur == address(0) && R.face() != address(0) && R.faceScale() != 0) {
                claims += _claimsSupply(R.face()) * R.faceScale();
            }
            uint256 rhs = need[c] + claims + pm.protocolFeesAccrued(Currency.wrap(cur));
            uint256 lhs = _bal(cur, address(pm));
            if (lhs < rhs) {
                emit log_named_address("currency", cur);
                emit log_named_uint("pm balance", lhs);
                emit log_named_uint("positions", need[c]);
                emit log_named_uint("claims", claims);
                emit log_named_uint("protocol fees", pm.protocolFeesAccrued(Currency.wrap(cur)));
            }
            assertGe(lhs, rhs, "INV2 manager insolvent");
        }
        for (uint256 p = 0; p < 2; p++) {
            for (uint256 s = 0; s < 2; s++) {
                if (poolNeed[p][s] > R.poolNet(p, s)) {
                    emit log_named_uint("pool", p);
                    emit log_named_uint("side", s);
                    emit log_named_int("need", poolNeed[p][s]);
                    emit log_named_int("net", R.poolNet(p, s));
                }
                assertLe(poolNeed[p][s], R.poolNet(p, s), "INV2 pool insolvent");
            }
        }
    }

    function _ci(address c) internal view returns (uint256) {
        if (c == honestCurs[0]) return 0;
        if (c == honestCurs[1]) return 1;
        return 2;
    }

    // ------------------------------------------------------------------ invariant 3
    function check3_honestCanWithdraw() public {
        assertEq(seedFailures, 0, "INV3 honest setup operation failed");
        assertEq(R.honestLoss(), 0, "INV3 honest op returned less than reference");
        if (R.honestBadRevert() != 0) emit log_bytes(R.lastBadRevert());
        assertEq(R.honestBadRevert(), 0, "INV3 honest op reverted (liveness)");
        // claims ledger
        Honest[3] memory hs = [lp, sw, ch];
        for (uint256 h = 0; h < 3; h++) {
            for (uint256 c = 0; c < 3; c++) {
                address cur = honestCurs[c];
                // gifts (claims minted or transferred to an honest actor by others) may later be burned by it
                uint256 mi = R.claimsMinted(address(hs[h]), cur);
                uint256 bu = R.claimsBurned(address(hs[h]), cur);
                uint256 exp = mi > bu ? mi - bu : 0;
                // gifts from others may only increase it
                assertGe(pm.balanceOf(address(hs[h]), uint256(uint160(cur))), exp, "INV3 claims ledger");
            }
        }
        // snapshot: everyone withdraws everything
        uint256 expLP0;
        uint256 expLP1;
        uint256 expLP2;
        {
            uint256 np = R.nPos();
            uint256[3] memory e;
            for (uint256 q = 0; q < np; q++) {
                Pos memory p = R.pos(q);
                if (p.owner != address(lp)) continue;
                (uint256 a0, uint256 a1, uint256 f0, uint256 f1,) = R.posValue(q);
                PoolKey memory k = R.key(p.pool);
                e[_ci(Currency.unwrap(k.currency0))] += a0 + f0;
                e[_ci(Currency.unwrap(k.currency1))] += a1 + f1;
            }
            (expLP0, expLP1, expLP2) = (e[0], e[1], e[2]);
        }
        uint256 snap = vm.snapshotState();
        uint256[3] memory before;
        uint256[3] memory claimsCh;
        for (uint256 c = 0; c < 3; c++) {
            before[c] = _bal(honestCurs[c], address(lp));
            claimsCh[c] = pm.balanceOf(address(ch), uint256(uint160(honestCurs[c])));
        }
        Honest.Act memory a;
        a.kind = 4;
        (bool ok1, bytes memory e1) = lp.act(a);
        if (!ok1) emit log_bytes(e1);
        assertTrue(ok1, "INV3 LP cannot withdraw");
        assertGe(_bal(honestCurs[0], address(lp)) - before[0], expLP0, "INV3 LP short c0");
        assertGe(_bal(honestCurs[1], address(lp)) - before[1], expLP1, "INV3 LP short c1");
        assertGe(_bal(honestCurs[2], address(lp)) - before[2], expLP2, "INV3 LP short c2");
        for (uint256 c = 0; c < 3; c++) {
            before[c] = _bal(honestCurs[c], address(ch));
        }
        (bool ok2, bytes memory e2) = ch.act(a);
        if (!ok2) emit log_bytes(e2);
        assertTrue(ok2, "INV3 claim holder cannot withdraw");
        for (uint256 c = 0; c < 3; c++) {
            assertEq(_bal(honestCurs[c], address(ch)) - before[c], claimsCh[c], "INV3 claims short");
        }
        assertEq(R.honestLoss(), 0, "INV3 loss in withdrawal");
        vm.revertToState(snap);
    }

    // ------------------------------------------------------------------ invariant 4
    function check4_transientClean() public view {
        if (R.transientDirty() != 0) revert(string.concat("INV4 transient state dirty at end of call: ", R.transientWhat()));
        assertFalse(pm.isUnlocked(), "INV4 lock open");
        assertEq(pm.getNonzeroDeltaCount(), 0, "INV4 nonzero delta count");
        uint256 nc = R.nCurs();
        uint256 na = allAddrs.length;
        for (uint256 q = 0; q < na; q++) {
            for (uint256 c = 0; c < nc; c++) {
                assertEq(pm.currencyDelta(allAddrs[q], R.curs(c)), 0, "INV4 dangling delta");
            }
        }
    }

    function invariant_all() public {
        check4_transientClean();
        check1_attackerNoGain();
        check2_solvency();
        check3_honestCanWithdraw();
    }

    function afterInvariant() public {
        if (vm.envOr("STATS", uint256(0)) == 0) return;
        string memory out = "";
        for (uint8 k = 0; k < 24; k++) {
            out = string.concat(out, vm.toString(k), ":", vm.toString(R.opOk(k)), "/", vm.toString(R.opFail(k)), " ");
        }
        out = string.concat(out, " unlockOk=", vm.toString(H.unlockOk()), " unlockFail=", vm.toString(H.unlockFail()));
        out = string.concat(out, " calls=", vm.toString(R.calls()), " stale=", vm.toString(R.staleSyncAfterCall()), " depositDoS=", vm.toString(R.depositDoS()));
        out = string.concat(out, " pos=", vm.toString(R.nPos()), " inexact=", vm.toString(R.honestInexact()));
        out = string.concat(out, " legitT0=", vm.toString(R.legit(address(T0))), " legitNative=", vm.toString(R.legit(address(0))));
        uint256 nf = H.nFailSels();
        for (uint256 q = 0; q < nf; q++) {
            bytes4 sel = H.failSels(q);
            out = string.concat(out, " fail:", vm.toString(abi.encodePacked(sel)), "=", vm.toString(H.honestFailSel(sel)));
        }
        revert(out);
    }

    function test_probeSetup() public view {
        assertGt(R.nPos(), 0);
    }
}
