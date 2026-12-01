#!/usr/bin/env bash
# Exact commands for cycle 047 / surface-map. Run from the work dir: research/network-risk/cycles/047/surface-map
# Local only: forge/anvil/python3 -I, no network except the loopback anvil. Seeds: selftest/ir_clone_check use 47.
set -euo pipefail
W=$(pwd)
# 0. private tree (project files untouched)
mkdir -p tree/test && cp -r /home/user/v4-core/{src,foundry.toml,remappings.txt} tree/ && ln -sfn /home/user/v4-core/lib tree/lib
cp -r /home/user/v4-core/test/utils tree/test/            # CurrencySettler etc. imported by src/test/*
cp harness/SrcProbe.sol tree/test/SrcProbe.sol
# 1. compile (default profile) and IR artefacts
(cd tree && forge build)
(cd tree && forge inspect PoolManager irOptimized      > ../results/ir/PoolManager.irOptimized.yul)
(cd tree && forge inspect PoolManager deployedBytecode > ../results/ir/PoolManager.deployedBytecode.hex)
(cd tree && forge inspect PoolManager bytecode         > ../results/ir/PoolManager.creationBytecode.hex)
(cd tree && forge inspect PoolManager methodIdentifiers --json > ../results/ir/PoolManager.methodIdentifiers.json)
(cd tree && forge inspect PoolManager storageLayout --json     > ../results/PoolManager.storageLayout.json)
python3 -I harness/disasm.py results/ir/PoolManager.deployedBytecode.hex results/ir/opcode_counts.json
python3 -I - <<'PY'
import re
s=open('results/ir/PoolManager.irOptimized.yul').read()
s=re.sub(r'/\*\*\s*@src[^*]*(?:\*(?!/)[^*]*)*\*/','',s)
out=[]
for l in s.split('\n'):
    if l.strip().startswith('/// @src') or l.strip().startswith('/// @use-src') or l.strip()=='' : continue
    l=re.sub(r'\s+$','',l); l=re.sub(r'^\s{8,}',lambda m:' '*min(len(m.group()),40),l); out.append(l)
open('results/ir/PoolManager.irOptimized.stripped.yul','w').write('\n'.join(out))
PY
python3 -I harness/ir_inventory.py
# 2. probe artefacts
python3 - <<'PY'
import json
a=json.load(open('tree/out/SrcProbe.sol/SrcProbe.json'))
open('results/SrcProbe.runtime.hex','w').write(a['deployedBytecode']['object'])
json.dump(a['abi'],open('results/SrcProbe.abi.json','w'),indent=1)
PY
(cd tree && forge inspect SrcProbe methodIdentifiers --json > ../results/SrcProbe.methodIdentifiers.json)
# 3. local anvil (scratch) + PoolManager at a fixed address
anvil --port 18547 --silent --hardfork cancun & sleep 3
RPC=http://127.0.0.1:18547; FROM=0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266; OWNER=0x00000000000000000000000000000000000c0de0
INIT=$(tr -d '\n' < results/ir/PoolManager.creationBytecode.hex); ARGS=$(cast abi-encode "constructor(address)" $OWNER | cut -c3-)
cast send --rpc-url $RPC --unlocked --from $FROM --create "${INIT}${ARGS}" --json   # contractAddress 0x5fbdb2315678afecb367f032d93f642f64180aa3 (nonce 0)
cast code --rpc-url $RPC 0x5FbDB2315678afecb367f032d93F642f64180aa3 | tr -d '\n' > results/PoolManager.runtime.0x5FbDB2315678afecb367f032d93F642f64180aa3.hex
cast storage --rpc-url $RPC 0x5FbDB2315678afecb367f032d93F642f64180aa3 0       # owner slot
# 4. differential self-test of the probe (seed 47), curl bodies, README, clone check, sensitivity
python3 -I harness/selftest.py --rpc $RPC --n 400 --seed 47
python3 -I harness/mkbody.py
for f in results/curl/*.json; do echo $f; curl -s -X POST -H 'content-type: application/json' --data @$f $RPC; echo; done
python3 -I harness/mkreadme.py --rpc $RPC
python3 -I harness/ir_clone_check.py --n 100000 --seed 47
python3 -I harness/mk_sensitivity.py
# 5. cleanup
pkill -f 'anvil --port 18547' || true
rm -rf tree/out tree/cache
