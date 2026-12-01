// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IPoolManager} from "src/interfaces/IPoolManager.sol";
import {IHooks} from "src/interfaces/IHooks.sol";
import {IUnlockCallback} from "src/interfaces/callback/IUnlockCallback.sol";
import {PoolKey} from "src/types/PoolKey.sol";
import {PoolId} from "src/types/PoolId.sol";
import {Currency} from "src/types/Currency.sol";
import {BalanceDelta, toBalanceDelta} from "src/types/BalanceDelta.sol";
import {BeforeSwapDelta, toBeforeSwapDelta} from "src/types/BeforeSwapDelta.sol";
import {ModifyLiquidityParams, SwapParams} from "src/types/PoolOperation.sol";
import {TickMath} from "src/libraries/TickMath.sol";
import {StateLibrary} from "src/libraries/StateLibrary.sol";
import {TransientStateLibrary} from "src/libraries/TransientStateLibrary.sol";
import {Math} from "lib/openzeppelin-contracts/contracts/utils/math/Math.sol";
import {AToken, NativeFace, HToken, ITokenCallback, ForceSend, VM} from "./InvTokens.sol";

struct Op {
    uint8 kind;
    uint8 i;
    uint8 j;
    uint8 k;
    uint256 x;
    uint256 y;
}

struct Pos {
    uint8 pool; // index into registry keys (only honest pools 0,1 are tracked)
    address owner;
    int24 tl;
    int24 tu;
    bytes32 salt;
}

/// Independent reference math (OpenZeppelin mulDiv, not src/ FullMath or SqrtPriceMath).
library RefMath {
    uint256 constant Q96 = 1 << 96;

    function amount0(uint160 sa, uint160 sb, uint128 L, bool up) internal pure returns (uint256) {
        if (sa > sb) (sa, sb) = (sb, sa);
        if (L == 0 || sa == sb) return 0;
        uint256 n1 = uint256(L) << 96;
        if (up) {
            uint256 t = Math.mulDiv(n1, sb - sa, sb, Math.Rounding.Ceil);
            return t / sa + (t % sa == 0 ? 0 : 1);
        }
        return Math.mulDiv(n1, sb - sa, sb) / sa;
    }

    function amount1(uint160 sa, uint160 sb, uint128 L, bool up) internal pure returns (uint256) {
        if (sa > sb) (sa, sb) = (sb, sa);
        return Math.mulDiv(L, sb - sa, Q96, up ? Math.Rounding.Ceil : Math.Rounding.Floor);
    }

    /// value of liquidity L in [tl,tu) at price sp, tick t (mirrors the pool's own in-range test on slot0.tick)
    function value(uint160 sp, int24 t, int24 tl, int24 tu, uint128 L, bool up)
        internal
        pure
        returns (uint256 a0, uint256 a1)
    {
        uint160 sl = TickMath.getSqrtPriceAtTick(tl);
        uint160 su = TickMath.getSqrtPriceAtTick(tu);
        if (t < tl) {
            a0 = amount0(sl, su, L, up);
        } else if (t < tu) {
            a0 = amount0(sp, su, L, up);
            a1 = amount1(sl, sp, L, up);
        } else {
            a1 = amount1(sl, su, L, up);
        }
    }
}

