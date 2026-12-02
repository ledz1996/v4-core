"""Executable port of Monad's optimistic-execution merge path (cycle 051).

Extends cycles/050/monad-frame-rollback-pop-reject/harness/monad_state_port.py: the VersionStack
port below is that file's VersionStack (VS:26-112), rechecked line by line against
version_stack.hpp at the same commit.  New here: Account values (balance, nonce, code_hash,
incarnation), OriginalAccountState with the RELAXED MERGE fields, original_ recording for
account, storage and balance reads, BlockState read/can_merge/merge, the call-frame value
check (record_balance_constraint_for_debit), try_fix_account_mismatch, and the
execute / can_merge / merge / retry driver of execute_transaction.cpp:458-499.

Source: category-labs/monad @ 2690448babbf78f664611aa7c4382446ad1a174e, fetched this cycle into
  ../src/m/ (raw.githubusercontent.com) and ../src/clone/ (blobless fetch of that commit).
  BS  = category/execution/ethereum/state2/block_state.cpp
  ST  = category/execution/ethereum/state3/state.cpp
  AS  = category/execution/ethereum/state3/account_state.hpp
  VS  = category/execution/ethereum/state3/version_stack.hpp
  EM  = category/execution/ethereum/execute_message.cpp
  ET  = category/execution/ethereum/execute_transaction.cpp
  ENV = category/vm/runtime/environment.cpp (selfbalance -> host get_balance)
  EH  = category/execution/ethereum/evmc_host.cpp (get_balance -> State::get_balance)

Faults (negative controls) are named strings in `faults`; with an empty set the port follows
the source.
"""

from collections import namedtuple
import copy

NULL_HASH = "null"
Account = namedtuple("Account", "balance nonce code_hash incarnation")


def is_dead(a):  # core/account.hpp is_dead: !account || (balance==0 && nonce==0 && code==NULL)
    return a is None or (a.balance == 0 and a.nonce == 0 and a.code_hash == NULL_HASH)


class MonadAssert(Exception):
    pass


def massert(c, what):
    if not c:
        raise MonadAssert(what)


# Branch table: every branch site of can_merge, merge, try_fix_account_mismatch and
# record_balance_constraint_for_debit, with its C++ condition text.  trace() refuses a tag
# that is not here; transcription_check.py compares this table with conditions extracted from
# the C++ text, and coverage of both outcomes with the enumeration's traces.
BRANCHES = {
    "BlockState::can_merge": [
        ("BS:167", "account != it->second.account.second"),
        ("BS:171", "!state.try_fix_account_mismatch( address, it->second.account.second)"),
        ("BS:179", "it->second.storage.find(it2, key)"),
        ("BS:180", "value != it2->second.second"),
        ("BS:185", "value"),
    ],
    "BlockState::merge": [
        ("BS:204", "account.has_value()"),
        ("BS:212", "it == code.end()"),
        ("BS:226", "account.has_value()"),
        ("BS:229", "it->second.storage.find(it2, key)"),
        ("BS:239", "it->second.account.first.has_value()"),
        ("BS:242", "inserted"),
    ],
    "State::try_fix_account_mismatch": [
        ("ST:658", "is_dead(original)"),
        ("ST:661", "is_dead(actual)"),
        ("ST:664", "original->code_hash != actual->code_hash"),
        ("ST:667", "original->incarnation != actual->incarnation"),
        ("ST:670", "original->nonce != actual->nonce"),
        ("ST:675", "!relaxed_validation_"),
        ("ST:678", "original_state.validate_exact_balance()"),
        ("ST:682", "actual->balance < original_state.min_balance()"),
        ("ST:687", "current_it != current_.end()"),
        ("ST:691", "!recent"),
        ("ST:694", "actual->balance > original->balance"),
    ],
    "State::record_balance_constraint_for_debit": [
        ("ST:724", "balance >= debit"),
        ("ST:729", "original_balance > diff"),
    ],
}
# Functions called inside each body (identifiers followed by '('), as the port calls them.
CALLS = {
    "BlockState::can_merge": ["MONAD_ASSERT", "original", "find", "try_fix_account_mismatch"],
    "BlockState::merge": ["MONAD_ASSERT", "current", "size", "version", "recent", "has_value",
                          "insert", "value", "code", "find", "end", "emplace", "intercode",
                          "try_emplace", "clear", "make_pair"],
    "State::try_fix_account_mismatch": ["find", "end", "MONAD_ASSERT", "is_dead", "size",
                                        "recent", "set_validate_exact_balance", "min_balance",
                                        "validate_exact_balance"],
    "State::record_balance_constraint_for_debit": ["recent_account", "has_value",
                                                   "original_account_state", "set_min_balance",
                                                   "set_validate_exact_balance"],
}
_TAGS = {t for fn in BRANCHES.values() for t, _ in fn}
TRACE = None  # set to a set() to collect (tag, outcome)


