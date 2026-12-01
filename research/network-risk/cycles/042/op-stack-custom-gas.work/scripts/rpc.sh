#!/bin/bash
# usage: rpc.sh URL METHOD 'PARAMS_JSON'
curl -s -m 60 -X POST -H 'content-type: application/json' "$1" -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":$3}"
echo
