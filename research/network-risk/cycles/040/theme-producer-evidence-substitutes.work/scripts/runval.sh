#!/bin/bash
# Usage: runval.sh <name> <block list> [binary]. Replays a block list through the census build of the public MegaETH
# stateless validator (binary built in cycle 33, not modified here). Census and results go to out/val-<name>/.
W=$(dirname $(dirname $(realpath $0))); R=https://mainnet.megaeth.com/rpc; d=$W/out/val-$1; mkdir -p $d
C33=/home/user/v4-core/research/network-risk/cycles/033/theme-closed-producer-operand-census.work
BIN=${3:-$C33/build/target/release/stateless-validator}
curl -s $R -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"web3_clientVersion","params":[]}' > $d/client-before.json
CENSUS_OUT=$d/census.txt timeout 7200 $BIN --data-dir $d/data --genesis-file $C33/build/sv-census/test_data/mainnet/genesis.json --rpc-endpoint $R --witness-endpoint $R --block-list $2 --block-list-output-dir $d > $d/log.txt 2>&1
echo "exit $?" > $d/exit.txt
curl -s $R -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"web3_clientVersion","params":[]}' > $d/client-after.json
rm -rf $d/data
