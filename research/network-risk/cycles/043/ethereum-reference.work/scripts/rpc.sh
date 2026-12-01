#!/bin/bash
# usage: rpc.sh <url> <method> <params-json> ; prints the raw JSON answer
curl -sS -m 40 -H 'content-type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":$3}" "$1"