def trace(tag, outcome):
    assert tag in _TAGS, tag
    if TRACE is not None:
        TRACE.add((tag, bool(outcome)))
    return outcome


# ---------------------------------------------------------------- AS:49-155
class AccountState:
    """account_ (AS:56), storage_ (AS:69), transient_storage_ (AS:70); touched flag from
    AccountSubstate (account_substate.hpp).  immer maps are persistent; copies never alias."""

    def __init__(self, account, storage=None, transient=None, touched=False):
        self.account_ = account
        self.storage_ = dict(storage or {})
        self.transient_storage_ = dict(transient or {})
        self.touched = touched

    def copy(self):  # AS:93 copy ctor (slices OriginalAccountState to AccountState at ST:80)
        return AccountState(self.account_, self.storage_, self.transient_storage_, self.touched)

    def set_storage(self, key, value, original_value):  # AS:135-149, account_state.cpp:23-71
        st = dict(self.storage_)
        st[key] = value
        self.storage_ = st


# ---------------------------------------------------------------- AS:159-213
class OriginalAccountState(AccountState):
    def __init__(self, account):  # AS:168-176
        super().__init__(account)
        self.validate_exact_balance_ = False  # AS:164
        self.min_balance_ = 0  # AS:165

    def validate_exact_balance(self):  # AS:178-181
        return self.validate_exact_balance_

    def min_balance(self):  # AS:183-186
        return self.min_balance_

    def set_validate_exact_balance(self):  # AS:188-191
        self.validate_exact_balance_ = True

    def get_balance_pessimistic(self):  # AS:193-200
        self.set_validate_exact_balance()
        return self.account_.balance if self.account_ is not None else 0

    def set_min_balance(self, value):  # AS:205-212
        massert(self.account_ is not None, "AS:207")
        massert(self.account_.balance >= value, "AS:208")
        if value > self.min_balance_:
            self.min_balance_ = value


# ---------------------------------------------------------------- VS:26-112 (from cycle 050)
class VersionStack:
    def __init__(self, value, version=0):  # VS:32-35
        self.stack_ = [(version, value)]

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
            self.stack_.append((version, self.stack_[-1][1].copy()))
        return self.stack_[-1][1]

    def pop_accept(self, version):  # VS:80-97
        massert(version, "VS:82")
        size = len(self.stack_)
        massert(size, "VS:85")
        if version == self.stack_[-1][0]:
            if size > 1 and self.stack_[size - 2][0] + 1 == self.stack_[size - 1][0]:
                self.stack_[size - 2] = (self.stack_[size - 2][0], self.stack_[size - 1][1])
                self.stack_.pop()
            else:
                self.stack_[-1] = (version - 1, self.stack_[-1][1])

    def pop_reject(self, version):  # VS:99-111
        massert(version, "VS:101")
        massert(len(self.stack_), "VS:104")
        if version == self.stack_[-1][0]:
            self.stack_.pop()
        return len(self.stack_) == 0


