# Build engines.json for cycle 47 engine-map from data verified in this run:
#   raw/clientVersion.multi.json (10 samples per RPC), raw/locks/* (fetched at pinned refs, see raw/locks/SOURCES.txt),
#   results/lock_versions.json, results/verify_src.txt (byte-identical refetch), results/handler_index.json,
#   results/callgas_probe.json, results/pin_short.txt.
import json
W = '/home/user/v4-core/research/network-risk/cycles/047/engine-map/'
idx = json.load(open(W + 'results/handler_index.json'))
cv = json.load(open(W + 'raw/clientVersion.multi.json'))
cg = json.load(open(W + 'results/callgas_probe.json'))

INT = {  # integer kernels
 'uint256@v1.3.2': {'repo': 'holiman/uint256', 'tag': 'v1.3.2', 'commit': 'a17fcfb6f8b0245533928fa96aace2cd4c2e9b18', 'src': 'uint256-v1.3.2@a17fcfb6f8b0'},
 'uint256@v1.2.4': {'repo': 'holiman/uint256', 'tag': 'v1.2.4', 'commit': 'f24ed59bea89c23941cf073aeb3f702514f3b371', 'src': 'uint256-v1.2.4@f24ed59bea89'},
 'ruint@1.18.0': {'repo': 'recmo/uint', 'tag': 'v1.18.0', 'commit': '95594bdc3b8a7b3ef84abfe61ef1932dfe576f37', 'src': 'ruint-1.18.0@95594bdc3b8a'},
 'ruint@1.19.0': {'repo': 'recmo/uint', 'tag': 'v1.19.0', 'commit': 'e617c1d30af1b0a4189ec17d0c475bb711845b9a', 'src': 'ruint-1.19.0@e617c1d30af1'},
 'ruint@1.20.0': {'repo': 'recmo/uint', 'tag': 'v1.20.0', 'commit': '0fccc1071272affc25d50887c24a9f9a97b746f4', 'src': 'ruint-1.20.0@0fccc1071272'},
 'ruint@1.20.1': {'repo': 'recmo/uint', 'tag': 'v1.20.1', 'commit': '8a242035914783682b9e6a4bc87e0d65221bff77', 'src': 'ruint-1.20.1@8a2420359147'},
 'ruint@1.21.1': {'repo': 'recmo/uint', 'tag': 'v1.21.1', 'commit': 'be3f8050d63d92a4c9f206d5a083ec538f9c6d58', 'src': 'ruint-1.21.1@be3f8050d63d'},
 'intx@0.12.0+monad-x86': {'repo': 'chfast/intx (+ category-labs/monad category/vm/runtime/math.S, math/intrinsics.hpp)', 'tag': 'v0.12.0', 'commit': '48870fa889d7be2c6d0fc737c95a4f300d54db8c', 'src': 'intx-0.12.0@48870fa889d7 + monad-vm@2690448babba/category/vm/runtime/math*'},
}
CORE = {  # interpreter cores
 'geth-fork:nitro': {'repo': 'OffchainLabs/go-ethereum', 'commit': '0e446032d5b559aae5f45b4a49a630d17dabdcd6', 'via': 'OffchainLabs/nitro v3.12.4 (960ca0a) submodule; go.mod go-ethereum v1.16.2 base', 'src': ['nitro-geth-fork@0e446032d5b5'], 'int': 'uint256@v1.3.2'},
 'geth-fork:bor': {'repo': '0xPolygon/bor', 'commit': '6976194f9eef8bee1613b8964f72169ae9dbfb66', 'via': 'tag v2.13.0-beta2', 'src': ['bor-v2.13.0-beta2@6976194f9eef'], 'int': 'uint256@v1.3.2'},
 'geth-fork:bsc': {'repo': 'bnb-chain/bsc', 'commit': '54afaff4da31ac9e49ba646a4f65104edac5a2f3', 'via': 'tag v1.8.2', 'src': ['bsc-v1.8.2@54afaff4da31'], 'int': 'uint256@v1.3.2'},
 'geth-fork:celo-op-geth': {'repo': 'celo-org/op-geth', 'commit': 'c69d62ac387bd3f90e76ce13702cf3f781ec0faa', 'via': 'branch celo-rebase-19 HEAD (nearest public; live c7ed55b8 not found)', 'src': ['celo-op-geth-celo-rebase-19@c69d62ac387b'], 'int': 'uint256@v1.3.2'},
 'libevm(geth-1.13.15)': {'repo': 'ava-labs/libevm', 'commit': 'd398bc4dbe412582a1eef24dee3262cab510777c', 'via': 'avalanchego v1.15.3 go.mod + graft/coreth/go.mod: libevm v1.13.15-0.20261028200218-d398bc4dbe41', 'src': ['libevm-avalanche@d398bc4dbe41'], 'int': 'uint256@v1.2.4'},
 'revm-interpreter@35.0.1(revm 38.0.0)': {'repo': 'bluealloy/revm', 'commit': 'd62933180e442319a93991fe4070dbeb466ef222', 'via': 'tag v107; Celo uses fork celo-org/revm bd28f9420c25 whose 24 saved handler files are byte-identical to v107', 'src': ['revm-interpreter-35.0.1@d62933180e44', 'celo-revm-fork-38.0.0@bd28f9420c25', 'arc-node-v0.8.6@b11795567992'], 'int': 'ruint@1.20.0'},
 'revm-interpreter@37.0.3(revm 40.0.3)': {'repo': 'bluealloy/revm', 'commit': 'bf2ce7197ad072a6f5f7416be07813ac99510b93', 'via': 'tag v112', 'src': ['revm-interpreter-37.0.3@bf2ce7197ad0', 'mega-evm-v1.7.4@cdcc66e4a29b'], 'int': 'ruint@1.18.0 (X Layer) / ruint@1.19.0 (mega-evm)'},
 'revm-interpreter@42.0.0(revm 42.0.1)': {'repo': 'bluealloy/revm', 'commit': 'bc8ab332e528ae8ac3db651a38fc60d30f6f22db', 'via': 'tag v114', 'src': ['revm-interpreter-42.0.0@bc8ab332e528'], 'int': 'ruint@1.19.0 (Base) / ruint@1.20.0 (World Chain, Zora-proxy)'},
 'revm-interpreter@43.0.2(revm 43.0.3)+op-revm 20.0.0': {'repo': 'bluealloy/revm + ethereum-optimism/optimism rust/op-revm', 'commit': '6b2e655b91f21c3a21770bed78def5b379ed1d17 / f3c48c1da1119dcacdd824798737b26e3998a1e2', 'via': 'revm tag v120; optimism tag op-reth/v2.11.0', 'src': ['revm-interpreter-43.0.2@6b2e655b91f2', 'op-revm-20.0.0+alloy-op-evm-0.32.0@f3c48c1da111'], 'int': 'ruint@1.20.0 (op-reth) / ruint@1.20.1 (nanoreth)'},
 'evm2@66687c1(+evm2-jit, off by default)': {'repo': 'DaniPopes/evm2 (same commit also served by alloy-rs/evm2)', 'commit': '66687c18b34d3bdbb899f5eb7605070615c03475', 'via': 'reth v2.11.0 Cargo.lock (no revm in lock)', 'src': ['evm2@66687c18b34d', 'reth-v2.11.0@b9abbcc1b982'], 'int': 'ruint@1.21.1'},
 'evm2@7c9f3b6(+evm2-jit, feature off by default)+tempo-evm': {'repo': 'DaniPopes/evm2', 'commit': '7c9f3b6deb23005fc84596ba1b13a6492d942014', 'via': 'tempo tag tempo/v1.19.2 Cargo.lock; arithmetic.rs/bitwise.rs/i256.rs identical to 66687c1, memory/system/host/state differ', 'src': ['evm2-tempo@7c9f3b6deb23', 'tempo-v1.19.2@c0c937211e0d'], 'int': 'ruint@1.21.1'},
 'monad-vm(interpreter + x86 compiler)': {'repo': 'category-labs/monad', 'commit': '2690448babbf78f664611aa7c4382446ad1a174e', 'via': 'tag v0.16.7 (tag object cf22433)', 'src': ['monad-vm@2690448babba', 'intx-0.12.0@48870fa889d7'], 'int': 'intx@0.12.0+monad-x86'},
 'closed': {'repo': None, 'commit': None, 'via': 'HyperEVM producer (Hyperliquid node, binary only); MegaETH mega-reth (megaeth-labs/mega-reth not public)', 'src': [], 'int': None},
}