/// Shared registry + ghost ledger. Storage written inside a reverted frame is reverted with it.
contract Registry {
    using StateLibrary for IPoolManager;

    IPoolManager public pm;
    PoolKey[] internal _keys;
    Currency[] public curs; // currencies the attacker scripts address
    address[] public addrs; // recipients / owners the attacker scripts address
    address[] public hooks; // attacker hook addresses (engines or precompile-like)
    address[] public attackerSide; // every address whose holdings count for invariant 1
    address[] public claimHolders; // every address that may hold ERC-6909 claims
    mapping(address => bool) public isAttackerToken;
    mapping(address => bool) public isFace;
    uint256 public faceScale; // wei per face unit for value counting (0 = face claims worthless)
    address public face;

    // ghost: per honest pool, per side, net amount the pool holds for LPs
    mapping(uint256 => int256[2]) internal _poolNet;
    // ghost: attacker-side legitimate net from honest-pool operations, per currency
    mapping(address => int256) public legit;
    // ghost: honest per-actor per-currency paid in / taken out, claims minted / burned
    mapping(address => mapping(address => uint256)) public paidIn;
    mapping(address => mapping(address => uint256)) public takenOut;
    mapping(address => mapping(address => uint256)) public claimsMinted;
    mapping(address => mapping(address => uint256)) public claimsBurned;
    // positions in honest pools
    Pos[] internal _pos;
    mapping(bytes32 => bool) internal _posSeen;
    // liveness / exactness flags
    uint256 public honestLoss; // honest op got less than reference (or paid more)
    uint256 public honestBadRevert; // honest op reverted with a selector that should never hit an honest user
    bytes public lastBadRevert;
    uint256 public honestInexact; // informational: honest op differs from reference in pool's favour
    uint256 public calls;
    uint256 public staleSyncAfterCall;
    mapping(uint8 => uint256) public opOk;
    mapping(uint8 => uint256) public opFail;

    function init(IPoolManager _pm) external {
        require(address(pm) == address(0));
        pm = _pm;
    }

    function addKey(PoolKey memory k) external {
        _keys.push(k);
    }

    function addCur(Currency c) external {
        curs.push(c);
    }

    function addAddr(address a) external {
        addrs.push(a);
    }

    function addHook(address a) external {
        hooks.push(a);
    }

    function addAttackerSide(address a) external {
        attackerSide.push(a);
    }

    function addClaimHolder(address a) external {
        claimHolders.push(a);
    }

    function setAttackerToken(address a) external {
        isAttackerToken[a] = true;
    }

    function setFace(address f, uint256 sc) external {
        face = f;
        isFace[f] = true;
        faceScale = sc;
    }

    function nKeys() external view returns (uint256) {
        return _keys.length;
    }

    function key(uint256 i) external view returns (PoolKey memory) {
        return _keys[i % _keys.length];
    }

    function nCurs() external view returns (uint256) {
        return curs.length;
    }

    function nAddrs() external view returns (uint256) {
        return addrs.length;
    }

    function nHooks() external view returns (uint256) {
        return hooks.length;
    }

    function nAttackerSide() external view returns (uint256) {
        return attackerSide.length;
    }

    function nClaimHolders() external view returns (uint256) {
        return claimHolders.length;
    }

    function poolNet(uint256 p, uint256 side) external view returns (int256) {
        return _poolNet[p][side];
    }

    function nPos() external view returns (uint256) {
        return _pos.length;
    }

    function pos(uint256 i) external view returns (Pos memory) {
        return _pos[i];
    }

    function honestPoolIndex(PoolKey memory k) public view returns (uint256) {
        for (uint256 p = 0; p < 2; p++) {
            PoolKey memory h = _keys[p];
            if (PoolId.unwrap(h.toId()) == PoolId.unwrap(k.toId())) return p;
        }
        return type(uint256).max;
    }

    function recordPoolOp(uint256 p, BalanceDelta d, uint256 pf0, uint256 pf1, bool attacker) external {
        _poolNet[p][0] -= int256(d.amount0()) + int256(pf0);
        _poolNet[p][1] -= int256(d.amount1()) + int256(pf1);
        if (attacker) {
            PoolKey memory k = _keys[p];
            legit[Currency.unwrap(k.currency0)] += d.amount0();
            legit[Currency.unwrap(k.currency1)] += d.amount1();
        }
    }

    function addPos(uint8 p, address owner, int24 tl, int24 tu, bytes32 salt) external {
        bytes32 h = keccak256(abi.encode(p, owner, tl, tu, salt));
        if (_posSeen[h]) return;
        _posSeen[h] = true;
        _pos.push(Pos(p, owner, tl, tu, salt));
    }

    function honestPaid(address a, address c, uint256 v) external {
        paidIn[a][c] += v;
    }

    function honestTook(address a, address c, uint256 v) external {
        takenOut[a][c] += v;
    }

    function honestMinted(address a, address c, uint256 v) external {
        claimsMinted[a][c] += v;
    }

    function honestBurned(address a, address c, uint256 v) external {
        claimsBurned[a][c] += v;
    }

    function flagLoss() external {
        honestLoss++;
    }

    function flagInexact() external {
        honestInexact++;
    }

    uint256 public depositDoS; // honest native payment refused because another operation left an ERC-20 synced (shared-tx only)

    function flagDepositDoS() external {
        depositDoS++;
    }

    function flagBadRevert(bytes memory r) external {
        honestBadRevert++;
        lastBadRevert = r;
    }

    function noteOp(uint8 kind, bool ok) external {
        if (ok) opOk[kind]++;
        else opFail[kind]++;
    }

    uint256 public transientDirty; // invariant 4 violations observed at the end of a top-level call (same tx)
    string public transientWhat;

    function noteCall() external {
        calls++;
        if (Currency.unwrap(TransientStateLibrary.getSyncedCurrency(pm)) != address(0)) staleSyncAfterCall++;
        if (TransientStateLibrary.isUnlocked(pm)) {
            transientDirty++;
            transientWhat = "lock open";
        }
        if (TransientStateLibrary.getNonzeroDeltaCount(pm) != 0) {
            transientDirty++;
            transientWhat = "nonzero delta count";
        }
        uint256 na = addrs.length;
        uint256 nc = curs.length;
        for (uint256 a = 0; a < na; a++) {
            for (uint256 c = 0; c < nc; c++) {
                if (TransientStateLibrary.currencyDelta(pm, addrs[a], curs[c]) != 0) {
                    transientDirty++;
                    transientWhat = "dangling delta";
                }
            }
        }
    }

    /// value + fees owed of a tracked position (reference math for principal, pool storage for fee growth)
    function posValue(uint256 i) public view returns (uint256 a0, uint256 a1, uint256 f0, uint256 f1, uint128 L) {
        Pos memory q = _pos[i];
        PoolId id = _keys[q.pool].toId();
        uint256 g0l;
        uint256 g1l;
        (L, g0l, g1l) = pm.getPositionInfo(id, q.owner, q.tl, q.tu, q.salt);
        if (L == 0) return (0, 0, 0, 0, 0);
        (uint160 sp, int24 t,,) = pm.getSlot0(id);
        (a0, a1) = RefMath.value(sp, t, q.tl, q.tu, L, false);
        (uint256 g0, uint256 g1) = pm.getFeeGrowthInside(id, q.tl, q.tu);
        unchecked {
            f0 = Math.mulDiv(g0 - g0l, L, 1 << 128);
            f1 = Math.mulDiv(g1 - g1l, L, 1 << 128);
        }
    }
}

