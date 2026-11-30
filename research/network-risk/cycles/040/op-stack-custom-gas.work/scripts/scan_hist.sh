#!/bin/bash
# historical scan of PoolManager-touching transactions on Celo, newest first, 500,000 blocks per file
cd /home/user/v4-core/research/network-risk/cycles/040/op-stack-custom-gas.work
hi=83829495
while [ $hi -gt 60000000 ]; do lo=$((hi-499999)); python3 scripts/scan.py $lo $hi out/scan-h-$lo.json >> out/scan-hist.log 2>&1; hi=$((lo-1)); done
echo done >> out/scan-hist.log
