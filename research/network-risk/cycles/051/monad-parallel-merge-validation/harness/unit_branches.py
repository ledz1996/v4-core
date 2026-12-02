"""Direct unit cases for branch outcomes that no PoolManager-shaped block reaches (account
absent/dead, code or incarnation changed, deleted account at merge, storage key unknown to the
block state).  Each case states the outcome the C++ text gives and checks the port's return value
and trace.  usage: python3 -I unit_branches.py [OUT]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monad_merge_port as M
from monad_merge_port import Account, BlockState, State

A = lambda bal, nonce=1, code="c", inc=(0, 0): Account(bal, nonce, code, inc)


def fresh(accts, stor=None):
    return BlockState(dict(accts), dict(stor or {}))


def case_try_fix(orig, actual, relaxed=True, exact=False, minb=0, recent="same"):
    bs = fresh({"X": orig})
    st = State(bs, (1, 1), relaxed)
    st.original_account_state("X")
    if exact:
        st.original_["X"].set_validate_exact_balance()
    st.original_["X"].min_balance_ = minb
    if recent != "absent":
        s = st.current_account_state("X")
        if recent is None:
            s.account_ = None
    bs.state_["X"]["account"][1] = actual
    return st.try_fix_account_mismatch("X", actual), st


CASES = []


def check(label, tag, outcome, got, want):
    CASES.append(dict(label=label, tag=tag, outcome=outcome, port=got, cpp=want, ok=got == want))


def main():
    M.TRACE = set()
    r, _ = case_try_fix(None, A(5))
    check("original absent", "ST:658", True, r, False)
    r, _ = case_try_fix(A(5), None)
    check("actual absent", "ST:661", True, r, False)
    r, _ = case_try_fix(A(5), A(6, code="d"))
    check("code hash differs", "ST:664", True, r, False)
    r, _ = case_try_fix(A(5), A(6, inc=(1, 1)))
    check("incarnation differs", "ST:667", True, r, False)
    r, _ = case_try_fix(A(5), A(6), recent=None)
    check("recent account deleted", "ST:691", True, r, False)
    r, st = case_try_fix(A(5), A(9), recent="absent")
    check("no current entry: only original adjusted", "ST:687", False,
          (r, st.original_["X"].account_.balance, st.original_["X"].validate_exact_balance()),
          (True, 9, True))
    r, st = case_try_fix(A(5), A(9))
    check("current adjusted by +4", "ST:694", True,
          (r, st.current_["X"].recent().account_.balance), (True, 9))
    r, _ = case_try_fix(A(5), A(9), exact=True)
    check("exact balance demanded", "ST:678", True, r, False)
    r, _ = case_try_fix(A(9), A(5), minb=6)
    check("actual below min_balance", "ST:682", True, r, False)
    r, _ = case_try_fix(A(9), A(5), relaxed=False)
    check("relaxed validation off (production ctor ET:458)", "ST:675", True, r, False)

    # can_merge storage branches
    bs = fresh({"X": A(5)})
    st = State(bs, (1, 1))
    st.original_account_state("X")
    st.original_["X"].storage_ = {"k": 0}
    check("key unknown to block state, original value 0", "BS:185", False, bs.can_merge(st), True)
    st.original_["X"].storage_ = {"k": 7}
    check("key unknown to block state, original value nonzero", "BS:185", True, bs.can_merge(st), False)

    # merge of a deleted account that existed at block start
    bs = fresh({"X": A(5)}, {("X", "k"): 3})
    st = State(bs, (1, 1))
    st.original_account_state("X")
    st.get_storage("X", "k")
    st.current_account_state("X").account_ = None
    bs.merge(st)
    check("deleted account: storage cleared, reads recorded", "BS:239", True,
          (bs.state_["X"]["account"][1], bs.state_["X"]["storage"], sorted(bs.self_destruct_storage_reads_["X"])),
          (None, {}, ["k"]))
    st2 = State(bs, (1, 2))
    st2.original_account_state("X")
    st2.current_account_state("X").account_ = None
    bs.merge(st2)
    check("second deletion: reads not re-recorded", "BS:242", False,
          sorted(bs.self_destruct_storage_reads_["X"]), ["k"])
    bs = fresh({})
    st = State(bs, (1, 1))
    st.original_account_state("Y")
    st.current_account_state("Y")
    bs.merge(st)
    check("account absent at block start and after", "BS:239", False, bs.state_["Y"]["account"], [None, None])
    cov = sorted([list(x) for x in M.TRACE])
    ok = all(c["ok"] for c in CASES)
    res = dict(ok=ok, cases=CASES, trace=cov)
    print(json.dumps(dict(ok=ok, n=len(CASES), failed=[c for c in CASES if not c["ok"]]), indent=1))
    if len(sys.argv) > 1:
        json.dump(res, open(sys.argv[1], "w"), indent=1, default=str)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
