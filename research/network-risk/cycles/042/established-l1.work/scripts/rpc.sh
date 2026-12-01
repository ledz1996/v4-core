#!/bin/bash
# usage: rpc.sh <url> <method> <json params>
curl -s -m 40 -H 'content-type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":$3}" "$1"
