#!/bin/bash
# Fetch dependency locks / go.mod at pinned refs into raw/locks/<name> and compare with earlier raw copies when present.
W=/home/user/v4-core/research/network-risk/cycles/047/engine-map; O=$W/raw/locks; mkdir -p $O; T=/tmp/claude-0/locks
f(){ name=$1; repo=$2; rev=$3; path=$4; t=$T/$name; rm -rf $t; mkdir -p $t
  (cd $t && git init -q && git remote add origin https://github.com/$repo && git config core.sparseCheckout true && echo "/$path" > .git/info/sparse-checkout && timeout 600 git fetch -q --depth 1 --filter=blob:none origin $rev && git checkout -q FETCH_HEAD) 2>&1 | tail -1
  h=$(cd $t && git rev-parse HEAD); if [ -f $t/$path ]; then cp $t/$path $O/$name; echo "$name $repo $rev $path head=$h sha256=$(sha256sum < $O/$name | cut -c1-16)" | tee -a $O/SOURCES.txt; else echo "$name MISSING $repo $rev $path head=$h"; fi; rm -rf $t; }
: > $O/SOURCES.txt
f reth-v2.11.0.Cargo.lock paradigmxyz/reth refs/tags/v2.11.0 Cargo.lock
f reth-v2.5.1.Cargo.lock paradigmxyz/reth refs/tags/v2.5.1 Cargo.lock
f reth-v2.3.0.Cargo.lock paradigmxyz/reth refs/tags/v2.3.0 Cargo.lock
f reth-v2.2.0.Cargo.lock paradigmxyz/reth refs/tags/v2.2.0 Cargo.lock
f optimism-op-reth-2.11.0.Cargo.lock ethereum-optimism/optimism refs/tags/op-reth/v2.11.0 rust/Cargo.lock
f optimism-op-reth-2.10.0.Cargo.lock ethereum-optimism/optimism refs/tags/op-reth/v2.10.0 rust/Cargo.lock
f base-v1.5.6.Cargo.lock base/base refs/tags/v1.5.6 Cargo.lock
f base-reth-base-v2.5.2.11.Cargo.lock base/reth refs/tags/base-v2.5.2.11 Cargo.lock
f worldchain-v2.8.2.Cargo.lock worldcoin/world-chain refs/tags/v2.8.2 Cargo.lock
f celo-reth-v1.0.10.Cargo.lock celo-org/celo-kona refs/tags/celo/reth-v1.0.10 Cargo.lock
f celo-reth-hooks-v4-74cc8bb.Cargo.lock celo-org/reth refs/tags/celo-kona/reth-v1.0-celo-hooks-v4 Cargo.lock
f xlayer-v0.0.7.Cargo.lock okx/xlayer-reth refs/tags/v0.0.7 Cargo.lock
f okx-reth-f60420a.Cargo.lock okx/reth f60420aaac6457295a38b66bd544bab28ab6ec5d Cargo.lock
f tempo-v1.19.2.Cargo.lock tempoxyz/tempo refs/tags/tempo/v1.19.2 Cargo.lock
f arc-node-v0.8.6.Cargo.lock circlefin/arc-node refs/tags/v0.8.6 Cargo.lock
f mega-evm-v1.7.4.Cargo.lock megaeth-labs/mega-evm refs/tags/v1.7.4 Cargo.lock
f nanoreth-nb-20261130-2.Cargo.lock hl-archive-node/nanoreth refs/tags/nb-20261130-2 Cargo.lock
f avalanchego-v1.15.3.coreth.go.mod ava-labs/avalanchego refs/tags/v1.15.3 graft/coreth/go.mod
f avalanchego-v1.15.3.go.mod ava-labs/avalanchego refs/tags/v1.15.3 go.mod
f bor-v2.13.0-beta2.go.mod 0xPolygon/bor refs/tags/v2.13.0-beta2 go.mod
f bsc-v1.8.2.go.mod bnb-chain/bsc refs/tags/v1.8.2 go.mod
f nitro-v3.12.4.go.mod OffchainLabs/nitro refs/tags/v3.12.4 go.mod
f nitro-geth-0e44603.go.mod OffchainLabs/go-ethereum 0e446032d5b559aae5f45b4a49a630d17dabdcd6 go.mod
f celo-op-geth-HEAD.go.mod celo-org/op-geth HEAD go.mod