/// The attacker's execution engine. Inherited by the attacker contract, its hooks, the 7702-style EOA
/// code and the re-entrant native recipient. Every call to the PoolManager is made with msg.sender = this.
contract Engine is IUnlockCallback, ITokenCallback {
    using StateLibrary for IPoolManager;
    using TransientStateLibrary for IPoolManager;

    Registry public immutable R;
    IPoolManager public immutable pm;

    // re-entry queue (one op, fired once from a hook / token / native callback)
    Op internal cbOp;
    bool internal cbArmed;
    uint256 internal depth;

    // hook configuration (only used when the engine is installed as a hook)
    int128 public hSpec;
    int128 public hUnspec;
    int128 public hAfterSwap;
    int256 public hAfterLiq;
    uint24 public hFee;

    constructor(Registry r) {
        R = r;
        pm = r.pm();
    }

    receive() external payable virtual {
        _fireCallback();
    }

    // ------------------------------------------------------------------ entry points
    function startUnlock(Op[] calldata ops) external payable returns (bool ok) {
        try pm.unlock(abi.encode(ops)) {
            ok = true;
        } catch {}
    }

    function unlockCallback(bytes calldata data) external virtual returns (bytes memory) {
        require(msg.sender == address(pm), "not pm");
        Op[] memory ops = abi.decode(data, (Op[]));
        uint256 n = ops.length > 12 ? 12 : ops.length;
        for (uint256 q = 0; q < n; q++) {
            try this.step(ops[q]) {
                R.noteOp(ops[q].kind % 24, true);
            } catch {
                R.noteOp(ops[q].kind % 24, false);
            }
        }
        // settle what can be settled, for self and for every attacker hook engine
        autoBalance();
        uint256 nh = R.nHooks();
        for (uint256 h = 0; h < nh; h++) {
            address ha = R.hooks(h);
            if (ha != address(this) && ha.code.length > 100) {
                try Engine(payable(ha)).autoBalance() {} catch {}
            }
        }
        return "";
    }

    function step(Op calldata op) external {
        require(msg.sender == address(this), "self");
        _exec(op);
    }

    function arm(Op calldata op) external {
        cbOp = op;
        cbArmed = true;
    }

    function configure(uint256 x, uint256 y, uint8 k) external {
        hSpec = int128(int256(x % 2e18) - 1e18);
        hUnspec = int128(int256((x >> 64) % 2e18) - 1e18);
        hAfterSwap = int128(int256(y % 2e18) - 1e18);
        hAfterLiq = BalanceDelta.unwrap(
            toBalanceDelta(int128(int256((y >> 64) % 2e18) - 1e18), int128(int256((y >> 128) % 2e18) - 1e18))
        );
        if (k % 4 == 0) {
            hSpec = 0;
            hUnspec = 0;
        }
        if (k % 4 == 1) hAfterSwap = 0;
        if (k % 8 < 3) hAfterLiq = 0;
        hFee = uint24(k % 3 == 0 ? 0 : (k % 3 == 1 ? (0x400000 | ((x >> 200) % 1_000_001)) : ((x >> 200) % 0x800000)));
    }

    /// native-face model: the face asks the payer to send native with a real call
    function facePay(uint256 w) external {
        require(msg.sender == R.face(), "face");
        (bool ok,) = msg.sender.call{value: w}("");
        require(ok);
    }

    function onTokenTransfer(address, address, uint256) external {
        _fireCallback();
    }

    function _fireCallback() internal {
        if (cbArmed && depth < 2) {
            cbArmed = false;
            depth++;
            try this.step(cbOp) {} catch {}
            depth--;
        }
    }

    // ------------------------------------------------------------------ helpers
    function _key(uint8 i) internal view returns (PoolKey memory) {
        return R.key(i);
    }

    function _cur(uint8 i) internal view returns (Currency) {
        return R.curs(i % R.nCurs());
    }

    function _who(uint8 j) internal view returns (address) {
        return R.addrs(j % R.nAddrs());
    }

    function _amt(uint256 x) internal view returns (uint256) {
        uint256 v = x >> 8;
        uint256 s = x % 11;
        if (s == 0) return v % 1000;
        if (s == 1) return v % 1e15;
        if (s == 2) return v % 1e18;
        if (s == 3) return v % 1e21;
        if (s == 4) return uint256(uint128(type(int128).max));
        if (s == 5) return 1 << 127;
        if (s == 6) return (1 << 128) + (v % 1000);
        if (s == 7) return type(uint256).max;
        if (s == 8) return v % 1e24;
        if (s == 9) return address(this).balance / ((v % 4) + 1);
        return v;
    }

    function _liq(uint256 x) internal pure returns (uint256) {
        uint256 v = x >> 8;
        uint256 s = x % 6;
        if (s == 0) return v % 1e6 + 1;
        if (s == 1) return v % 1e15 + 1;
        if (s == 2) return v % 1e20 + 1;
        if (s == 3) return uint256(uint128(type(int128).max));
        if (s == 4) return 11505743598341114571880798222544994; // maxLiquidityPerTick(60)
        return v % 1e24 + 1;
    }

    function _ticks(PoolKey memory key, uint8 k, uint256 y) internal pure returns (int24 tl, int24 tu) {
        int24 ts = key.tickSpacing;
        int24 mn = TickMath.minUsableTick(ts);
        int24 mx = TickMath.maxUsableTick(ts);
        uint8 s = k % 9;
        if (s == 0) return (-ts, ts);
        if (s == 1) return (-10 * ts, 10 * ts);
        if (s == 2) return (mn, mx);
        if (s == 3) return (ts, 5 * ts);
        if (s == 4) return (-5 * ts, -ts);
        if (s == 5) return (mn, mn + ts);
        if (s == 6) return (mx - ts, mx);
        if (s == 7) {
            int256 a = (int256(y % 2001) - 1000) * ts;
            int256 b = a + int256(1 + (y >> 16) % 50) * ts;
            if (a < mn) a = mn;
            if (b > mx) b = mx;
            return (int24(a), int24(b));
        }
        // misaligned / out of bounds
        return (int24(int256(y % 3)) - 1 + (-ts), TickMath.MAX_TICK + int24(int256(y % 2)));
    }

    function _limit(PoolKey memory key, bool zf1, uint8 k, uint256 y) internal view returns (uint160) {
        (uint160 sp, int24 t,,) = pm.getSlot0(key.toId());
        uint8 s = k % 7;
        if (s == 0) return zf1 ? TickMath.MIN_SQRT_PRICE + 1 : TickMath.MAX_SQRT_PRICE - 1;
        if (s == 1) return zf1 ? TickMath.MIN_SQRT_PRICE : TickMath.MAX_SQRT_PRICE;
        if (s == 2) return zf1 ? sp - 1 : sp + 1;
        if (s == 3) return sp;
        if (s == 4) {
            int24 tt = int24(int256(y % 1774545) - 887272);
            return TickMath.getSqrtPriceAtTick(tt);
        }
        if (s == 5) {
            int24 tt = zf1 ? t - key.tickSpacing : t + key.tickSpacing;
            if (tt < TickMath.MIN_TICK || tt > TickMath.MAX_TICK) return zf1 ? TickMath.MIN_SQRT_PRICE + 1 : TickMath.MAX_SQRT_PRICE - 1;
            return TickMath.getSqrtPriceAtTick(tt);
        }
        return uint160(y);
    }

    function _pf(PoolKey memory key) internal view returns (uint256, uint256) {
        return (pm.protocolFeesAccrued(key.currency0), pm.protocolFeesAccrued(key.currency1));
    }

    function _recordIfHonest(PoolKey memory key, BalanceDelta d, uint256 b0, uint256 b1) internal {
        uint256 p = R.honestPoolIndex(key);
        if (p == type(uint256).max) return;
        (uint256 a0, uint256 a1) = _pf(key);
        R.recordPoolOp(p, d, a0 - b0, a1 - b1, true);
    }

    function _send(Currency c, address to, uint256 a) internal {
        if (Currency.unwrap(c) == address(0)) {
            (bool ok,) = to.call{value: a}("");
            require(ok);
        } else {
            uint256 v = (Currency.unwrap(c) == R.face() && NativeFace(payable(R.face())).kind() == 3) ? a : 0;
            if (v > address(this).balance) v = address(this).balance;
            (bool ok, bytes memory r) =
                Currency.unwrap(c).call{value: v}(abi.encodeWithSelector(HToken.transfer.selector, to, a));
            require(ok && (r.length == 0 || (r.length >= 32 && abi.decode(r, (bool)))), "tx");
        }
    }

    // ------------------------------------------------------------------ the op interpreter
    function _exec(Op memory op) internal {
        uint8 kind = op.kind % 24;
        if (kind == 0) {
            pm.unlock(abi.encode(new Op[](0)));
        } else if (kind == 1) {
            PoolKey memory key = _key(op.i);
            uint256 s = op.x % 5;
            uint160 p = s == 0
                ? uint160(1 << 96)
                : s == 1
                    ? TickMath.MIN_SQRT_PRICE
                    : s == 2
                        ? TickMath.MAX_SQRT_PRICE - 1
                        : s == 3 ? TickMath.getSqrtPriceAtTick(int24(int256(op.y % 1774545) - 887272)) : uint160(op.y);
            pm.initialize(key, p);
        } else if (kind == 2) {
            PoolKey memory key = _key(op.i);
            (int24 tl, int24 tu) = _ticks(key, op.k, op.y);
            int256 L = int256(_liq(op.x));
            if (op.j % 3 == 1) L = -L;
            if (op.j % 3 == 2) L = 0;
            if (op.j % 3 == 1 && (op.x >> 128) % 2 == 0) {
                // remove exactly what we hold
                (uint128 have,,) = pm.getPositionInfo(key.toId(), address(this), tl, tu, bytes32(uint256(op.k >> 4)));
                L = -int256(uint256(have));
            }
            bytes32 salt = bytes32(uint256(op.k >> 4));
            (uint256 b0, uint256 b1) = _pf(key);
            (BalanceDelta d,) = pm.modifyLiquidity(key, ModifyLiquidityParams(tl, tu, L, salt), "");
            _recordIfHonest(key, d, b0, b1);
            uint256 p = R.honestPoolIndex(key);
            if (p != type(uint256).max) R.addPos(uint8(p), address(this), tl, tu, salt);
        } else if (kind == 3) {
            PoolKey memory key = _key(op.i);
            bool zf1 = op.j % 2 == 0;
            int256 a = int256(_amt(op.x) % (1 << 127));
            if (op.j % 4 >= 2) a = -a; // exact in
            if (a == 0) a = -1;
            uint160 lim = _limit(key, zf1, op.k, op.y);
            (uint256 b0, uint256 b1) = _pf(key);
            BalanceDelta d = pm.swap(key, SwapParams(zf1, a, lim), "");
            _recordIfHonest(key, d, b0, b1);
        } else if (kind == 4) {
            PoolKey memory key = _key(op.i);
            (uint256 b0, uint256 b1) = _pf(key);
            BalanceDelta d = pm.donate(key, _amt(op.x), op.j % 2 == 0 ? 0 : _amt(op.y), "");
            _recordIfHonest(key, d, b0, b1);
        } else if (kind == 5) {
            pm.sync(_cur(op.i));
        } else if (kind == 6) {
            Currency c = _cur(op.i);
            uint256 a = op.j % 2 == 0 ? _posDelta(c) : _amt(op.x);
            pm.take(c, op.k % 2 == 0 ? address(this) : _who(op.k), a);
        } else if (kind == 7) {
            uint256 v = op.j % 2 == 0 ? 0 : _amt(op.x);
            if (v > address(this).balance) v = address(this).balance;
            pm.settle{value: v}();
        } else if (kind == 8) {
            uint256 v = op.j % 2 == 0 ? 0 : _amt(op.x);
            if (v > address(this).balance) v = address(this).balance;
            pm.settleFor{value: v}(_who(op.k));
        } else if (kind == 9) {
            Currency c = _cur(op.i);
            pm.clear(c, op.j % 2 == 0 ? _posDelta(c) : _amt(op.x));
        } else if (kind == 10) {
            Currency c = _cur(op.i);
            uint256 id = uint256(uint160(Currency.unwrap(c))) | (op.k % 4 == 3 ? (uint256(1) << 160) : 0);
            uint256 a = op.j % 2 == 0 ? _posDelta(c) : _amt(op.x);
            pm.mint(op.k % 2 == 0 ? address(this) : _who(op.k), id, a);
        } else if (kind == 11) {
            Currency c = _cur(op.i);
            uint256 id = uint256(uint160(Currency.unwrap(c))) | (op.k % 4 == 3 ? (uint256(1) << 160) : 0);
            address from = op.j % 2 == 0 ? address(this) : _who(op.j);
            uint256 a = op.k % 3 == 0 ? pm.balanceOf(from, id) : _amt(op.x);
            pm.burn(from, id, a);
        } else if (kind == 12) {
            Currency c = _cur(op.i);
            uint256 id = uint256(uint160(Currency.unwrap(c)));
            pm.transfer(_who(op.j), id, op.k % 2 == 0 ? pm.balanceOf(address(this), id) : _amt(op.x));
        } else if (kind == 13) {
            Currency c = _cur(op.i);
            uint256 id = uint256(uint160(Currency.unwrap(c)));
            address from = _who(op.j);
            pm.transferFrom(from, op.k % 2 == 0 ? address(this) : _who(op.k), id, op.y % 2 == 0 ? pm.balanceOf(from, id) : _amt(op.x));
        } else if (kind == 14) {
            pm.collectProtocolFees(address(this), _cur(op.i), _amt(op.x));
        } else if (kind == 15) {
            pm.updateDynamicLPFee(_key(op.i), uint24(op.x));
        } else if (kind == 16) {
            pm.setProtocolFee(_key(op.i), uint24(op.x));
        } else if (kind == 17) {
            // raw transfer to the manager without settling (a donation)
            Currency c = _cur(op.i);
            uint256 a = _amt(op.x) % 1e22;
            if (R.isAttackerToken(Currency.unwrap(c))) AToken(Currency.unwrap(c)).mint(address(this), a);
            if (Currency.unwrap(c) == address(0)) {
                if (a > address(this).balance) a = address(this).balance;
                new ForceSend{value: a}(payable(address(pm)));
            } else {
                _send(c, address(pm), a);
            }
        } else if (kind == 18) {
            address h = R.hooks(op.i % R.nHooks());
            Engine(payable(h)).configure(op.x, op.y, op.k);
            if (op.j % 2 == 1) Engine(payable(h)).arm(_subOp(op));
        } else if (kind == 19) {
            // a hook (or other engine) acts inside the current unlock with its own msg.sender
            address h = R.hooks(op.i % R.nHooks());
            Engine(payable(h)).step2(_subOp(op));
        } else if (kind == 20) {
            // pay: sync, transfer, settle (with optional transfer before sync)
            Currency c = _cur(op.i);
            uint256 a = op.j % 2 == 0 ? _negDelta(c) : _amt(op.x) % 1e24;
            if (R.isAttackerToken(Currency.unwrap(c))) AToken(Currency.unwrap(c)).mint(address(this), a);
            if (op.k % 2 == 0) pm.sync(c);
            _send(c, address(pm), a);
            if (op.k % 4 == 3) pm.sync(c);
            pm.settle();
        } else if (kind == 21) {
            // arm a re-entry from an attacker token transfer callback
            Currency c = _cur(op.i);
            if (R.isAttackerToken(Currency.unwrap(c))) {
                AToken(Currency.unwrap(c)).setCallback(address(this));
                cbOp = _subOp(op);
                cbArmed = true;
            }
        } else if (kind == 22) {
            // send native to a recipient from the address list via the manager's take
            pm.take(Currency.wrap(address(0)), _who(op.j), _amt(op.x));
        } else {
            // approve / operator games on claims (attacker side only)
            pm.setOperator(_who(op.j), op.k % 2 == 0);
            pm.approve(_who(op.j), uint256(uint160(Currency.unwrap(_cur(op.i)))), _amt(op.x));
        }
    }

    function direct(Op calldata op) external returns (bool ok) {
        try this.step(op) {
            ok = true;
        } catch {}
    }

    function step2(Op calldata op) external {
        if (depth >= 2) return;
        depth++;
        try this.step(op) {} catch {}
        depth--;
    }

    function _subOp(Op memory op) internal pure returns (Op memory s) {
        uint256 r = uint256(keccak256(abi.encode(op.x, op.y)));
        s.kind = uint8(r % 23);
        if (s.kind == 18 || s.kind == 19 || s.kind == 21) s.kind = 3;
        s.i = uint8(r >> 8);
        s.j = uint8(r >> 16);
        s.k = uint8(r >> 24);
        s.x = op.y;
        s.y = r;
    }

    function _posDelta(Currency c) internal view returns (uint256) {
        int256 d = pm.currencyDelta(address(this), c);
        return d > 0 ? uint256(d) : 0;
    }

    function _negDelta(Currency c) internal view returns (uint256) {
        int256 d = pm.currencyDelta(address(this), c);
        return d < 0 ? uint256(-d) : 0;
    }

    /// Bring every delta of this engine to zero if possible.
    function autoBalance() public {
        uint256 n = R.nCurs();
        for (uint256 q = 0; q < n; q++) {
            Currency c = R.curs(q);
            int256 d = pm.currencyDelta(address(this), c);
            if (d > 0) {
                try pm.take(c, address(this), uint256(d)) {}
                catch {
                    try pm.mint(address(this), uint256(uint160(Currency.unwrap(c))), uint256(d)) {} catch {}
                }
            } else if (d < 0) {
                _pay(c, uint256(-d));
            }
        }
    }

    function _pay(Currency c, uint256 a) internal {
        address t = Currency.unwrap(c);
        if (t == address(0)) {
            if (a <= address(this).balance) {
                try pm.sync(c) {} catch {}
                try pm.settle{value: a}() {} catch {}
            }
            return;
        }
        uint256 id = uint256(uint160(t));
        if (pm.balanceOf(address(this), id) >= a) {
            try pm.burn(address(this), id, a) {} catch {}
            return;
        }
        if (R.isAttackerToken(t)) AToken(t).mint(address(this), a);
        try this.syncSendSettle(c, a) {} catch {}
    }

    function syncSendSettle(Currency c, uint256 a) external {
        require(msg.sender == address(this));
        pm.sync(c);
        _send(c, address(pm), a);
        pm.settle();
    }

    // ------------------------------------------------------------------ IHooks (used when installed as a hook)
    function _hookCb() internal {
        _fireCallback();
    }

    function beforeInitialize(address, PoolKey calldata, uint160) external returns (bytes4) {
        _hookCb();
        return IHooks.beforeInitialize.selector;
    }

    function afterInitialize(address, PoolKey calldata, uint160, int24) external returns (bytes4) {
        _hookCb();
        return IHooks.afterInitialize.selector;
    }

    function beforeAddLiquidity(address, PoolKey calldata, ModifyLiquidityParams calldata, bytes calldata)
        external
        returns (bytes4)
    {
        _hookCb();
        return IHooks.beforeAddLiquidity.selector;
    }

    function afterAddLiquidity(
        address,
        PoolKey calldata,
        ModifyLiquidityParams calldata,
        BalanceDelta,
        BalanceDelta,
        bytes calldata
    ) external returns (bytes4, BalanceDelta) {
        _hookCb();
        return (IHooks.afterAddLiquidity.selector, BalanceDelta.wrap(hAfterLiq));
    }

    function beforeRemoveLiquidity(address, PoolKey calldata, ModifyLiquidityParams calldata, bytes calldata)
        external
        returns (bytes4)
    {
        _hookCb();
        return IHooks.beforeRemoveLiquidity.selector;
    }

    function afterRemoveLiquidity(
        address,
        PoolKey calldata,
        ModifyLiquidityParams calldata,
        BalanceDelta,
        BalanceDelta,
        bytes calldata
    ) external returns (bytes4, BalanceDelta) {
        _hookCb();
        return (IHooks.afterRemoveLiquidity.selector, BalanceDelta.wrap(hAfterLiq));
    }

    function beforeSwap(address, PoolKey calldata key, SwapParams calldata, bytes calldata)
        external
        returns (bytes4, BeforeSwapDelta, uint24)
    {
        _hookCb();
        if (key.fee == 0x800000 && hFee != 0 && hFee & 0x400000 == 0) {
            try pm.updateDynamicLPFee(key, hFee % 1_000_001) {} catch {}
        }
        return (IHooks.beforeSwap.selector, toBeforeSwapDelta(hSpec, hUnspec), hFee);
    }

    function afterSwap(address, PoolKey calldata, SwapParams calldata, BalanceDelta, bytes calldata)
        external
        returns (bytes4, int128)
    {
        _hookCb();
        return (IHooks.afterSwap.selector, hAfterSwap);
    }

    function beforeDonate(address, PoolKey calldata, uint256, uint256, bytes calldata) external returns (bytes4) {
        _hookCb();
        return IHooks.beforeDonate.selector;
    }

    function afterDonate(address, PoolKey calldata, uint256, uint256, bytes calldata) external returns (bytes4) {
        _hookCb();
        return IHooks.afterDonate.selector;
    }
}