# ---------------------------------------------------------------- BS
class BlockState:
    """state_: address -> {'account': [first, second], 'storage': {key: [first, second]}}
    (StateDeltas, state_deltas.hpp).  db: block-start accounts and storage (Db).  `peers` is the
    list of BlockState objects that stand for the one shared state_ at different merge prefixes
    (see enumerate_blocks.py); an emplace of a database value is applied to every peer that
    lacks the entry, as the single shared state_ would hold it."""

    def __init__(self, db_accounts, db_storage, faults=frozenset(), peers=None):
        self.db_accounts = db_accounts
        self.db_storage = db_storage
        self.state_ = {}
        self.faults = faults
        self.peers = peers if peers is not None else [self]
        self.self_destruct_storage_reads_ = {}

    def snapshot(self):
        b = BlockState(self.db_accounts, self.db_storage, self.faults, self.peers)
        b.state_ = copy.deepcopy(self.state_)
        b.self_destruct_storage_reads_ = copy.deepcopy(self.self_destruct_storage_reads_)
        self.peers.append(b)
        return b

    def read_account(self, address):  # BS:58-78
        if address in self.state_:
            return self.state_[address]["account"][1]  # BS:64-66
        result = self.db_accounts.get(address)  # BS:70
        for p in self.peers:  # BS:72-75 emplace (shared map)
            if address not in p.state_:
                p.state_[address] = {"account": [result, result], "storage": {}}
        return self.state_[address]["account"][1]

    def read_storage(self, address, incarnation, key):  # BS:80-127
        massert(address in self.state_, "BS:88")
        ent = self.state_[address]
        account = ent["account"][1]
        if account is None or incarnation != account.incarnation:  # BS:90
            return 0
        if key in ent["storage"]:  # BS:96
            return ent["storage"][key][1]
        orig = ent["account"][0]
        read = orig is not None and incarnation == orig.incarnation  # BS:101
        result = self.db_storage.get((address, key), 0) if read else 0  # BS:108-109
        for p in self.peers:  # BS:114-125
            e = p.state_.get(address)
            if e is None:
                continue
            a = e["account"][1]
            if a is None or incarnation != a.incarnation:
                continue
            if key not in e["storage"]:
                e["storage"][key] = [result, result]
        if key in ent["storage"]:
            return ent["storage"][key][1]
        return result

    def can_merge(self, state):  # BS:156-192
        for address, account_state in state.original().items():  # BS:160
            account = account_state.account_
            storage = account_state.storage_
            massert(address in self.state_, "BS:166")
            it = self.state_[address]
            if trace("BS:167", account != it["account"][1]):
                if trace("BS:171", not state.try_fix_account_mismatch(address, it["account"][1])):
                    return False
            if "cm_no_storage" in self.faults:
                continue
            for key, value in storage.items():  # BS:177
                if trace("BS:179", key in it["storage"]):
                    if trace("BS:180", value != it["storage"][key][1]):
                        return False
                else:
                    if trace("BS:185", value != 0):
                        return False
        return True

    def merge(self, state):  # BS:194-251
        current = state.current()
        for address, stack in current.items():  # BS:199-207
            massert(stack.size() == 1, "BS:200")
            massert(stack.version() == 0, "BS:201")
            trace("BS:204", stack.recent().account_ is not None)
        # BS:209-216 code: no code is created in these programs; the loop runs with every
        # code hash absent from state.code_ (BS:212 continue).
        for _ in [a for a, s in current.items() if s.recent().account_ is not None]:
            trace("BS:212", True)
        for address, stack in current.items():  # BS:219
            account_state = stack.recent()
            account = account_state.account_
            storage = account_state.storage_
            massert(address in self.state_, "BS:224")
            it = self.state_[address]
            it["account"][1] = account  # BS:225
            if trace("BS:226", account is not None):
                for key, value in storage.items():
                    if trace("BS:229", key in it["storage"]):
                        it["storage"][key][1] = value  # BS:230
                    else:
                        it["storage"][key] = [0, value]  # BS:233-234
            else:
                if trace("BS:239", it["account"][0] is not None):
                    inserted = address not in self.self_destruct_storage_reads_
                    if trace("BS:242", inserted):
                        self.self_destruct_storage_reads_[address] = set(it["storage"])
                it["storage"].clear()  # BS:248

    def world(self):
        """Final accounts and storage after the block: second values over the database."""
        accts = dict(self.db_accounts)
        stor = dict(self.db_storage)
        for a, e in self.state_.items():
            accts[a] = e["account"][1]
            if e["account"][1] is None:
                for (b, k) in list(stor):
                    if b == a:
                        del stor[(b, k)]
            for k, (_, v) in e["storage"].items():
                stor[(a, k)] = v
        return accts, stor


