"""Named cases from the brief, run on the unfaulted port and on each fault.
usage: python3 -I targeted_cases.py > results/targeted_cases.txt"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from enumerate_frames import Node, differential  # noqa: E402

BS = {"EOA": (10, {}), "PM": (0, {}), "C": (0, {}), "T": (0, {}), "H": (0, {})}
ADDRS = ["C", "PM", "T", "H"]
KEYS = ["lock", "count", "cur", "delta"]

cases = {
    # 1. compiled PM frame writes (late TSTORE, e.g. Lock.sol:18 pc 9128) then Error, gas_left = 0;
    #    the failing frame is the top-level call of the transaction
    "top_level_late_tstore_error": Node("PM", "E", [("t", "lock"), ("i", "count"), ("t", "cur")]),
    "top_level_late_tstore_oog": Node("PM", "O", [("t", "lock"), ("i", "count"), ("t", "cur")]),
    # 2. callback -> PM -> token: PM.op writes deltas, calls token, then late TSTORE
    #    (CurrencyReserves.sol:22 pc 2783, NonzeroDeltaCount.sol:29 pc 12704) and exits Error;
    #    the callback swallows the failure and continues
    "nested_late_tstore_error_caught": Node("C", "S", [
        ("t", "lock"),
        ("c", Node("PM", "S", [("t", "lock"), ("c", Node("C", "S", [
            ("c", Node("PM", "E", [("i", "delta"), ("i", "count"),
                                   ("c", Node("T", "S", [("t", "delta")])),
                                   ("t", "cur"), ("i", "count")])),
            ("i", "delta")])), ("t", "lock")])),
        ("i", "count")]),
    # 3. accepted child followed by rejected sibling writing the same slot
    "accepted_then_rejected_sibling": Node("PM", "S", [
        ("c", Node("PM", "S", [("t", "delta"), ("i", "count")])),
        ("c", Node("PM", "O", [("t", "delta"), ("i", "count"), ("t", "cur")])),
        ("i", "count")]),
    # 4. rejected child then accepted sibling
    "rejected_then_accepted_sibling": Node("PM", "S", [
        ("c", Node("PM", "E", [("t", "delta"), ("i", "count")])),
        ("c", Node("PM", "S", [("t", "delta"), ("i", "count")])),
        ("i", "count")]),
    # 5. depth-4 chain, innermost hook fails after writing, outer levels succeed
    "depth4_hook_error": Node("C", "S", [("c", Node("PM", "S", [("t", "lock"), ("c", Node("C", "S", [
        ("c", Node("PM", "S", [("i", "delta"), ("c", Node("H", "E", [("t", "lock")])),
                               ("t", "cur")]))]))]))]),
    # 6. Monad reserve-balance violation of the top-level frame after a successful body
    "top_level_rbv": Node("PM", "RBV", [("t", "lock"), ("i", "count")]),
}

FAULTS = [(), ("error_accept",), ("transient_outside",), ("vs_nomerge",), ("dirty_noprop",),
          ("accept_norelabel",), ("vs_reject_always",), ("ref_keep_oog",)]

for name, root in cases.items():
    for f in FAULTS:
        r = differential(root, ADDRS, KEYS, BS, set(f))
        print(f"{name:34s} fault={','.join(f) or '-':18s} {'agree' if r is None else 'FLAG ' + repr(r)[:160]}")
