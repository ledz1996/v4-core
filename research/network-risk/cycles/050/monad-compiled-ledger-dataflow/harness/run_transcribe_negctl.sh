#!/bin/bash
# Negative controls for the transcription check: mutate a copy of emitter.cpp, rerun transcribe.py, expect exit 1.
W=/home/user/v4-core/research/network-risk/cycles/050/monad-compiled-ledger-dataflow
E=/home/user/v4-core/research/network-risk/cycles/047/engine-map/src/monad-vm@2690448babba/category/vm/compiler/ir/x86/emitter.cpp
mkdir -p $W/mutants
# 1: delete the mnemonic `as_.sar(x86::rax, 63);` of the SAR fill limb (line 4996, register source)
sed '4996{/as_\.sar(x86::rax, 63);/d}' $E > $W/mutants/emitter_del_sar.cpp
diff <(cat $E) $W/mutants/emitter_del_sar.cpp | head -3
python3 -I $W/harness/transcribe.py $W/mutants/emitter_del_sar.cpp --out $W/results/transcribe_negctl_del_sar.json > /dev/null; echo "del_sar exit=$?"
# 2: change the ADD macro call site to GENERAL_BIN_INSTR(add, add) (adc->add in the C++ text)
sed '2527s/GENERAL_BIN_INSTR(add, adc)/GENERAL_BIN_INSTR(add, add)/' $E > $W/mutants/emitter_adc2add.cpp
diff <(cat $E) $W/mutants/emitter_adc2add.cpp | head -3
python3 -I $W/harness/transcribe.py $W/mutants/emitter_adc2add.cpp --out $W/results/transcribe_negctl_adc2add.json > /dev/null; echo "adc2add exit=$?"
# 3: delete `as_.vpcmpeqd(y_tmp, y_tmp, y_tmp);` in not_ (line 3085)
sed '3085{/as_\.vpcmpeqd(y_tmp, y_tmp, y_tmp);/d}' $E > $W/mutants/emitter_del_vpcmpeqd.cpp
python3 -I $W/harness/transcribe.py $W/mutants/emitter_del_vpcmpeqd.cpp --out $W/results/transcribe_negctl_del_vpcmpeqd.json > /dev/null; echo "del_vpcmpeqd exit=$?"
rm -rf $W/mutants