def v(n): return cv[n]['versions']
def g(n): return cg.get(n, {}).get('match')
N = [
 dict(name='Ethereum', chainId=1, core='evm2@66687c1(+evm2-jit, off by default)', int='ruint@1.21.1',
      rpc_client='reth v2.11.0 = paradigmxyz/reth tag v2.11.0 commit b9abbcc1b982755baa9021e6874e2e58936ca65f',
      block_producer='many independent execution clients across validators (not enumerable read-only); only the RPC client is pinned',
      evidence='raw/locks/reth-v2.11.0.Cargo.lock: evm2 0.1.0 git DaniPopes/evm2#66687c1, evm2-jit linked via reth-evm-ethereum, ruint 1.21.1, no revm package; src/reth-v2.11.0@b9abbcc1b982/crates/node/core/src/args/jit.rs:12 (--jit default false)',
      eth_call_vs_production='DIFFERENT POPULATIONS: blocks come from a mix of EL clients (geth, nethermind, besu, erigon, reth...), RPC is reth/evm2; JIT on/off of the RPC node not observable'),
 dict(name='Optimism', chainId=10, core='revm-interpreter@43.0.2(revm 43.0.3)+op-revm 20.0.0', int='ruint@1.20.0',
      rpc_client='two backends: op-reth/v2.10.0-65e80332 (= optimism tag op-reth/v2.10.0 commit 65e803329acd2bfd6fca0b3ff2012f7c55aa1bdf) and op-reth/v0.0.0-dev-unknown (unpinned)',
      block_producer='sequencer client not established read-only',
      evidence='raw/locks/optimism-op-reth-2.10.0.Cargo.lock: revm 43.0.3, revm-interpreter 43.0.2, op-revm 20.0.0 (workspace), ruint 1.20.0, reth-evm 2.7.0 ethereum-optimism/reth#ce8cfb1',
      eth_call_vs_production='public endpoint load-balances two op-reth builds, one unpinned; sequencer unknown'),
 dict(name='Base', chainId=8453, core='revm-interpreter@42.0.0(revm 42.0.1)', int='ruint@1.19.0',
      rpc_client='reth/v2.5.2-9e380dd/base/v1.5.6 = base/reth tag base-v2.5.2.11 (9e380dd9b22f) inside base/base tag v1.5.6 (a9f6cc9d1c9a)',
      block_producer='not established read-only (sequencer client not fetched this run)',
      evidence='raw/locks/base-v1.5.6.Cargo.lock: revm 42.0.1, revm-interpreter 42.0.0, ruint 1.19.0; evm2 9b03744 only under workspace member base-common-evm2 with no dependents (harness/revdeps.py); revmc absent from base/base lock (present only in base/reth lock under reth-evm-ethereum)',
      eth_call_vs_production='sequencer client unverified'),
 dict(name='Unichain', chainId=130, core='revm-interpreter@43.0.2(revm 43.0.3)+op-revm 20.0.0', int='ruint@1.20.0',
      rpc_client='op-reth/v2.11.0-rc.1-f3c48c1d = optimism tags op-reth/v2.11.0-rc.1 and op-reth/v2.11.0 both peel to f3c48c1da1119dcacdd824798737b26e3998a1e2',
      block_producer='not established read-only (external block builder possible)',
      evidence='raw/locks/optimism-op-reth-2.11.0.Cargo.lock: revm 43.0.3, revm-interpreter 43.0.2, op-revm 20.0.0, ruint 1.20.0, reth-evm 2.8.1 ethereum-optimism/reth#e3c4d7b',
      eth_call_vs_production='builder/sequencer client unverified'),
 dict(name='Zora', chainId=7777777, core='revm-interpreter@42.0.0(revm 42.0.1)', int='ruint@1.20.0',
      rpc_client='conduit-op-reth/v2.5.1-8f0ccac: conduitxyz/reth advertises 12 refs, none 8f0ccac; build unpinned',
      block_producer='Conduit-operated; not established',
      evidence='PROXY ONLY: raw/locks/reth-v2.5.1.Cargo.lock (upstream tag v2.5.1 6dec1b9): revm 42.0.1, revm-interpreter 42.0.0, ruint 1.20.0 (also revmc cf68a87 under reth-evm-ethereum)',
      eth_call_vs_production='closed/unpinned fork: engine inferred, not proven'),
 dict(name='Worldchain', chainId=480, core='revm-interpreter@42.0.0(revm 42.0.1)', int='ruint@1.20.0',
      rpc_client='world-chain v2.8.2-9596311 = worldcoin/world-chain tag v2.8.2 commit 95963111bf6b',
      block_producer='not established read-only',
      evidence='raw/locks/worldchain-v2.8.2.Cargo.lock: revm 42.0.1 (world-chain -> world-chain-evm -> alloy-op-evm 0.32.0 -> revm 42.0.1) and revm 43.0.3 (via reth-optimism-consensus 2.0.0); op-revm 20.0.0 from two optimism commits 7220729 and da6d325; ruint 1.20.0',
      eth_call_vs_production='two revm generations linked into one binary; which one executes each path not resolved from the lock'),
 dict(name='Ink', chainId=57073, core='revm-interpreter@43.0.2(revm 43.0.3)+op-revm 20.0.0', int='ruint@1.20.0',
      rpc_client='op-reth/v2.11.0-rc.1-f3c48c1d (as Unichain)', block_producer='not established', evidence='as Unichain', eth_call_vs_production='sequencer unverified'),
 dict(name='Soneium', chainId=1868, core='revm-interpreter@43.0.2(revm 43.0.3)+op-revm 20.0.0', int='ruint@1.20.0',
      rpc_client='op-reth/v2.11.0-rc.1-f3c48c1d (as Unichain)', block_producer='not established', evidence='as Unichain', eth_call_vs_production='sequencer unverified'),
 dict(name='Celo', chainId=42220, core='revm-interpreter@35.0.1(revm 38.0.0) [celo-org/revm fork] AND geth-fork:celo-op-geth', int='ruint@1.20.0 AND uint256@v1.3.2',
      rpc_client='two backends behind one endpoint: reth/v2.2.0-74cc8bb (9/10; celo-org/reth 74cc8bbce763 = tag celo-kona/reth-v1.0-celo-hooks-v4) and Geth/v0.1.0-untagged-c7ed55b8-20260817 (1/10 sampled, also seen in the rerun; celo-org/op-geth commit not found in last 400 commits of celo-rebase-19)',
      block_producer='not established read-only',
      evidence='raw/locks/celo-reth-v1.0.10.Cargo.lock (celo-org/celo-kona tag celo/reth-v1.0.10 055fc27): revm 38.0.0 / revm-interpreter 35.0.1 from celo-org/revm#bd28f94, op-revm 20.0.0 celo-org/optimism#b08a8d0, reth-evm 2.2.0 celo-org/reth#74cc8bb, ruint 1.20.0. The live binary is a celo-kona release but which one is not in the version string; raw/locks/celo-op-geth-HEAD.go.mod: uint256 v1.3.2',
      eth_call_vs_production='FLAG: the public endpoint answers eth_call from two different engines (revm fork and geth fork)'),
 dict(name='X Layer', chainId=196, core='revm-interpreter@37.0.3(revm 40.0.3)', int='ruint@1.18.0',
      rpc_client='reth/v2.3.0-f60420a/xlayer/v0.0.7: okx/reth f60420aaac64 = refs/heads/main and tag xlayer-dep/f60420a...; okx/xlayer-reth tag v0.0.7 = 8d31b3f825ea',
      block_producer='not established',
      evidence='raw/locks/xlayer-v0.0.7.Cargo.lock: revm 40.0.3, revm-interpreter 37.0.3, op-revm 20.0.0, ruint 1.18.0, reth-evm 2.3.0 okx/reth#81573d2 (the lock pins 81573d2 while the live string says f60420a; okx/reth f60420a own Cargo.lock is byte-identical to upstream reth v2.3.0 lock)',
      eth_call_vs_production='live reth commit (f60420a) differs from xlayer-reth v0.0.7 lock pin (81573d2); both are public okx/reth refs'),
 dict(name='Arbitrum One', chainId=42161, core='geth-fork:nitro', int='uint256@v1.3.2',
      rpc_client='nitro/v3.13.0-rc.9+b72783f: no v3.13* tag in OffchainLabs/nitro; b72783f not in last 400 commits of master; nearest public tag v3.12.4 (960ca0a) -> go-ethereum submodule 0e44603',
      block_producer='Offchain Labs sequencer running nitro (version not observable)',
      evidence='raw/locks/nitro-v3.12.4.go.mod and nitro-geth-0e44603.go.mod: uint256 v1.3.2, go-ethereum v1.16.2 replaced by ./go-ethereum',
      eth_call_vs_production='live build is not public: saved fork source is nearest public, not the running code'),
 dict(name='Robinhood Chain', chainId=4663, core='geth-fork:nitro', int='uint256@v1.3.2',
      rpc_client='nitro/v3.13.0-rc.9+b72783f, linux-arm64 (4/10) and linux-amd64 (6/10) builds', block_producer='nitro sequencer (operator)', evidence='as Arbitrum One',
      eth_call_vs_production='live build not public; endpoint mixes arm64 and amd64 builds of the same commit'),
 dict(name='Elysium', chainId=99901, core='geth-fork:nitro', int='uint256@v1.3.2',
      rpc_client='nitro/vlocal+unknown-unknown go1.25.12 (local build, no commit)', block_producer='nitro (operator)', evidence='version string only',
      eth_call_vs_production='unpinned local build'),
 dict(name='Polygon', chainId=137, core='geth-fork:bor', int='uint256@v1.3.2',
      rpc_client='three bor builds of v2.13.0-beta2: 10da891d4169 (5/10), 1e6d300eaca7 (3/10), c7de5655ad3b (2/10); none advertised as a ref, none in last 400 commits of v2.13.0-candidate/develop/master; tag v2.13.0-beta2 = 6976194f9eef (saved)',
      block_producer='bor validators (client mix not observable)',
      evidence='raw/locks/bor-v2.13.0-beta2.go.mod: uint256 v1.3.2, replace go-ethereum => 0xPolygon/bor v1.14.14-0.20260219070410-6b0405c0a5ca',
      eth_call_vs_production='endpoint load-balances three unpublished bor commits'),
 dict(name='BNB Smart Chain', chainId=56, core='geth-fork:bsc', int='uint256@v1.3.2',
      rpc_client='Geth/v1.8.2 (8/10) = bnb-chain/bsc tag v1.8.2 54afaff4da31; Geth/v1.8.2-4e1c8247-20261104 (2/10) not found in last 400 commits of master/develop',
      block_producer='bsc validators (client mix not observable)', evidence='raw/locks/bsc-v1.8.2.go.mod: uint256 v1.3.2',
      eth_call_vs_production='endpoint mixes the tagged build and an unpublished build'),
 dict(name='Avalanche', chainId=43114, core='libevm(geth-1.13.15)', int='uint256@v1.2.4',
      rpc_client='avalanchego/1.15.3 commit 983815fd993a (= tag v1.15.3)', block_producer='avalanchego validators (C-Chain via coreth graft + libevm)',
      evidence='raw/locks/avalanchego-v1.15.3.go.mod and .coreth.go.mod: libevm v1.13.15-0.20261028200218-d398bc4dbe41, uint256 v1.2.4',
      eth_call_vs_production='none observed'),
 dict(name='Monad', chainId=143, core='monad-vm(interpreter + x86 compiler)', int='intx@0.12.0+monad-x86',
      rpc_client='Monad/0.16.7 = category-labs/monad tag v0.16.7 commit 2690448babbf',
      block_producer='monad execution: vm::VM Dual (interpreter, hot code compiled to x86 asynchronously) unless call tracing is on',
      evidence='src/monad-vm@2690448babba/cmd/monad/main.cpp:488 `vm::VM vm{trace_calls ? vm::VM::InterpreterOnly : vm::VM::Dual}`; category/rpc/monad_executor.cpp:1309 `vm::VM vm_{vm::VM::InterpreterOnly}` with comment that the compiler can misreport out-of-gas',
      eth_call_vs_production='CONFIRMED IN SOURCE: eth_call always interprets; block execution runs compiled native code for hot contracts. eth_call cannot observe the compiled path'),
 dict(name='MegaETH', chainId=4326, core='revm-interpreter@37.0.3(revm 40.0.3)', int='ruint@1.19.0',
      rpc_client='mega-reth/v2.3.1-4499c42@mnet-ash-rpc-2 (megaeth-labs/mega-reth not public)',
      block_producer='sequencer, closed; public mega-evm v1.7.4 (cdcc66e) is the EVM library MegaETH publishes',
      evidence='raw/locks/mega-evm-v1.7.4.Cargo.lock: revm 40.0.3, revm-interpreter 37.0.3, op-revm 20.0.0 optimism#f67d87c, ruint 1.19.0; mega-evm instructions.rs:1076 forward_gas_ext 98/100 CALL/CREATE gas cap (constants.rs:124); live eth_call probe confirms 98/100 forwarding',
      eth_call_vs_production='RPC binary and sequencer are closed; that they run the public mega-evm is inferred (the 98/100 probe result matches it)'),
 dict(name='Tempo', chainId=4217, core='evm2@7c9f3b6(+evm2-jit, feature off by default)+tempo-evm', int='ruint@1.21.1',
      rpc_client='tempo/v1.19.2-c0c9372 = tempoxyz/tempo tag tempo/v1.19.2 commit c0c937211e0d',
      block_producer='tempo validators (consensus in-binary); JIT only if built with feature `jit` and run with --jit',
      evidence='raw/locks/tempo-v1.19.2.Cargo.lock: evm2 DaniPopes/evm2#7c9f3b6, evm2-jit via tempo-evm, reth-evm 2.11.0 paradigmxyz/reth#5537d69, ruint 1.21.1, no revm; src/tempo-v1.19.2@c0c937211e0d/bin/tempo/Cargo.toml default features exclude jit; crates/node/src/node.rs build_evm_config honours jit.enabled (reth JitArgs default false)',
      eth_call_vs_production='JIT state of live nodes not observable read-only; whether the RPC EvmConfig shares the JIT backend was not checked'),
 dict(name='Arc', chainId=5042, core='revm-interpreter@35.0.1(revm 38.0.0)', int='ruint@1.20.0',
      rpc_client='"arc/v1" (no version or commit); nearest public tag circlefin/arc-node v0.8.6 b11795567992',
      block_producer='arc-node (Malachite consensus); version unpinned',
      evidence='raw/locks/arc-node-v0.8.6.Cargo.lock: revm 38.0.0, revm-interpreter 35.0.1 (crates.io), ruint 1.20.0, alloy-evm 0.34.0, reth-evm 2.2.0 circlefin/arc-reth#508cbdf; arc-evm overrides only SELFDESTRUCT (crates/evm/src/evm.rs:115-133) and adds subcall/CallFrom precompile frames with own checkpoints (evm.rs:1044-1052)',
      eth_call_vs_production='live version unpinned'),
 dict(name='HyperEVM', chainId=999, core='closed', int=None,
      rpc_client='"hyperliquid evm Mainnet" (no version)',
      block_producer='Hyperliquid node, closed source',
      evidence='only public reimplementation is community hl-archive-node/nanoreth nb-20261130-2 (7cf264f): revm 43.0.3, revm-interpreter 43.0.2, ruint 1.20.1, reth-evm 2.8.1 hl-archive-node/reth#c6e0a06; it is not the producer',
      eth_call_vs_production='FLAG: producer and the endpoint software are closed; equivalence to any public engine unknown'),
]
for n in N:
    n['web3_clientVersion_samples'] = v(n['name'])
    n['call_gas_forwarding_eth_call'] = g(n['name'])
K = {}
for k, c in CORE.items():
    c = dict(c); c['networks'] = [n['name'] for n in N if k in n['core']]
    c['handlers'] = {s: idx.get(s) for s in c['src'] if s in idx}
    K[k] = c
I = {}
for k, c in INT.items():
    c = dict(c); c['networks'] = [n['name'] for n in N if n['int'] and k in n['int']]
    s = c['src'].split(' ')[0]; c['handlers'] = idx.get(s)
    I[k] = c
E = {'generated': 'cycle 47 engine-map (rebuilt this run)', 'interpreter_cores': K, 'integer_kernels': I, 'networks': N,
     'provenance': {'locks': 'raw/locks/SOURCES.txt', 'source_files_refetch': 'results/verify_src.txt (+ results/verify_src_control.txt)', 'short_sha_pinning': 'results/pin_short.txt', 'call_gas_probe': 'results/callgas_probe.json'}}
json.dump(E, open(W + 'engines.json', 'w'), indent=1)
for k, c in K.items(): print('CORE', k, c['networks'])
for k, c in I.items(): print('INT ', k, c['networks'])
