"""PoolManager-shaped transaction bodies, written once against a host interface
(call / sload / sstore / tload / tstore / balance) and run both on the Monad port and on the
serial reference host below.  Each body follows the text of this checkout's src/:

  unlock            PoolManager.sol unlock (Lock in transient storage, unlockCallback,
                    NonzeroDeltaCount must be 0 at the end -> CurrencyNotSettled)
  burn              PoolManager.sol:332-336 -> ERC6909Claims._burnFrom (ERC6909Claims.sol:13-22)
                    -> ERC6909._burn (ERC6909.sol:85-89), checked subtraction
  mint              PoolManager.sol:322-329 -> ERC6909._mint (ERC6909.sol:79-83)
  take              PoolManager.sol:291-297 -> Currency.transfer (Currency.sol:40-53 native CALL
                    with value; ERC20 transfer call)
  settle{value}     PoolManager.sol:300-302, 349-365 (synced currency 0 -> paid = msg.value)
  transfer          ERC6909.sol:25-33
  transferFrom      ERC6909.sol:35-48
  _accountDelta     PoolManager.sol:368-378 (transient delta and NonzeroDeltaCount)

Storage keys are tuples; transient keys likewise.  Amounts are integers; checked arithmetic
reverts on underflow as solc 0.8 does.
"""

import copy

from monad_merge_port import Revert

P = "PM"  # PoolManager
T = "TOK"  # ordinary ERC20 (plain balance mapping, no hooks)
N = 0  # native currency id (CurrencyLibrary.toId(address(0)) == 0)
TID = 1  # id of T
U256 = 2 ** 256


def _accountDelta(h, cur, delta, target):  # PoolManager.sol:368-378
    if delta == 0:
        return
    prev = h.tload(P, ("delta", target, cur))
    nxt = prev + delta
    h.tstore(P, ("delta", target, cur), nxt)
    cnt = h.tload(P, ("nzcount",))
    if nxt == 0:
        h.tstore(P, ("nzcount",), cnt - 1)
    elif prev == 0:
        h.tstore(P, ("nzcount",), cnt + 1)


def _sub(a, b):
    if b > a:
        raise Revert("underflow")
    return a - b


def erc20_transfer(frm, to, amt):
    def body(h):
        h.sstore(T, ("bal", frm), _sub(h.sload(T, ("bal", frm)), amt))
        h.sstore(T, ("bal", to), h.sload(T, ("bal", to)) + amt)
    return body


def pm_burn(router, frm, cid, amt):  # msg.sender = router
    def body(h):
        if not h.tload(P, ("lock",)):
            raise Revert("ManagerLocked")
        _accountDelta(h, cid, amt, router)
        if frm != router and not h.sload(P, ("op", frm, router)):
            a = h.sload(P, ("allow", frm, router, cid))
            if a != U256 - 1:
                h.sstore(P, ("allow", frm, router, cid), _sub(a, amt))
        h.sstore(P, ("bal", frm, cid), _sub(h.sload(P, ("bal", frm, cid)), amt))
    return body


def pm_mint(router, to, cid, amt):
    def body(h):
        if not h.tload(P, ("lock",)):
            raise Revert("ManagerLocked")
        _accountDelta(h, cid, -amt, router)
        h.sstore(P, ("bal", to, cid), h.sload(P, ("bal", to, cid)) + amt)
    return body


def pm_take(router, cid, to, amt):
    def body(h):
        if not h.tload(P, ("lock",)):
            raise Revert("ManagerLocked")
        _accountDelta(h, cid, -amt, router)
        if cid == N:
            ok = h.call(P, to, amt, None)  # Currency.sol:48
        else:
            ok = h.call(P, T, 0, erc20_transfer(P, to, amt))  # Currency.sol:73
        if not ok:
            raise Revert("NativeTransferFailed/ERC20TransferFailed")
    return body


def pm_settle(router, value):
    def body(h):
        if not h.tload(P, ("lock",)):
            raise Revert("ManagerLocked")
        synced = h.tload(P, ("synced",))
        assert synced == 0  # native path, PoolManager.sol:353-354
        _accountDelta(h, N, value, router)
    return body


