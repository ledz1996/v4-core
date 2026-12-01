#!/bin/bash
# Usage: c41run.sh <name> <block list> [extra env assignments are read from the caller's environment]
# Runs this cycle's build of the public MegaETH stateless validator (source commit e1618ed7 with the cycle 33
# census hook, the cycle 40 environment plant and the cycle 41 record and plant driver) on a block list.
# Output: out/run-<name>/c41.txt (lines B, L, R, P, H), results.jsonl, log.txt, client-before/after.json.
W=$(dirname $(dirname $(realpath $0))); R=https://mainnet.megaeth.com/rpc; d=$W/out/run-$1; mkdir -p $d
C33=/home/user/v4-core/research/network-risk/cycles/033/theme-closed-producer-operand-census.work
BIN=${BIN:-$W/build/target/release/stateless-validator}
curl -s $R -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"web3_clientVersion","params":[]}' > $d/client-before.json
rm -f $d/c41.txt
C41_OUT=$d/c41.txt CENSUS_OUT=/dev/null timeout ${TMO:-7200} $BIN --data-dir $d/data --genesis-file $C33/build/sv-census/test_data/mainnet/genesis.json --rpc-endpoint $R --witness-endpoint $R --block-list $2 --block-list-concurrency ${CONC:-24} --block-list-timeout-secs 900 --block-list-output-dir $d > $d/log.txt 2>&1
echo "exit $?" > $d/exit.txt
curl -s $R -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"web3_clientVersion","params":[]}' > $d/client-after.json
rm -rf $d/data