# ---------------------------------------------------------------- ST
class State:
    def __init__(self, block_state, incarnation, relaxed_validation=False, faults=frozenset()):
        # ST:93-101
        self.block_state_ = block_state
        self.incarnation_ = incarnation
        self.relaxed_validation_ = relaxed_validation
        self.faults = faults
        self.original_ = {}
        self.current_ = {}
        self.dirty_ = []
        self.version_ = 0

    def original(self):  # ST:103-106
        return self.original_

    def current(self):  # ST:108-111
        return self.current_

    def original_account_state(self, a):  # ST:51-60
        if a not in self.original_:
            self.original_[a] = OriginalAccountState(self.block_state_.read_account(a))
        return self.original_[a]

    def recent_account_state(self, a):  # ST:62-71
        if a in self.current_:
            return self.current_[a].recent()
        return self.original_account_state(a)

    def current_account_state(self, a):  # ST:73-86
        if a not in self.current_:
            acc = self.original_account_state(a)
            self.current_[a] = VersionStack(acc.copy(), self.version_)  # ST:80
        if self.dirty_:
            self.dirty_[-1].add(a)
        return self.current_[a].current(self.version_)

    def recent_account(self, a):  # ST:188-191
        return self.recent_account_state(a).account_

    def push(self):  # ST:126-132
        massert(len(self.dirty_) == self.version_, "ST:128")
        self.version_ += 1
        self.dirty_.append(set())

    def pop_accept(self):  # ST:134-153
        massert(self.version_, "ST:136")
        accounts = self.dirty_.pop()
        for a in sorted(accounts):
            massert(a in self.current_, "ST:143")
            self.current_[a].pop_accept(self.version_)
            if self.dirty_:
                self.dirty_[-1].add(a)
        self.version_ -= 1

    def pop_reject(self):  # ST:155-181
        massert(self.version_, "ST:157")
        removals = []
        accounts = self.dirty_.pop()
        for a in sorted(accounts):
            massert(a in self.current_, "ST:165")
            if self.current_[a].pop_reject(self.version_):
                removals.append(a)
        for a in removals:
            del self.current_[a]
        self.version_ -= 1

    def set_original_nonce(self, a, nonce):  # ST:193-201
        s = self.original_account_state(a)
        acct = s.account_ if s.account_ is not None else Account(0, 0, NULL_HASH, (0, 0))
        s.account_ = acct._replace(nonce=nonce)

    def get_nonce(self, a):  # ST:224-231
        acct = self.recent_account(a)
        return acct.nonce if acct is not None else 0

    def set_nonce(self, a, nonce):  # ST:334-341
        s = self.current_account_state(a)
        if s.account_ is None:
            s.account_ = Account(0, 0, NULL_HASH, self.incarnation_)
        s.account_ = s.account_._replace(nonce=nonce)

    def get_balance(self, a):  # ST:233-241  (BALANCE via EH:83-88; SELFBALANCE via ENV:55-58)
        acct = self.recent_account(a)
        if "balance_read_relaxed" not in self.faults:
            self.original_account_state(a).set_validate_exact_balance()  # ST:236
        return acct.balance if acct is not None else 0

    def get_original_balance(self, a):  # ST:243-246
        return self.original_account_state(a).get_balance_pessimistic()

    def get_storage(self, a, key):  # ST:272-320
        if a not in self.current_:
            massert(a in self.original_, "ST:277")
            s = self.original_[a]
            massert(s.account_ is not None, "ST:280")
            if key in s.storage_:
                return s.storage_[key]
            v = self.block_state_.read_storage(a, s.account_.incarnation, key)
            s.storage_ = {**s.storage_, key: v}
            return v
        s = self.current_[a].recent()
        massert(s.account_ is not None, "ST:295")
        if key in s.storage_:
            return s.storage_[key]
        o = self.original_[a]
        if o.account_ is None or s.account_.incarnation != o.account_.incarnation:
            return 0  # ST:304-308
        if key in o.storage_:
            return o.storage_[key]
        v = self.block_state_.read_storage(a, s.account_.incarnation, key)
        o.storage_ = {**o.storage_, key: v}
        return v

    def get_transient_storage(self, a, key):  # ST:322-326
        return self.recent_account_state(a).transient_storage_.get(key, 0)

    def set_transient_storage(self, a, key, value):  # ST:406-410
        s = self.current_account_state(a)
        t = dict(s.transient_storage_)
        t[key] = value
        s.transient_storage_ = t

    def add_to_balance(self, a, delta):  # ST:343-359
        s = self.current_account_state(a)
        if s.account_ is None:
            s.account_ = Account(0, 0, NULL_HASH, self.incarnation_)
        massert(2 ** 256 - 1 - delta >= s.account_.balance, "ST:351 balance overflow")
        s.account_ = s.account_._replace(balance=s.account_.balance + delta)
        s.touched = True

    def subtract_from_balance(self, a, delta):  # ST:361-375
        s = self.current_account_state(a)
        if s.account_ is None:
            s.account_ = Account(0, 0, NULL_HASH, self.incarnation_)
        massert(delta <= s.account_.balance, "ST:370 balance underflow")
        s.account_ = s.account_._replace(balance=s.account_.balance - delta)
        s.touched = True

    def set_storage(self, a, key, value):  # ST:377-404
        s = self.current_account_state(a)
        massert(s.account_ is not None, "ST:382")
        o = self.original_account_state(a)
        if key in o.storage_:
            original_value = o.storage_[key]
        else:
            original_value = self.block_state_.read_storage(a, s.account_.incarnation, key)
            o.storage_ = {**o.storage_, key: original_value}
        s.set_storage(key, value, original_value)

    def destruct_touched_dead(self):  # ST:504-521
        massert(self.version_ == 0, "ST:506")
        for a, stack in self.current_.items():
            s = stack.current(0)
            if s.touched and is_dead(s.account_):
                s.account_ = None

    def try_fix_account_mismatch(self, address, actual):  # ST:650-710
        massert(address in self.original_, "ST:654")
        original_state = self.original_[address]
        original = original_state.account_
        if trace("ST:658", is_dead(original)):
            return False
        if trace("ST:661", is_dead(actual)):
            return False
        if trace("ST:664", original.code_hash != actual.code_hash):
            return False
        if trace("ST:667", original.incarnation != actual.incarnation):
            return False
        if trace("ST:670", original.nonce != actual.nonce):
            return False
        massert(original.balance != actual.balance, "ST:673")
        if trace("ST:675", not self.relaxed_validation_):
            return False
        if trace("ST:678", original_state.validate_exact_balance()):
            return False
        if "no_min_balance" not in self.faults:
            if trace("ST:682", actual.balance < original_state.min_balance()):
                return False
        if trace("ST:687", address in self.current_):
            stack = self.current_[address]
            massert(stack.size() == 1, "ST:688")
            recent_state = stack.recent()
            recent = recent_state.account_
            if trace("ST:691", recent is None):
                return False
            if trace("ST:694", actual.balance > original.balance):
                recent_state.account_ = recent._replace(
                    balance=recent.balance + (actual.balance - original.balance))
            else:
                massert(recent.balance >= original.balance - actual.balance, "ST:698")
                recent_state.account_ = recent._replace(
                    balance=recent.balance - (original.balance - actual.balance))
        original_state.account_ = original._replace(balance=actual.balance)  # ST:703
        original_state.set_validate_exact_balance()  # ST:708
        return True

    def record_balance_constraint_for_debit(self, address, debit):  # ST:712-742
        account = self.recent_account(address)
        balance = account.balance if account is not None else 0
        original_state = self.original_account_state(address)
        if trace("ST:724", balance >= debit):
            diff = balance - debit
            original = original_state.account_
            original_balance = original.balance if original is not None else 0
            if trace("ST:729", original_balance > diff):
                original_state.set_min_balance(original_balance - diff)
            return True
        original_state.set_validate_exact_balance()  # ST:740
        return False


