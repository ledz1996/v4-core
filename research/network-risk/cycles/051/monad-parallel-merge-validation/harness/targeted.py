"""Named single cases: one block, one schedule, one fault set.  Prints Monad vs serial.
usage: python3 -I targeted.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import enumerate_blocks as E
import monad_merge_port as M

CASES = [
    # (label, menu, block, schedule, relaxed, faults)
    ("same claim burned twice (RA N6 by RA, then by RB via allowance), stale reads",
     "main", ["btA_N6", "btB_fromA_N6"], [0] * 12, 0, []),
    ("same, can_merge storage loop removed",
     "main", ["btA_N6", "btB_fromA_N6"], [0] * 12, 0, ["cm_no_storage"]),
    ("same claim burned twice, relaxed on, can_merge storage loop removed",
     "main", ["btA_N6", "btB_fromA_N6"], [0] * 12, 1, ["cm_no_storage"]),
    ("transferFrom then transfer of the same ERC-6909 balance (6 + 8 > 10)",
     "main", ["tfB_A_N6", "trA_N8"], [0] * 12, 0, []),
    ("same, can_merge storage loop removed",
     "main", ["tfB_A_N6", "trA_N8"], [0] * 12, 0, ["cm_no_storage"]),
    ("two native takes by two accounts, relaxed merge on",
     "main", ["btA_N6", "btB_N5"], [0, 0, 0, 0, 0], 1, []),
    ("mint{4} then native take, relaxed merge on",
     "main", ["mintB_N4", "btA_N6"], [0, 0, 0, 0, 0], 1, []),
    ("BALANCE(PM) observer after native take, relaxed on",
     "aux", ["btA_N6", "obs"], [0, 0, 0, 0], 1, []),
    ("same, BALANCE opcode read left relaxed",
     "aux", ["btA_N6", "obs"], [0, 0, 0, 0], 1, ["opcode_balance_relaxed"]),
    ("wallet pays twice from 6, relaxed on",
     "aux", ["payA5", "payB5"], [0, 0], 1, []),
    ("same, min_balance check removed",
     "aux", ["payA5", "payB5"], [0, 0], 1, ["no_min_balance"]),
]


def main():
    out = []
    for label, menu, block, sched, relaxed, faults in CASES:
        mn = E.menu_main() if menu == "main" else E.menu_aux()
        ser_sts, ser_w = E.run_serial(block, mn)
        rec = dict(label=label, block=block, schedule=sched, relaxed=relaxed, faults=faults,
                   serial_status=ser_sts, serial=E.invariant_view(ser_w))
        try:
            sts, retries, w = E.run_monad(block, mn, sched, bool(relaxed), frozenset(faults))
            rec.update(monad_status=sts, retries=retries, monad=E.invariant_view(w),
                       diff=E._diff(w, ser_w), equal=(sts == ser_sts and w == ser_w))
        except E.NeedChoice as e:
            rec.update(error="schedule too short: need choice %d..%d" % (e.lo, e.hi))
        except M.MonadAssert as e:
            rec.update(monad_assert=str(e), equal=False)
        out.append(rec)
        print(json.dumps(rec))
    if len(sys.argv) > 1:
        json.dump(out, open(sys.argv[1], "w"), indent=1)


if __name__ == "__main__":
    main()
