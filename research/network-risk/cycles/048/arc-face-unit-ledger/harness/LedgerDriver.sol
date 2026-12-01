// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.26;

// Cycle 48, arc-face-unit-ledger. Replays op sequences produced by harness/ledger_model.py against this
// checkout's compiled PoolManager and compares the whole ledger state after every op with the model.
// The same driver runs under forge (face = the cycle-47 FaceModel etched at the face address) and inside
// one read-only eth_call on Arc (face = the network's real contract).

import {IPoolManager} from "../src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "../src/interfaces/callback/IUnlockCallback.sol";
import {Currency} from "../src/types/Currency.sol";
import {ClaimHolder, Pusher, IFaceToken} from "./V1Actors.sol";

uint256 constant K_OPEN = 0;
uint256 constant K_CLOSE = 1;
uint256 constant K_SYNC_N = 2;
uint256 constant K_SYNC_F = 3;
uint256 constant K_SETTLE = 4;
uint256 constant K_TAKE_N = 5;
uint256 constant K_TAKE_F = 6;
uint256 constant K_FACE_IN = 7;
uint256 constant K_FEED = 8;
uint256 constant K_MINT = 9;
uint256 constant K_BURN = 10;
uint256 constant K_CLEAR = 11;
uint256 constant K_NOP = 12;

uint256 constant REC_WORDS = 20; // kind who rcp cur amt | ok B sc sr un d00 d01 d10 d11 c00 c01 c10 c11 nz A
uint256 constant HDR_WORDS = 4; // unit, honest deposit, nops, expected "honest can withdraw everything" (0/1)

interface IDriver {
    function inner(bytes calldata recs, uint256 firstPos) external;
}

/// One attacker-controlled account. No role in the PoolManager, no pool, no token, no hook.
contract Actor is IUnlockCallback {
    IPoolManager internal immutable pm;
    Currency internal immutable face;
    address internal immutable driver;
    uint256 internal immutable self;
    address public other;

    constructor(IPoolManager _pm, address _face, uint256 _self) payable {
        pm = _pm;
        face = Currency.wrap(_face);
        driver = msg.sender;
        self = _self;
    }

    receive() external payable {}

    function setOther(address o) external {
        require(msg.sender == driver);
        other = o;
    }

    function open(bytes calldata recs, uint256 firstPos) external {
        require(msg.sender == driver);
        pm.unlock(abi.encode(recs, firstPos));
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        require(msg.sender == address(pm), "pm only");
        (bytes memory recs, uint256 firstPos) = abi.decode(data, (bytes, uint256));
        IDriver(driver).inner(recs, firstPos);
        return "";
    }

    function exec(uint256 kind, uint256 rcp, uint256 cur, uint256 amt) external {
        require(msg.sender == driver);
        Currency native = Currency.wrap(address(0));
        if (kind == K_SYNC_N) {
            pm.sync(native);
        } else if (kind == K_SYNC_F) {
            pm.sync(face);
        } else if (kind == K_SETTLE) {
            if (rcp == self && amt % 2 == 0) pm.settle{value: amt}();
            else pm.settleFor{value: amt}(rcp == self ? address(this) : other);
        } else if (kind == K_TAKE_N) {
            pm.take(native, address(this), amt);
        } else if (kind == K_TAKE_F) {
            pm.take(face, address(this), amt);
        } else if (kind == K_FACE_IN) {
            require(IFaceToken(Currency.unwrap(face)).transfer(address(pm), amt), "face transfer");
        } else if (kind == K_FEED) {
            new Pusher{value: amt}(payable(address(pm)));
        } else if (kind == K_MINT) {
            pm.mint(address(this), cur == 0 ? 0 : uint160(Currency.unwrap(face)), amt);
        } else if (kind == K_BURN) {
            pm.burn(address(this), cur == 0 ? 0 : uint160(Currency.unwrap(face)), amt);
        } else if (kind == K_CLEAR) {
            pm.clear(cur == 0 ? native : face, amt);
        }
    }
}

