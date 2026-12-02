#!/bin/sh
# Run from the unit directory: sh harness/run_all.sh   (deterministic; no random seeds used)
set -e
H=harness; R=results; S=src/m/category/execution/ethereum
E=$H/enumerate_blocks.py
for r in 0 1; do
  python3 -I $E main --len 23 --relaxed $r --out $R/main_relaxed$r.json > $R/main_relaxed$r.log
  python3 -I $E aux  --len 23 --relaxed $r --out $R/aux_relaxed$r.json  > $R/aux_relaxed$r.log
  python3 -I $E main --len 23 --relaxed $r --fault cm_no_storage --out $R/negctl_cm_no_storage_relaxed$r.json > $R/negctl_cm_no_storage_relaxed$r.log
done
python3 -I $E aux --len 23 --relaxed 1 --fault opcode_balance_relaxed --out $R/negctl_opcode_balance_relaxed.json > $R/negctl_opcode_balance_relaxed.log
python3 -I $E aux --len 23 --relaxed 1 --fault balance_read_relaxed   --out $R/negctl_balance_read_relaxed.json   > $R/negctl_balance_read_relaxed.log
python3 -I $E aux --len 23 --relaxed 1 --fault no_min_balance         --out $R/negctl_no_min_balance.json         > $R/negctl_no_min_balance.log
python3 -I $H/targeted.py $R/targeted.json > $R/targeted.log
python3 -I $H/unit_branches.py $R/unit_branches.json > $R/unit_branches.log
python3 -I $H/transcription_check.py $S/state2/block_state.cpp $S/state3/state.cpp --out $R/transcription.json > $R/transcription.log
python3 -I $H/make_cpp_mutants.py $S src/mutants
! python3 -I $H/transcription_check.py src/mutants/block_state.del_BS185.cpp $S/state3/state.cpp --no-coverage > $R/negctl_transcription_BS185.log
! python3 -I $H/transcription_check.py $S/state2/block_state.cpp src/mutants/state.del_ST678.cpp --no-coverage > $R/negctl_transcription_ST678.log
echo done > $R/run_all.done
