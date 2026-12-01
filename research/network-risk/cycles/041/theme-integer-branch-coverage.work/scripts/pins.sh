#!/bin/bash
# Fetch each client's dependency file at its release tag and print the pinned integer library. Read-only.
# usage: pins.sh <outdir>
cd "$1" || exit 1
f() { # name url
  code=$(curl -s -L -o "$1" -w '%{http_code}' "$2"); echo "$code $1 $2 sha256=$(sha256sum "$1" | cut -c1-16)"; }
f reth-v2.11.0.Cargo.lock https://raw.githubusercontent.com/paradigmxyz/reth/v2.11.0/Cargo.lock
f op-reth-v2.8.1.Cargo.lock https://raw.githubusercontent.com/ethereum-optimism/optimism/op-reth/v2.8.1/rust/Cargo.lock
f op-reth-v2.11.0-rc.1.Cargo.lock https://raw.githubusercontent.com/ethereum-optimism/optimism/op-reth/v2.11.0-rc.1/rust/Cargo.lock
f base-v1.5.6.Cargo.lock https://raw.githubusercontent.com/base/base/v1.5.6/Cargo.lock
f world-chain-v2.8.2.Cargo.lock https://raw.githubusercontent.com/worldcoin/world-chain/v2.8.2/Cargo.lock
f celo-reth-v1.0.10.Cargo.lock https://raw.githubusercontent.com/celo-org/celo-kona/refs/tags/celo/reth-v1.0.10/Cargo.lock
f xlayer-v0.0.7.Cargo.lock https://raw.githubusercontent.com/okx/xlayer-reth/v0.0.7/Cargo.lock
f mega-evm-v1.7.4.Cargo.lock https://raw.githubusercontent.com/megaeth-labs/mega-evm/v1.7.4/Cargo.lock
f tempo-c0c9372.Cargo.lock https://raw.githubusercontent.com/tempoxyz/tempo/c0c9372/Cargo.lock
f arc-node-v0.8.6.Cargo.lock https://raw.githubusercontent.com/circlefin/arc-node/v0.8.6/Cargo.lock
f nanoreth-master.Cargo.lock https://raw.githubusercontent.com/hl-archive-node/nanoreth/master/Cargo.lock
f hyper-evm-sync-main.Cargo.lock https://raw.githubusercontent.com/hyperliquid-dex/hyper-evm-sync/main/Cargo.lock
f nitro-v3.13.0-rc.9.go.mod https://raw.githubusercontent.com/OffchainLabs/nitro/v3.13.0-rc.9/go.mod
f nitro-v3.13.0-rc.9.go.sum https://raw.githubusercontent.com/OffchainLabs/nitro/v3.13.0-rc.9/go.sum
f nitro-b72783f.go.mod https://raw.githubusercontent.com/OffchainLabs/nitro/b72783f/go.mod
f bor-v2.11.2.go.mod https://raw.githubusercontent.com/0xPolygon/bor/v2.11.2/go.mod
f bor-v2.11.2.go.sum https://raw.githubusercontent.com/0xPolygon/bor/v2.11.2/go.sum
f bsc-v1.8.2.go.mod https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/go.mod
f bsc-v1.8.2.go.sum https://raw.githubusercontent.com/bnb-chain/bsc/v1.8.2/go.sum
f avalanchego-v1.15.3.go.mod https://raw.githubusercontent.com/ava-labs/avalanchego/v1.15.3/go.mod
f avalanchego-v1.15.3.go.sum https://raw.githubusercontent.com/ava-labs/avalanchego/v1.15.3/go.sum
f geth-v1.17.10.go.mod https://raw.githubusercontent.com/ethereum/go-ethereum/v1.17.10/go.mod
f geth-v1.17.10.go.sum https://raw.githubusercontent.com/ethereum/go-ethereum/v1.17.10/go.sum
f celo-op-geth-c7ed55b8.go.mod https://raw.githubusercontent.com/celo-org/op-geth/c7ed55b8/go.mod
f erigon-v3.8.2.go.mod https://raw.githubusercontent.com/erigontech/erigon/v3.8.2/go.mod
echo ---- ruint pins
for l in *.Cargo.lock; do printf '%s: ' "$l"; python3 - "$l" <<'PY'
import sys,re
t=open(sys.argv[1]).read()
out=[]
for m in re.finditer(r'\[\[package\]\]\nname = "(ruint|revm|revm-interpreter|evm2|revm-primitives|alloy-primitives)"\nversion = "([^"]+)"(?:\nsource = "[^"]*")?(?:\nchecksum = "([0-9a-f]+)")?', t):
    out.append(f"{m.group(1)} {m.group(2)}" + (f" {m.group(3)[:16]}" if m.group(1)=='ruint' and m.group(3) else ''))
print('; '.join(out) if out else t[:80].replace('\n',' '))
PY
done
echo ---- uint256 pins
grep -H 'holiman/uint256' *.go.mod *.go.sum
