#!/bin/sh
# Step 3: the researcher's four layers run on one fault copy of pyevm.py. Their scripts are run through symlinks so that
# every file they write lands in this verify directory.
cd /home/user/v4-core/research/network-risk/cycles/040/theme-reference-outside-oracles.verify
C=/tmp/claude-0/-home-user-v4-core/0b315df9-4a6b-5032-a881-24bad3c79fc5/scratchpad/tro_pyevm_FV.py
python3 their_scripts/vmtests.py --evm $C --out out/step3/FV.vmtests.json > out/step3/FV.vmtests.log 2>&1
python3 their_scripts/battery_local.py --engine pyevm --evm $C --out out/step3/FV.battery.json > out/step3/FV.battery.log 2>&1
python3 their_scripts/run_all.py out/step3/FV.statetests.json --evm $C --files out/step3/subset.json --timeout 120 > out/step3/FV.statetests.log 2>&1
python3 their_scripts/run_step_all.py out/step3/FV.stepcompare.json --evm $C --files out/step3/subset.json --gasfeed --timeout 300 > out/step3/FV.stepcompare.log 2>&1
echo done > out/step3/FV.done
