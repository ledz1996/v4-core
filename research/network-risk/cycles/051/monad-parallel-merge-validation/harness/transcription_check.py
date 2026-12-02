"""Mechanical cross-check of the port against the C++ text.

1. Extract from the C++ files the body of BlockState::can_merge, BlockState::merge,
   State::try_fix_account_mismatch and State::record_balance_constraint_for_debit; list every
   `if (...)` condition with its line number and every called identifier.
2. Compare with monad_merge_port.BRANCHES (line tag + condition text) and CALLS.
3. Run cases through the port with tracing on, and for every branch tag record one case that
   takes it and one that does not (or say that none of the cases reaches that outcome).

usage: python3 -I transcription_check.py BLOCK_STATE_CPP STATE_CPP [--out FILE]
The C++ files are read as text only.
"""
import itertools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monad_merge_port as M
import enumerate_blocks as E

KEYWORDS = {"if", "for", "while", "return", "switch", "sizeof", "else"}


def body_of(text, qualname):
    m = re.search(r"\b" + re.escape(qualname) + r"\s*\(", text)
    if not m:
        return None, None
    i = text.index("{", m.end())
    depth, j = 0, i
    while True:
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                break
        j += 1
    return i, text[i:j + 1]


def strip_comments(s):
    return re.sub(r"//[^\n]*", lambda m: " " * len(m.group(0)), s)


def norm(s):
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    m = re.fullmatch(r"MONAD_(UN)?LIKELY\((.*)\)", s)
    return m.group(2) if m else s


def extract(text, qualname, prefix):
    start, body = body_of(text, qualname)
    if body is None:
        return None
    body = strip_comments(body)
    base_line = text.count("\n", 0, start) + 1
    conds = []
    for m in re.finditer(r"\bif\s*\(", body):
        k = m.end()
        depth = 1
        while depth:
            if body[k] == "(":
                depth += 1
            elif body[k] == ")":
                depth -= 1
            k += 1
        cond = norm(body[m.end():k - 1])
        line = base_line + body.count("\n", 0, m.start())
        conds.append(("%s:%d" % (prefix, line), cond))
    calls = sorted({c for c in re.findall(r"\b([A-Za-z_]\w*)\s*\(", body)} - KEYWORDS)
    return conds, calls


def compare(bs_text, st_text):
    out = {}
    ok = True
    for fn, (text, prefix) in {
        "BlockState::can_merge": (bs_text, "BS"),
        "BlockState::merge": (bs_text, "BS"),
        "State::try_fix_account_mismatch": (st_text, "ST"),
        "State::record_balance_constraint_for_debit": (st_text, "ST"),
    }.items():
        ex = extract(text, fn, prefix)
        if ex is None:
            out[fn] = dict(error="function not found")
            ok = False
            continue
        conds, calls = ex
        port = [(t, norm(c)) for t, c in M.BRANCHES[fn]]
        miss_in_port = [c for c in conds if c not in port]
        extra_in_port = [c for c in port if c not in conds]
        calls_missing = sorted(set(calls) - set(M.CALLS[fn]))
        calls_extra = sorted(set(M.CALLS[fn]) - set(calls))
        good = not (miss_in_port or extra_in_port or calls_missing or calls_extra)
        ok &= good
        out[fn] = dict(match=good, cpp_branches=conds, cpp_calls=calls,
                       branches_missing_in_port=miss_in_port,
                       branches_in_port_not_in_cpp=extra_in_port,
                       calls_missing_in_port=calls_missing, calls_in_port_not_in_cpp=calls_extra)
    return ok, out


def coverage():
    """One case per branch outcome, from 2-transaction blocks of both menus, both merge modes."""
    first = {}
    for menu_name in ("main", "aux"):
        menu = E.menu_main() if menu_name == "main" else E.menu_aux()
        for relaxed in (0, 1):
            for names in itertools.product(sorted(menu), repeat=2):
                names = list(names)
                stack = [[]]
                while stack:
                    ch = stack.pop()
                    M.TRACE = set()
                    try:
                        E.run_monad(names, menu, ch, bool(relaxed), frozenset())
                    except E.NeedChoice as e:
                        for c in range(e.hi, e.lo - 1, -1):
                            stack.append(ch + [c])
                        continue
                    for tag in M.TRACE:
                        first.setdefault("%s=%s" % tag, dict(menu=menu_name, block=names,
                                                              schedule=ch, relaxed=relaxed))
    M.TRACE = None
    table = {}
    for fn, br in M.BRANCHES.items():
        for tag, cond in br:
            table[tag] = {str(v): first.get("%s=%s" % (tag, v)) for v in (True, False)}
    return table


def main():
    bs_path, st_path = sys.argv[1], sys.argv[2]
    bs_text = open(bs_path).read()
    st_text = open(st_path).read()
    ok, cmp_ = compare(bs_text, st_text)
    res = dict(block_state_cpp=bs_path, state_cpp=st_path, transcription_match=ok, detail=cmp_)
    if "--no-coverage" not in sys.argv:
        res["coverage"] = coverage()
    print(json.dumps(dict(transcription_match=ok, mismatches={
        k: {kk: vv for kk, vv in v.items() if kk.startswith(("branches_", "calls_")) and vv}
        for k, v in cmp_.items()}), indent=1))
    if "--out" in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1, default=str)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
