"""Executable port of Monad's per-transaction versioned state (transient storage included)
and an EIP-1153 journal reference model.

Source: category-labs/monad @ 2690448babbf78f664611aa7c4382446ad1a174e, saved under
  ../src/monad@2690448babbf/ (paths below are relative to that directory).

  VS  = category/execution/ethereum/state3/version_stack.hpp
  AS  = category/execution/ethereum/state3/account_state.hpp
  ST  = category/execution/ethereum/state3/state.cpp
  EM  = category/execution/ethereum/execute_message.cpp
  ET  = category/execution/ethereum/execute_transaction.cpp
  BS  = category/execution/ethereum/state2/block_state.cpp
  STG = category/vm/runtime/storage.hpp
  CTX = category/vm/runtime/context.cpp

Every method carries the line range it ports.  Faults used as negative controls are switched
by the `faults` set passed to the constructors; with an empty set the port follows the source.
"""

SUCCESS, REVERT, ERROR, OOG, RBV, INSUFFICIENT = "S", "R", "E", "O", "RBV", "IB"


class MonadAssert(Exception):
    pass


def massert(c, what):
    if not c:
        raise MonadAssert(what)


# ---------------------------------------------------------------- AS:49-155
class AccountState:
    """account_ (balance only), storage_ (AS:69), transient_storage_ (AS:70).
    immer::map is persistent: insert returns a new map (AS:151-154), so a copied AccountState
    never aliases its source.  Python dicts are copied on AccountState copy to get that."""

    __slots__ = ("balance", "storage_", "transient_storage_")

    def __init__(self, balance=0, storage=None, transient=None):
        self.balance = balance
        self.storage_ = dict(storage or {})
        self.transient_storage_ = dict(transient or {})

    def copy(self):  # AS:93 AccountState(AccountState const &) = default
        return AccountState(self.balance, self.storage_, self.transient_storage_)

    def get_transient_storage(self, key):  # AS:126-133
        return self.transient_storage_.get(key, 0)

    def set_transient_storage(self, key, value):  # AS:151-154
        t = dict(self.transient_storage_)
        t[key] = value
        self.transient_storage_ = t


# ---------------------------------------------------------------- VS:26-112
class VersionStack:
    def __init__(self, value, version=0, faults=frozenset()):  # VS:32-35
        self.stack_ = [(version, value)]
        self.faults = faults

    def size(self):
        return len(self.stack_)

    def version(self):  # VS:47-52
        massert(self.stack_, "VS:49")
        return self.stack_[-1][0]

    def recent(self):  # VS:54-66
        massert(self.stack_, "VS:56")
        return self.stack_[-1][1]

    def current(self, version):  # VS:68-78
        massert(self.stack_, "VS:70")
        if version > self.stack_[-1][0]:
            value = self.stack_[-1][1].copy()  # VS:73 T value = stack_.back().second (copy)
            self.stack_.append((version, value))
        return self.stack_[-1][1]

    def pop_accept(self, version):  # VS:80-97
        massert(version, "VS:82")
        size = len(self.stack_)
        massert(size, "VS:85")
        if version == self.stack_[-1][0]:
            if ("vs_nomerge" not in self.faults and size > 1
                    and self.stack_[size - 2][0] + 1 == self.stack_[size - 1][0]):
                self.stack_[size - 2] = (self.stack_[size - 2][0], self.stack_[size - 1][1])  # VS:90
                self.stack_.pop()  # VS:91
            elif "accept_norelabel" not in self.faults:
                self.stack_[-1] = (version - 1, self.stack_[-1][1])  # VS:94

    def pop_reject(self, version):  # VS:99-111
        massert(version, "VS:101")
        massert(len(self.stack_), "VS:104")
        if version == self.stack_[-1][0] or "vs_reject_always" in self.faults:  # fault is inert: see RESULT.md
            self.stack_.pop()  # VS:107
        return len(self.stack_) == 0  # VS:110