def pm_unlock(router, steps):
    """steps: list of (value, body) the router's unlockCallback sends to P in order."""
    def body(h):
        if h.tload(P, ("lock",)):
            raise Revert("AlreadyUnlocked")
        h.tstore(P, ("lock",), 1)

        def callback(h2):
            for value, b in steps:
                if not h2.call(router, P, value, b):
                    raise Revert("bubble")
        if not h.call(P, router, 0, callback):
            raise Revert("bubble")
        if h.tload(P, ("nzcount",)) != 0:
            raise Revert("CurrencyNotSettled")
        h.tstore(P, ("lock",), 0)
    return body


def pm_transfer(owner, receiver, cid, amt):  # ERC6909.sol:25-33, msg.sender = owner
    def body(h):
        h.sstore(P, ("bal", owner, cid), _sub(h.sload(P, ("bal", owner, cid)), amt))
        h.sstore(P, ("bal", receiver, cid), h.sload(P, ("bal", receiver, cid)) + amt)
    return body


def pm_transferFrom(caller, sender, receiver, cid, amt):  # ERC6909.sol:35-48
    def body(h):
        if caller != sender and not h.sload(P, ("op", sender, caller)):
            a = h.sload(P, ("allow", sender, caller, cid))
            if a != U256 - 1:
                h.sstore(P, ("allow", sender, caller, cid), _sub(a, amt))
        h.sstore(P, ("bal", sender, cid), _sub(h.sload(P, ("bal", sender, cid)), amt))
        h.sstore(P, ("bal", receiver, cid), h.sload(P, ("bal", receiver, cid)) + amt)
    return body


def router_entry(router, inner):
    """EOA -> router contract; router performs `inner(h)` (calls into P with msg.sender=router)."""
    def body(h):
        inner(h)
    return body


def call_pm(router, value, b):
    def inner(h):
        if not h.call(router, P, value, b):
            raise Revert("bubble")
    return inner


# ---- auxiliary bodies used by negative controls ------------------------------------------
def observer_reads_pm_balance(obs):
    """A contract that executes BALANCE(PM) and stores it (negative control for balance reads)."""
    def body(h):
        h.sstore(obs, ("seen",), h.balance(P))
    return body


def wallet_pay(wallet, to, amt):
    """A contract that forwards `amt` of its own native balance (negative control for
    min_balance): same CALL-with-value shape as Currency.sol:48."""
    def body(h):
        if not h.call(wallet, to, amt, None):
            raise Revert("pay failed")
    return body


# ---------------------------------------------------------------- serial reference
class RefHost:
    """Serial EVM reference: one world, frames snapshot the whole world on entry and restore
    it when the frame does not succeed; transient storage is cleared at the end of each
    transaction."""

    def __init__(self, accounts, storage):
        self.acct = {a: dict(balance=v.balance, nonce=v.nonce, code=v.code_hash)
                     for a, v in accounts.items()}
        self.stor = dict(storage)
        self.tr = {}

    def _snap(self):
        return copy.deepcopy((self.acct, self.stor, self.tr))

    def _restore(self, s):
        self.acct, self.stor, self.tr = s

    def call(self, sender, to, value, body, static=False):
        snap = self._snap()
        if self.acct.get(sender, {"balance": 0})["balance"] < value:
            return False
        self.acct.setdefault(to, dict(balance=0, nonce=0, code="null"))
        self.acct[sender]["balance"] -= value
        self.acct[to]["balance"] += value
        try:
            if body is not None and self.acct[to]["code"] != "null":
                body(self)
        except Revert:
            self._restore(snap)
            return False
        return True

    def sload(self, a, k):
        return self.stor.get((a, k), 0)

    def sstore(self, a, k, v):
        self.stor[(a, k)] = v

    def tload(self, a, k):
        return self.tr.get((a, k), 0)

    def tstore(self, a, k, v):
        self.tr[(a, k)] = v

    def balance(self, a):
        return self.acct.get(a, {"balance": 0})["balance"]

    def run_tx(self, tx):
        s = tx["sender"]
        a = self.acct[s]
        if a["nonce"] != tx["nonce"] or a["balance"] < tx["value"]:
            return "invalid"
        a["nonce"] += 1
        ok = self.call(s, tx["to"], tx["value"], tx["body"])
        self.tr = {}
        return ok

    def world(self):
        accts = {a: (v["balance"], v["nonce"]) for a, v in self.acct.items()}
        stor = {k: v for k, v in self.stor.items() if v != 0}
        return accts, stor
