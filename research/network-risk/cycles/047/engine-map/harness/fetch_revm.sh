#!/bin/bash
# usage: fetch_revm.sh URL REV OUTNAME  -> src/OUTNAME@<commit>/ with only the handler files
set -e
W=/home/user/v4-core/research/network-risk/cycles/047/engine-map
url=$1; rev=$2; name=$3
T=$W/clones/_t_$name
$W/harness/sp.sh $url $rev $T /crates/interpreter/src /crates/context /crates/handler/src /crates/primitives/src/constants.rs /Cargo.toml > $T.rev
c=$(tail -1 $T.rev); D=$W/src/$name@${c:0:12}; rm -rf $D; mkdir -p $D
cd $T
keep="crates/interpreter/src/instructions/arithmetic.rs crates/interpreter/src/instructions/bitwise.rs crates/interpreter/src/instructions/i256.rs crates/interpreter/src/instructions/memory.rs crates/interpreter/src/instructions/system.rs crates/interpreter/src/instructions/contract.rs crates/interpreter/src/instructions/contract/call_helpers.rs crates/interpreter/src/instructions/host.rs crates/interpreter/src/gas.rs crates/interpreter/src/gas/calc.rs crates/interpreter/src/gas/constants.rs crates/interpreter/src/interpreter/shared_memory.rs crates/interpreter/src/interpreter/return_data.rs crates/interpreter/src/interpreter.rs crates/interpreter/src/instruction_result.rs crates/context/src/journal/inner.rs crates/context/src/journal.rs crates/context/interface/src/journaled_state/entry.rs crates/context/interface/src/cfg/gas_params.rs crates/context/interface/src/cfg/gas.rs crates/handler/src/frame.rs crates/handler/src/frame_data.rs crates/handler/src/execution.rs crates/handler/src/mainnet_handler.rs crates/handler/src/handler.rs crates/handler/src/evm.rs"
for f in $keep; do [ -f $f ] && install -D $f $D/$f; done
echo $url $rev $c > $D/SOURCE.txt; cat crates/interpreter/Cargo.toml | grep -m1 '^version' >> $D/SOURCE.txt 2>/dev/null || true
cd $W; rm -rf $T $T.rev
echo $D; find $D -type f | wc -l