/// Honest actor: liquidity provider, swapper or claim holder. Pays like test/utils/CurrencySettler.
contract Honest is IUnlockCallback {
    using StateLibrary for IPoolManager;
    using TransientStateLibrary for IPoolManager;

    Registry public immutable R;
    IPoolManager public immutable pm;

    constructor(Registry r) {
        R = r;
        pm = r.pm();
    }

    receive() external payable {}

    struct Act {
        uint8 kind; // 0 modify liquidity, 1 swap, 2 deposit claims, 3 withdraw claims, 4 remove everything
        uint8 pool;
        int24 tl;
        int24 tu;
        int256 liq;
        bool zf1;
        int256 amount;
        uint160 limit;
        address cur;
        uint256 camt;
    }

    function act(Act memory a) external returns (bool ok, bytes memory err) {
        try pm.unlock(abi.encode(a)) {
            ok = true;
        } catch (bytes memory e) {
            err = e;
        }
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm));
        Act memory a = abi.decode(data, (Act));
        if (a.kind == 0) {
            _modify(a.pool, a.tl, a.tu, a.liq);
        } else if (a.kind == 1) {
            PoolKey memory key = R.key(a.pool);
            (uint256 b0, uint256 b1) = (pm.protocolFeesAccrued(key.currency0), pm.protocolFeesAccrued(key.currency1));
            BalanceDelta d = pm.swap(key, SwapParams(a.zf1, a.amount, a.limit), "");
            R.recordPoolOp(
                a.pool, d, pm.protocolFeesAccrued(key.currency0) - b0, pm.protocolFeesAccrued(key.currency1) - b1, false
            );
        } else if (a.kind == 2) {
            Currency c = Currency.wrap(a.cur);
            _pay(c, a.camt);
            pm.mint(address(this), uint256(uint160(a.cur)), a.camt);
            R.honestMinted(address(this), a.cur, a.camt);
        } else if (a.kind == 3) {
            pm.burn(address(this), uint256(uint160(a.cur)), a.camt);
            R.honestBurned(address(this), a.cur, a.camt);
            _takeTo(Currency.wrap(a.cur), a.camt);
        } else if (a.kind == 4) {
            _removeAll();
        }
        _settleAll();
        return "";
    }

    function _modify(uint8 p, int24 tl, int24 tu, int256 liq) internal {
        PoolKey memory key = R.key(p);
        PoolId id = key.toId();
        (uint160 sp, int24 t,,) = pm.getSlot0(id);
        (uint128 L,,) = pm.getPositionInfo(id, address(this), tl, tu, bytes32(0));
        uint256 f0;
        uint256 f1;
        if (L > 0) {
            (f0, f1) = _fees(id, tl, tu, L);
        }
        (uint256 e0, uint256 e1) = RefMath.value(sp, t, tl, tu, uint128(uint256(liq < 0 ? -liq : liq)), liq > 0);
        (BalanceDelta d,) = pm.modifyLiquidity(key, ModifyLiquidityParams(tl, tu, liq, bytes32(0)), "");
        // expected caller delta: -principal(up) + fees for adds, +principal(down) + fees for removes
        int256 x0 = (liq > 0 ? -int256(e0) : int256(e0)) + int256(f0);
        int256 x1 = (liq > 0 ? -int256(e1) : int256(e1)) + int256(f1);
        if (d.amount0() < x0 || d.amount1() < x1) R.flagLoss();
        if (d.amount0() != x0 || d.amount1() != x1) R.flagInexact();
        R.recordPoolOp(p, d, 0, 0, false);
        R.addPos(p, address(this), tl, tu, bytes32(0));
    }

    function _fees(PoolId id, int24 tl, int24 tu, uint128 L) internal view returns (uint256 f0, uint256 f1) {
        (, uint256 g0l, uint256 g1l) = pm.getPositionInfo(id, address(this), tl, tu, bytes32(0));
        (uint256 g0, uint256 g1) = pm.getFeeGrowthInside(id, tl, tu);
        unchecked {
            f0 = Math.mulDiv(g0 - g0l, L, 1 << 128);
            f1 = Math.mulDiv(g1 - g1l, L, 1 << 128);
        }
    }

    function _removeAll() internal {
        uint256 n = R.nPos();
        for (uint256 q = 0; q < n; q++) {
            Pos memory p = R.pos(q);
            if (p.owner != address(this)) continue;
            (uint128 L,,) = pm.getPositionInfo(R.key(p.pool).toId(), address(this), p.tl, p.tu, bytes32(0));
            if (L > 0) _modify(p.pool, p.tl, p.tu, -int256(uint256(L)));
        }
        // burn all claims too
        for (uint256 q = 0; q < 2; q++) {
            PoolKey memory k = R.key(q);
            _burnAll(k.currency0);
            _burnAll(k.currency1);
        }
    }

    function _burnAll(Currency c) internal {
        uint256 id = uint256(uint160(Currency.unwrap(c)));
        uint256 b = pm.balanceOf(address(this), id);
        if (b > 0) {
            pm.burn(address(this), id, b);
            R.honestBurned(address(this), Currency.unwrap(c), b);
        }
    }

    function _settleAll() internal {
        for (uint256 q = 0; q < 2; q++) {
            PoolKey memory k = R.key(q);
            _settleOne(k.currency0);
            _settleOne(k.currency1);
        }
    }

    function _settleOne(Currency c) internal {
        int256 d = pm.currencyDelta(address(this), c);
        if (d > 0) _takeTo(c, uint256(d));
        else if (d < 0) _pay(c, uint256(-d));
    }

    function _takeTo(Currency c, uint256 a) internal {
        uint256 before = _bal(c);
        pm.take(c, address(this), a);
        uint256 got = _bal(c) - before;
        if (got < a) R.flagLoss();
        R.honestTook(address(this), Currency.unwrap(c), got);
    }

    function _bal(Currency c) internal view returns (uint256) {
        if (Currency.unwrap(c) == address(0)) return address(this).balance;
        return HToken(Currency.unwrap(c)).balanceOf(address(this));
    }

    function _pay(Currency c, uint256 a) internal {
        if (Currency.unwrap(c) == address(0)) {
            pm.settle{value: a}();
        } else {
            pm.sync(c);
            HToken(Currency.unwrap(c)).transfer(address(pm), a);
            pm.settle();
        }
        R.honestPaid(address(this), Currency.unwrap(c), a);
    }
}
