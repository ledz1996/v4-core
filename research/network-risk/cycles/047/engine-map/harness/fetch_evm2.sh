#!/bin/bash
set -e
W=/home/user/v4-core/research/network-risk/cycles/047/engine-map
url=$1; rev=$2; name=$3
T=$W/clones/_t_$name
c=$($W/harness/sp.sh $url $rev $T /crates/evm2/src /crates/jit | tail -1)
D=$W/src/$name@${c:0:12}; rm -rf $D; mkdir -p $D
cd $T/crates
keep="evm2/src/interpreter/instructions/arithmetic.rs evm2/src/interpreter/instructions/bitwise.rs evm2/src/interpreter/instructions/i256.rs evm2/src/interpreter/instructions/memory.rs evm2/src/interpreter/instructions/system.rs evm2/src/interpreter/instructions/crypto.rs evm2/src/interpreter/instructions/host.rs evm2/src/interpreter/instructions/env.rs evm2/src/interpreter/memory.rs evm2/src/interpreter/gas.rs evm2/src/interpreter/host.rs evm2/src/utils.rs evm2/src/version/gas_params.rs evm2/src/evm/state/journal.rs evm2/src/evm/state/storage.rs evm2/src/evm/state/mod.rs evm2/src/evm/handler.rs evm2/src/evm/mod.rs evm2/src/ethereum/mod.rs jit/builtins/src/lib.rs jit/builtins/src/ir.rs jit/builtins/src/utils.rs jit/codegen/src/compiler/translate/mod.rs jit/codegen/src/compiler/translate/peephole.rs jit/codegen/src/bytecode/passes/const_fold.rs jit/runtime/src/evm2_evm.rs"
for f in $keep; do [ -f $f ] && install -D $f $D/$f; done
echo $url $rev $c > $D/SOURCE.txt
cd $W; rm -rf $T; echo $D $(find $D -type f | wc -l)