# ---------------------------------------------------------------- EM / ET
class Revert(Exception):
    pass


class MonadHost:
    """Call frames: pre_call (EM:108-140) with sender_has_balance (EM:48-55) and
    transfer_balances (EM:57-66); post_call accept on success, reject otherwise (EM:164-180)."""

    def __init__(self, state):
        self.state = state

    def call(self, sender, to, value, body, static=False):
        st = self.state
        st.push()  # EM:112
        if not st.record_balance_constraint_for_debit(sender, value):  # EM:117
            st.pop_reject()  # EM:120
            return False
        if not static:
            st.subtract_from_balance(sender, value)  # EM:63
            st.add_to_balance(to, value)  # EM:64
        else:
            st.current_account_state(to).touched = True  # EM:134-137
        acct = st.recent_account(to)  # code load (get_code, ST:534-541)
        massert(True, "code")
        try:
            if body is not None and acct is not None and acct.code_hash != NULL_HASH:
                body(self)
        except Revert:
            st.pop_reject()
            return False
        st.pop_accept()
        return True

    def sload(self, a, k):
        return self.state.get_storage(a, k)

    def sstore(self, a, k, v):
        self.state.set_storage(a, k, v)

    def tload(self, a, k):
        return self.state.get_transient_storage(a, k)

    def tstore(self, a, k, v):
        self.state.set_transient_storage(a, k, v)

    def balance(self, a):  # BALANCE (EH:83-88) / SELFBALANCE (ENV:55-58) -> ST:233-241
        if "opcode_balance_relaxed" in self.state.faults:  # negative control: ST:236 skipped
            acct = self.state.recent_account(a)  # for opcode reads only
            return acct.balance if acct is not None else 0
        return self.state.get_balance(a)


