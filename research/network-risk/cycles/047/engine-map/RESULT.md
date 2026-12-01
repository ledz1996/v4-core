# engine-map (cycle 47): execution engines, integer kernels, handler sources

No invariant break claimed. This unit is a map; handlers are not analysed.

## Kernels (21 networks collapse to 9)
- evm2 66687c1 over ruint 1.21.1: Ethereum (reth v2.11.0). evm2 7c9f3b6 over ruint 1.21.1: Tempo. reth v2.11.0 Cargo.lock has no revm at all.
- revm 43.0.3 (interp 43.0.2), ruint 1.20.0/1.20.1: Optimism(unpinned), Unichain, Ink, Soneium, HyperEVM-community nanoreth.
- revm 42.0.1 (interp 42.0.0), ruint 1.19.0/1.20.0: Base, Zora(inferred), Worldchain.
- revm 40.0.3 (interp 37.0.3), ruint 1.17.2-1.19.0: X Layer, MegaETH (mega-evm 1.7.4 instruction table).
- revm 38.0.0 (interp 35.0.1), ruint 1.20.0: Celo (celo-org/revm bd28f94, saved handler files identical to upstream v107), Arc.
- geth fork + uint256 v1.3.2: Arbitrum One, Robinhood, Elysium (nitro), Polygon (bor), BNB (bsc).
- libevm (geth 1.13.15) + uint256 v1.2.4: Avalanche.
- Monad VM (interpreter + x86 compiler) + intx 0.12.0: Monad.
- HyperEVM producer: closed source.

## eth_call path differs from block production
1. Monad (confirmed in source): blocks run vm::VM Dual (cmd/monad/main.cpp:488), eth_call runs InterpreterOnly (category/rpc/monad_executor.cpp:1309, comment: compiler misreports out-of-gas).
2. MegaETH: RPC is closed mega-reth 2.3.1; sequencer EVM unconfirmed (mega-evm is public).
3. HyperEVM: producer closed; endpoint client unknown.
4. Arbitrum/Robinhood: live nitro v3.13.0-rc.9 is not a public tag; saved source is v3.12.4 geth fork 0e44603. Polygon live commit 1e6d300 differs from tag commit 6976194. Optimism, Elysium: unpinned builds. X Layer live f60420a vs lock pin 81573d2.
5. Ethereum/Tempo reth with evm2-jit: JIT is a runtime switch (default off); live state unobservable read-only.

## Transient storage lifetime pointers
geth family: statedb.go `s.transientStorage = newTransientStorage()` in Prepare (bor:3051, bsc:1532, libevm:1335, nitro fork:1650), journal.go transientStorageChange.revert. revm: journal/inner.rs commit_tx/discard_tx/finalize call transient_storage.clear() (L158/192/250 in v120). evm2: state/mod.rs:535 clear_transaction_state. Monad: get/set_transient_storage via evmc host (execution/ethereum/state3/state.cpp).

## Files
engines.json (per network, per kernel with handler file:line from results/handler_index.json), src/<kernel>@<commit>/, raw/clientVersion.json + Cargo.lock/go.mod files, harness/*.
Rerun: python3 -I harness/probe.py; harness/fetch_revm.sh, fetch_ruint.sh, fetch_evm2.sh, sp.sh; python3 -I harness/index_handlers.py; python3 -I harness/build_engines.py. No seeds.

## Not covered
Live sequencer client for OP-stack chains (Base only from docs), Conduit/Zora fork commit, Hyperliquid producer, MegaETH sequencer, JIT on/off on live nodes, nitro live commit.