# ---------------------------------------------------------------- ST
class State:
    def __init__(self, block_state, faults=frozenset()):
        self.block_state_ = block_state  # address -> (balance, storage dict); no transient (BS:194-250)
        self.original_ = {}
        self.current_ = {}
        self.dirty_ = []
        self.version_ = 0
        self.faults = faults
        self.flat_transient = {}  # used only by fault "transient_outside"

    def original_account_state(self, a):  # ST:51-60
        if a not in self.original_:
            bal, stor = self.block_state_.get(a, (0, {}))
            self.original_[a] = AccountState(bal, stor, None)  # fresh per tx: transient empty
        return self.original_[a]

    def recent_account_state(self, a):  # ST:62-71
        if a in self.current_:
            return self.current_[a].recent()
        return self.original_account_state(a)

    def current_account_state(self, a):  # ST:73-86
        if a not in self.current_:
            acc = self.original_account_state(a)
            self.current_[a] = VersionStack(acc.copy(), self.version_, self.faults)  # ST:80
        if self.dirty_:
            self.dirty_[-1].add(a)  # ST:82-84
        return self.current_[a].current(self.version_)  # ST:85

    def push(self):  # ST:126-132
        massert(len(self.dirty_) == self.version_, "ST:128")
        self.version_ += 1
        self.dirty_.append(set())

    def pop_accept(self):  # ST:134-153
        massert(self.version_, "ST:136")
        massert(len(self.dirty_) == self.version_, "ST:137")
        accounts = self.dirty_.pop()
        for a in sorted(accounts):
            massert(a in self.current_, "ST:143")
            self.current_[a].pop_accept(self.version_)
            if self.dirty_ and "dirty_noprop" not in self.faults:
                self.dirty_[-1].add(a)  # ST:145-147
        self.version_ -= 1

    def pop_reject(self):  # ST:155-181
        massert(self.version_, "ST:157")
        massert(len(self.dirty_) == self.version_, "ST:158")
        removals = []
        accounts = self.dirty_.pop()
        for a in sorted(accounts):
            massert(a in self.current_, "ST:165")
            if self.current_[a].pop_reject(self.version_):
                removals.append(a)
        for a in removals:
            del self.current_[a]  # ST:173-176
        self.version_ -= 1

    # transient storage (ST:322-326, ST:406-410; reached from STG:35-60 via evmc_host.cpp:214-241)
    def get_transient_storage(self, a, key):
        if "transient_outside" in self.faults:
            return self.flat_transient.get((a, key), 0)
        return self.recent_account_state(a).get_transient_storage(key)

    def set_transient_storage(self, a, key, value):
        if "transient_outside" in self.faults:
            self.flat_transient[(a, key)] = value
            return
        self.current_account_state(a).set_transient_storage(key, value)

    # persistent storage, reduced to the versioning-relevant part of ST:376-404
    def get_storage(self, a, key):
        return self.recent_account_state(a).storage_.get(key, 0)

    def set_storage(self, a, key, value):
        s = self.current_account_state(a)
        st = dict(s.storage_)
        st[key] = value
        s.storage_ = st

    def get_balance(self, a):
        return self.recent_account_state(a).balance

    def subtract_from_balance(self, a, v):
        self.current_account_state(a).balance -= v

    def add_to_balance(self, a, v):
        self.current_account_state(a).balance += v