abstract contract LedgerDriver is IDriver {
    bytes32 internal constant RESERVES_OF_SLOT = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95;
    bytes32 internal constant CURRENCY_SLOT = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9;
    bytes32 internal constant NONZERO_DELTA_COUNT_SLOT =
        0x7d4b3164c6e45b97e7d87b7125a44c5828d005af88f9d751cfd78729c5d99a0b;
    bytes32 internal constant IS_UNLOCKED_SLOT = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23;

    error Mismatch(uint256 pos, uint256 field, uint256 got, uint256 want);

    IPoolManager internal pm;
    address internal faceAddr;
    Actor[2] internal actors;
    ClaimHolder internal honest;
    uint256 internal walletBase;
    uint256 public checked; // number of per-op state comparisons that passed (outside reverted unlocks)

    function _deploy(IPoolManager _pm, address _face, uint256 honestDeposit, uint256 fund) internal {
        faceAddr = _face;
        pm = _pm;
        honest = new ClaimHolder(pm);
        if (honestDeposit != 0) honest.deposit{value: honestDeposit}();
        actors[0] = new Actor{value: fund}(pm, _face, 0);
        actors[1] = new Actor{value: fund}(pm, _face, 1);
        actors[0].setOther(address(actors[1]));
        actors[1].setOther(address(actors[0]));
        walletBase = 2 * fund;
    }

    function _word(bytes memory b, uint256 i) internal pure returns (uint256 v) {
        assembly {
            v := mload(add(add(b, 0x20), mul(i, 0x20)))
        }
    }

    function _cword(bytes calldata b, uint256 i) internal pure returns (uint256 v) {
        assembly {
            v := calldataload(add(b.offset, mul(i, 0x20)))
        }
    }

    function _delta(uint256 w, uint256 c) internal view returns (uint256) {
        bytes32 key = keccak256(abi.encode(address(actors[w]), c == 0 ? address(0) : faceAddr));
        return uint256(pm.exttload(key));
    }

    /// field ids: 5 ok, 6 B, 7 sc, 8 sr, 9 un, 10..13 deltas, 14..17 claims, 18 nonzero count, 19 wallet
    function _observe(uint256 field) internal view returns (uint256) {
        if (field == 6) return address(pm).balance;
        if (field == 7) return uint256(pm.exttload(CURRENCY_SLOT)) == 0 ? 0 : 1;
        if (field == 8) return uint256(pm.exttload(RESERVES_OF_SLOT));
        if (field == 9) return uint256(pm.exttload(IS_UNLOCKED_SLOT));
        if (field >= 10 && field <= 13) return _delta((field - 10) / 2, (field - 10) % 2);
        if (field >= 14 && field <= 17) {
            uint256 w = (field - 14) / 2;
            uint256 c = (field - 14) % 2;
            return pm.balanceOf(address(actors[w]), c == 0 ? 0 : uint160(faceAddr));
        }
        if (field == 18) return uint256(pm.exttload(NONZERO_DELTA_COUNT_SLOT));
        // wallet of both attacker accounts relative to their funding, two's complement
        unchecked {
            return address(actors[0]).balance + address(actors[1]).balance - walletBase;
        }
    }

    // ---- inside an unlock (called back by the actor that holds the lock) ---------------------------

    function inner(bytes calldata recs, uint256 firstPos) external {
        require(msg.sender == address(actors[0]) || msg.sender == address(actors[1]), "actor only");
        uint256 n = recs.length / (32 * REC_WORDS);
        for (uint256 r; r < n; ++r) {
            uint256 o = r * REC_WORDS;
            uint256 kind = _cword(recs, o);
            if (r == 0) {
                // the OPEN that got us here
                if (_cword(recs, o + 5) != 1) revert Mismatch(firstPos, 5, 1, 0);
            } else if (kind == K_CLOSE && r == n - 1) {
                return; // the unlock ends here; the outer loop checks the result
            } else {
                bool ok;
                if (kind == K_OPEN || kind == K_CLOSE) {
                    // nested unlock: must be refused. (A CLOSE that is not the last record cannot occur.)
                    if (kind == K_OPEN) {
                        try actors[_cword(recs, o + 1)].open("", 0) {
                            ok = true;
                        } catch {}
                    }
                } else {
                    try actors[_cword(recs, o + 1)].exec(
                        kind, _cword(recs, o + 2), _cword(recs, o + 3), _cword(recs, o + 4)
                    ) {
                        ok = true;
                    } catch {}
                }
                if ((ok ? 1 : 0) != _cword(recs, o + 5)) revert Mismatch(firstPos + r, 5, ok ? 1 : 0, _cword(recs, o + 5));
            }
            _checkCalldata(recs, o, firstPos + r);
        }
    }

    function _checkCalldata(bytes calldata recs, uint256 o, uint256 pos) internal view {
        uint256 sc = uint256(pm.exttload(CURRENCY_SLOT));
        if (sc != 0 && sc != uint256(uint160(faceAddr))) revert Mismatch(pos, 7, sc, uint256(uint160(faceAddr)));
        for (uint256 f = 6; f < REC_WORDS; ++f) {
            uint256 got = _observe(f);
            uint256 w = _cword(recs, o + f);
            if (got != w) revert Mismatch(pos, f, got, w);
        }
    }

    function _checkMemory(bytes memory seq, uint256 o, uint256 pos) internal view {
        uint256 sc = uint256(pm.exttload(CURRENCY_SLOT));
        if (sc != 0 && sc != uint256(uint160(faceAddr))) revert Mismatch(pos, 7, sc, uint256(uint160(faceAddr)));
        for (uint256 f = 6; f < REC_WORDS; ++f) {
            uint256 got = _observe(f);
            uint256 w = _word(seq, o + f);
            if (got != w) revert Mismatch(pos, f, got, w);
        }
    }

    function _slice(bytes memory seq, uint256 fromWord, uint256 nWords) internal pure returns (bytes memory out) {
        out = new bytes(nWords * 32);
        for (uint256 i; i < nWords; ++i) {
            uint256 v = _word(seq, fromWord + i);
            assembly {
                mstore(add(add(out, 0x20), mul(i, 0x20)), v)
            }
        }
    }

    // ---- top level ---------------------------------------------------------------------------------

    /// Runs one sequence (header + records). Reverts with Mismatch on the first difference.
    /// Returns whether the honest holder could then burn and take its whole native claim.
    function _run(bytes memory seq) internal returns (bool honestFull) {
        uint256 nops = _word(seq, 2);
        uint256 pos;
        while (pos < nops) {
            uint256 o = HDR_WORDS + pos * REC_WORDS;
            uint256 kind = _word(seq, o);
            if (kind == K_OPEN) {
                // records up to and including the next CLOSE belong to this unlock
                uint256 j = pos + 1;
                while (j < nops && _word(seq, HDR_WORDS + j * REC_WORDS) != K_CLOSE) ++j;
                require(j < nops, "sequence must close every unlock");
                bytes memory recs = _slice(seq, o, (j - pos + 1) * REC_WORDS);
                bool ok;
                try actors[_word(seq, o + 1)].open(recs, pos) {
                    ok = true;
                } catch (bytes memory err) {
                    if (err.length >= 4 && bytes4(err) == Mismatch.selector) {
                        assembly {
                            revert(add(err, 0x20), mload(err))
                        }
                    }
                }
                uint256 oc = HDR_WORDS + j * REC_WORDS;
                if ((ok ? 1 : 0) != _word(seq, oc + 5)) revert Mismatch(j, 5, ok ? 1 : 0, _word(seq, oc + 5));
                _checkMemory(seq, oc, j);
                checked += ok ? (j - pos + 1) : 1;
                pos = j + 1;
            } else {
                bool ok;
                if (kind != K_CLOSE) {
                    try actors[_word(seq, o + 1)].exec(kind, _word(seq, o + 2), _word(seq, o + 3), _word(seq, o + 4)) {
                        ok = true;
                    } catch {}
                }
                if ((ok ? 1 : 0) != _word(seq, o + 5)) revert Mismatch(pos, 5, ok ? 1 : 0, _word(seq, o + 5));
                _checkMemory(seq, o, pos);
                ++checked;
                ++pos;
            }
        }
        uint256 claim = honest.claim();
        try honest.withdraw(claim) {
            honestFull = true;
        } catch {}
    }
}