def execute_impl2(state, tx, beneficiary):
    """ET:330-369 + ExecuteTransactionNoValidation (ET:231-...) reduced to: validate (sender
    balance via State::get_balance, validate_monad_transaction.cpp:49; nonce), irrevocable_change
    (ET:65-85, gas price 0), depth-0 message.  Returns ('ok', status) or ('err', reason)."""
    s = tx["sender"]
    bal = state.get_balance(s)
    if state.get_nonce(s) != tx["nonce"] or bal < tx["value"]:
        state.original_account_state(s).set_validate_exact_balance()  # ET:344
        return ("err", "validate")
    state.set_nonce(s, state.get_nonce(s) + 1)  # ET:71-74
    state.subtract_from_balance(s, 0)  # ET:84 (upfront cost 0)
    host = MonadHost(state)
    ok = host.call(s, tx["to"], tx["value"], tx["body"])
    return ("ok", ok)


def execute_final(state, beneficiary):  # ET:372-435 (gas price 0)
    state.add_to_balance(beneficiary["sender"], 0)  # ET:389 refund
    state.add_to_balance(beneficiary["coinbase"], 0)  # ET:410 reward
    state.destruct_touched_dead()  # ET:415


def execute_transaction(tx, i, block_state_first, block_state_live, relaxed, faults, coinbase):
    """ET:438-500.  block_state_first: the view the optimistic execution reads (see
    enumerate_blocks.py); block_state_live: the shared state after transactions 0..i-1."""
    inc = (1, i + 1)
    state = State(block_state_first, inc, relaxed, faults)  # ET:458
    state.set_original_nonce(tx["sender"], tx["nonce"])  # ET:459
    result = execute_impl2(state, tx, None)  # ET:464
    state.block_state_ = block_state_live  # ET:468 prev_ wait: merge-time reads use live
    if block_state_live.can_merge(state):  # ET:471
        if result[0] == "err":
            return ("invalid", False)
        execute_final(state, {"sender": tx["sender"], "coinbase": coinbase})  # ET:475
        block_state_live.merge(state)  # ET:476
        return (result[1], False)
    state = State(block_state_live, inc, relaxed, faults)  # ET:484
    result = execute_impl2(state, tx, None)  # ET:489
    massert(block_state_live.can_merge(state), "ET:491 block state cannot be merged")
    if result[0] == "err":
        return ("invalid", True)
    execute_final(state, {"sender": tx["sender"], "coinbase": coinbase})
    block_state_live.merge(state)
    return (result[1], True)