class MonadHost:
    """execute_call_message (EM:282-338) with pre_call (EM:108-140), post_call (EM:164-180),
    reject_frame (EM:142-162).  Frame bodies are abstract programs; the VM's status is the
    program's declared status (vm.execute in EM:310).  A compiled frame that executes a late
    TSTORE and then exits Error/OutOfGas with gas_left = 0 (CTX:156-176) is a program whose
    writes come before a non-success status: post_call only reads status_code (EM:174)."""

    def __init__(self, block_state, faults=frozenset()):
        self.state = State(block_state, faults)
        self.faults = faults

    def begin_frame(self, msg):
        st = self.state
        st.push()  # EM:112
        if msg["value"]:  # EM:116-126 (msg.kind == CALL)
            if st.get_balance(msg["sender"]) < msg["value"]:  # sender_has_balance (EM:48-55)
                st.pop_reject()  # EM:120
                return INSUFFICIENT
            st.subtract_from_balance(msg["sender"], msg["value"])  # EM:63
            st.add_to_balance(msg["recipient"], msg["value"])  # EM:64
        return None

    def end_frame(self, msg, status):
        st = self.state
        if msg["depth"] == 0 and status == RBV:
            status = RBV  # EM:321-332: revert_transaction -> EVMC_MONAD_RESERVE_BALANCE_VIOLATION
        # post_call EM:164-180
        if status == SUCCESS:
            st.pop_accept()
        elif "error_accept" in self.faults and status == ERROR:
            st.pop_accept()
        else:
            st.pop_reject()  # reject_frame -> EM:161
        return status

    def end_tx(self):
        st = self.state
        massert(st.version_ == 0 and not st.dirty_, "ET: version 0 at end")
        for a, vs in st.current_.items():  # BS:200-201
            massert(vs.size() == 1 and vs.version() == 0, "BS:200-201")
        # BS:194-250 merges account_ and storage_ only; transient_storage_ is not merged.
        bs = {}
        for a in set(st.original_) | set(st.current_):
            r = st.recent_account_state(a)
            bs[a] = (r.balance, dict(r.storage_))
        return bs

    # observation interface
    def tload(self, a, k):
        return self.state.get_transient_storage(a, k)

    def tstore(self, a, k, v):
        self.state.set_transient_storage(a, k, v)

    def sload(self, a, k):
        return self.state.get_storage(a, k)

    def sstore(self, a, k, v):
        self.state.set_storage(a, k, v)

    def balance(self, a):
        return self.state.get_balance(a)


class RefHost:
    """EIP-1153 reference: a journal of every transient write, storage write and balance change;
    a frame that does not end in success (revert, exceptional halt, out of gas) rolls the journal
    back to its entry snapshot.  Transient storage is discarded at the end of the transaction."""

    def __init__(self, block_state, faults=frozenset()):
        self.bal = {a: b for a, (b, _) in block_state.items()}
        self.stor = {(a, k): v for a, (_, s) in block_state.items() for k, v in s.items()}
        self.tr = {}
        self.journal = []
        self.snaps = []
        self.faults = faults

    def begin_frame(self, msg):
        self.snaps.append(len(self.journal))
        if msg["value"]:
            if self.bal.get(msg["sender"], 0) < msg["value"]:
                self._revert()
                return INSUFFICIENT
            self._setbal(msg["sender"], self.bal.get(msg["sender"], 0) - msg["value"])
            self._setbal(msg["recipient"], self.bal.get(msg["recipient"], 0) + msg["value"])
        return None

    def _revert(self):
        snap = self.snaps.pop()
        while len(self.journal) > snap:
            kind, key, prev = self.journal.pop()
            d = {"t": self.tr, "s": self.stor, "b": self.bal}[kind]
            if prev is None:
                d.pop(key, None)
            else:
                d[key] = prev

    def end_frame(self, msg, status):
        if status == SUCCESS or ("ref_keep_oog" in self.faults and status == OOG):
            self.snaps.pop()
        else:
            self._revert()
        return status

    def _setbal(self, a, v):
        self.journal.append(("b", a, self.bal.get(a)))
        self.bal[a] = v

    def end_tx(self):
        assert not self.snaps
        self.tr = {}
        out = {}
        for a in set(self.bal) | {a for a, _ in self.stor}:
            out[a] = (self.bal.get(a, 0), {k: v for (b, k), v in self.stor.items() if b == a})
        return out

    def tload(self, a, k):
        return self.tr.get((a, k), 0)

    def tstore(self, a, k, v):
        self.journal.append(("t", (a, k), self.tr.get((a, k))))
        self.tr[(a, k)] = v

    def sload(self, a, k):
        return self.stor.get((a, k), 0)

    def sstore(self, a, k, v):
        self.journal.append(("s", (a, k), self.stor.get((a, k))))
        self.stor[(a, k)] = v

    def balance(self, a):
        return self.bal.get(a, 0)
