#!/bin/bash
# Usage: plantrun.sh <name> <block> [addr:pc] [mode]. Runs this cycle's build of the public validator (census build plus the site
# plant switch) on one block. With addr:pc every wide MULMOD result at that code address and pc is replaced:
# mode bit0 (default) flips the low bit, zero returns 0, ones returns 2^256-1.
W=$(dirname $(dirname $(realpath $0))); R=https://mainnet.megaeth.com/rpc; d=$W/out/plant/$1; rm -rf $d; mkdir -p $d
C33=/home/user/v4-core/research/network-risk/cycles/033/theme-closed-producer-operand-census.work
echo $2 > $d/blocks.txt
if [ -n "$3" ]; then export PLANT_SITE=$3; export PLANT_OUT=$d/planted.txt; export PLANT_MODE=${4:-bit0}; fi
CENSUS_OUT=/dev/null timeout 600 $W/build/target/release/stateless-validator --data-dir $d/data --genesis-file $C33/build/sv-census/test_data/mainnet/genesis.json --rpc-endpoint $R --witness-endpoint $R --block-list $d/blocks.txt --block-list-output-dir $d > $d/log.txt 2>&1
echo "exit $?" > $d/exit.txt
rm -rf $d/data
n=0; [ -f $d/planted.txt ] && n=$(wc -l < $d/planted.txt)
echo "$1 block $2 site ${3:-none} mode ${4:-bit0} planted $n $(cat $d/exit.txt) $(cut -c1-330 $d/results.jsonl 2>/dev/null | head -1)" | tee -a $W/out/plant/summary.txt
