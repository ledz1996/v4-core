#!/bin/sh
# Run from the unit directory after run_all.sh: reruns the unfaulted sweeps with the final harness
# and adds the accept_norelabel / vs_reject_always controls.
set -e
H=harness/enumerate_frames.py
R=results
python3 -I $H exhaustive  --out $R/exhaustive.json   > $R/exhaustive.log
python3 -I $H exhaustive4 --out $R/exhaustive4.json  > $R/exhaustive4.log
python3 -I $H pmflow      --out $R/pmflow.json       > $R/pmflow.log
python3 -I $H random --seed 50 --n 300000 --out $R/random_s50.json > $R/random_s50.log
for f in accept_norelabel vs_reject_always; do
  python3 -I $H exhaustive --fault $f --out $R/negctl_exhaustive_$f.json > $R/negctl_exhaustive_$f.log
  python3 -I $H pmflow --n 200000 --fault $f --out $R/negctl_pmflow_$f.json > $R/negctl_pmflow_$f.log
  python3 -I $H random --seed 50 --n 20000 --fault $f --out $R/negctl_random_$f.json > $R/negctl_random_$f.log
done
python3 -I harness/targeted_cases.py > $R/targeted_cases.txt
echo done > $R/run_final.done
