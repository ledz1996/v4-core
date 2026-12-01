# engine-map, cycle 47: execution engines, integer kernels and handler sources for the 21 networks

No break of an invariant is claimed. This unit maps engines and does not analyse handlers.

## What was rebuilt and what was checked and kept from the earlier (stopped) draft
- **Checked and kept**: all 23 source sets under `src/` from the draft. I re-fetched every file at its recorded commit and compared bytes (`results/verify_src.txt`). All matched. The tag-to-commit mappings were confirmed with `git ls-remote`. These draft scripts were kept because their output was verified: `harness/sp.sh`, `fetch_revm.sh`, `fetch_ruint.sh`, `fetch_evm2.sh` and `probe.py`. The draft's transient-storage line numbers were re-grepped and are correct.
- **Rebuilt**: `engines.json` and `harness/build_engines.py`, written from scratch. `raw/clientVersion.multi.json` holds 10 samples per RPC. The draft sampled each endpoint once, which hid mixed backends on five networks.
- **Draft errors corrected**:
  - Optimism: a pinned backend op-reth v2.10.0-65e80332 also answers, besides the unpinned dev build.
  - Celo: a second engine, celo op-geth, sits behind the same endpoint.
  - Polygon: three unpublished bor commits answer, not one.
  - BNB: an unpublished build answers besides the v1.8.2 tag.
  - reth v2.11.0 takes evm2 from `DaniPopes/evm2`, not alloy-rs. The same commit also verified from alloy-rs.
  - Celo's binary uses ruint 1.20.0 with the celo-org/revm fork. The standalone `celo-org/reth` lock with ruint 1.17.2 is not the binary lock.
  - World Chain: the block executor path goes through `world-chain-evm`, `alloy-op-evm` and revm 42.0.1. revm 43.0.3 comes in only through `reth-optimism-consensus`.
- **Added**:
  - uint256 `mod.go`, which holds `Reciprocal` and `reduce4` called by `MulMod`. The draft had no source for them.
  - Tempo v1.19.2: the handler with the AA batch execution path, the JIT wiring and Cargo features.
  - reth v2.11.0 `jit.rs`.
  - Celo op-geth handler files.
  - arc-node v0.8.6 `arc-evm`.
  - bor state-sync `processor.go` and `state_transition.go`.
  - A live eth_call probe of CALL gas forwarding.
  - Short-SHA pinning attempts, with a control.
- **Removed**:
  - The draft's raw locks that were unverified or duplicated: celo-kona HEAD and v1.1.1, celo-reth v1.0.0 and v1.0.5, reth-v2.5.2, coreth-graft. They are replaced by `raw/locks/`, fetched at pinned refs (`raw/locks/SOURCES.txt`).
  - `src/ruint-1.17.2`, because no live binary lock uses it.

## Interpreter cores and integer kernels (21 networks)
| core | integer kernel | networks |
|---|---|---|
| OffchainLabs/go-ethereum 0e44603 (nitro v3.12.4, nearest public) | uint256 v1.3.2 a17fcfb | Arbitrum One, Robinhood, Elysium |
| 0xPolygon/bor 6976194 (tag v2.13.0-beta2) | uint256 v1.3.2 | Polygon |
| bnb-chain/bsc 54afaff (v1.8.2) | uint256 v1.3.2 | BNB |
| celo-org/op-geth c69d62a (celo-rebase-19 HEAD, nearest public) | uint256 v1.3.2 | Celo (minority backend) |
| ava-labs/libevm d398bc4 (geth 1.13.15) | uint256 v1.2.4 f24ed59 | Avalanche |
| revm-interpreter 35.0.1 / revm 38.0.0 (v107 d629331; celo-org/revm bd28f94 is byte-identical on the saved set) | ruint 1.20.0 | Celo (majority backend), Arc |
| revm-interpreter 37.0.3 / revm 40.0.3 (v112 bf2ce71) | ruint 1.18.0 (X Layer), 1.19.0 (mega-evm) | X Layer, MegaETH (+ mega-evm 98/100 forwarding) |
| revm-interpreter 42.0.0 / revm 42.0.1 (v114 bc8ab33) | ruint 1.19.0 (Base), 1.20.0 | Base, World Chain, Zora (proxy only) |
| revm-interpreter 43.0.2 / revm 43.0.3 (v120 6b2e655) + op-revm 20.0.0 (optimism f3c48c1) | ruint 1.20.0 (1.20.1 in nanoreth) | Optimism, Unichain, Ink, Soneium (HyperEVM proxy: nanoreth) |
| evm2 66687c1 + evm2-jit (`--jit` default false) | ruint 1.21.1 | Ethereum (RPC node only) |
| evm2 7c9f3b6 + tempo-evm + evm2-jit (feature `jit` not default) | ruint 1.21.1 | Tempo |
| Monad VM: interpreter + x86 compiler (monad v0.16.7, 2690448) | intx 0.12.0 48870fa + Monad x86 intrinsics (runtime/math.S) | Monad |
| closed | ? | HyperEVM (producer), MegaETH RPC binary and sequencer |

`engines.json` gives, for each network, the samples, the pins, the evidence lock and package versions, and the eth_call flag. For each kernel it gives the handler file:line from `results/handler_index.json`. The handlers covered are MUL, DIV, SDIV, MOD, SMOD, ADDMOD, MULMOD, EXP, SIGNEXTEND, BYTE, SHL, SHR, SAR, MCOPY, KECCAK256, RETURNDATACOPY, CALL and its gas calculation, journal and revert, and the transient map and its reset. For uint256 they include udivrem, umul, Reciprocal and reduce4. For ruint they include the algorithms/div routines (knuth, reciprocal, small) and mul_redc.

## Transient-storage lifetime (file:line)
- **geth family**: reset only in `StateDB.Prepare`, which `state_transition.go` calls once per message.
  - Lines: bor statedb.go:3051, bsc :1532, nitro fork :1650, libevm :1335, celo op-geth :1504.
  - Rollback: `transientStorageChange.revert` in journal.go (bor:419, bsc:439, nitro:629, libevm:239).
  - Bor state-sync: post-Austin, `PrepareStateSyncContext` resets before each record (`consensus/bor/statefull/processor.go:163-169`). The span-commit `ApplyMessage` (:84) calls `evm.Call` without Prepare, but it targets the validator contract only.
- **revm**: `transient_storage.clear()` in `journal/inner.rs`.
  - Lines: commit_tx, discard_tx and finalize at L154/188/246 in v107/v112/celo, and L158/192/250 in v114/v120.
  - Rollback: checkpoint_revert at L595 (v107/v112/celo) and L622 (v114/v120).
- **evm2**: `clear_transaction_state` clears it, at state/mod.rs:535 (66687c1) and :576 (7c9f3b6). It is journaled as `TransientStorageChange` and rolled back at mod.rs:891 and :920.
- **Tempo AA batch**: all calls of one AA transaction run inside one checkpoint (`crates/evm/src/handler.rs:1284-1370`). Transient storage is not cleared between calls. Any failing call rolls back the whole batch (:1346).
  - Two exceptions: an exhausted-nonce CREATE counts as success and later calls still execute (:1322-1330), and key authorization persists outside the checkpoint (:835-838, :1277-1279).
  - This is consistent with EIP-1153, since the batch is one transaction.
- **Monad**: a fresh `State` per transaction (`execute_transaction.cpp:458`, re-execution at :484, merge at :476/:497). Transient storage lives in `AccountState::transient_storage_` (`account_state.hpp:70`), versioned with push, pop_accept and pop_reject (`state.hpp:110-114`).

## eth_call versus block production (flags)
1. **Monad, confirmed in source.** Blocks run `vm::VM Dual`, meaning the interpreter plus asynchronously compiled x86 for hot code (`cmd/monad/main.cpp:488`). eth_call runs `InterpreterOnly` (`category/rpc/monad_executor.cpp:1309`); its comment says the compiler can misreport out-of-gas. No read-only probe can observe the compiled path.
2. **Celo.** One public endpoint answers from two engines: celo-reth with the celo-org/revm fork (9/10) and celo op-geth Geth/v0.1.0-untagged-c7ed55b8 (1/10, also seen in the rerun). An eth_call differential against Celo can silently mix engines.
3. **HyperEVM.** The producer is closed and the endpoint client is unknown. **MegaETH.** The RPC binary (mega-reth) and the sequencer are closed. Its live CALL forwarding matches the public mega-evm 98/100 rule exactly.
4. **Unpublished live builds.** None of these is advertised as a ref or appears in the last 400 commits of the default branches; the control resolved bor develop HEAD 247e3857:
   - nitro b72783f (Arbitrum One and Robinhood)
   - bor 10da891d4169, 1e6d300eaca7 and c7de5655ad3b (Polygon)
   - bsc 4e1c8247
   - celo op-geth c7ed55b8
   - conduit-op-reth 8f0ccac (Zora)

   Elysium (vlocal) and the Optimism dev build carry no commit at all. Arc reports only "arc/v1".
5. **Ethereum.** Blocks are produced by many clients; the RPC is reth/evm2. Neither reth nor Tempo can reveal its JIT state through read-only probes. Both default to off.
6. **World Chain.** Two revm generations are linked into one binary.

## Live CALL gas forwarding (read-only eth_call with state override)
Command: `python3 -I harness/callgas_probe.py 5000000 <networks>`. The child's GAS is compared with predictions calibrated on Ethereum.
- **63/64 with cold CALL 2600, exact**: Ethereum, Tempo, Arc, Arbitrum One, Avalanche, Base, Optimism, Celo, HyperEVM, BNB, Polygon, X Layer.
- **98/100, exact**: MegaETH. The source is `mega-evm instructions.rs:1076` and `constants.rs:124`.
- **63/64 with a cold charge that solves to 10095**: Monad, child GAS 4891235. This is the eth_call interpreter path only.
- Not probed: Unichain, Ink, Soneium, Zora, World Chain, Robinhood, Elysium.

## Lead
- **Monad compiled versus interpreted.**
  - Observed: block execution runs x86-compiled hot code, while eth_call only interprets (`main.cpp:488` against `monad_executor.cpp:1309`).
  - Specification: one EVM semantics for both paths.
  - At risk: any of the four invariants, through PoolManager arithmetic (FullMath MULMOD/DIV, TickMath shifts) or out-of-gas and revert rollback in compiled code.
  - Next step: the handler unit reviews `src/monad-vm@2690448babba/category/vm/compiler/ir/x86/emitter.cpp` and `runtime/math.S` against intx, using inputs from `src/libraries/FullMath.sol` and `SqrtPriceMath.sol`.

## Dropped hypothesis (rule 9)
MegaETH's 98/100 forwarding and Monad's cold-access price change the gas a subcall receives. Every subcall in `src/` bubbles failure: `Hooks.sol:134` `callHook`, and `Currency.sol:48` and `:73` `transfer`. A smaller forwarded share can therefore only revert the caller's own transaction. It cannot skip a hook or transfer, so no invariant can break.

## Commands (all from the work directory; no seeds, nothing random)
```
python3 -I harness/probe_multi.py 10                 # raw/clientVersion.multi.json
harness/fetch_locks.sh && python3 -I harness/parse_locks.py   # raw/locks/*, results/lock_versions.json
python3 -I harness/revdeps.py raw/locks/<lock> <crate>        # dependency chains (evm2, revmc, evm2-jit, revm)
harness/verify_src.sh > results/verify_src.txt       # 26 dirs, 438 files, all byte-identical
harness/pin_short.sh <repo> 400 "<branches>" <short...>       # results/pin_short.txt (control: bor develop HEAD resolves)
python3 -I harness/callgas_probe.py 5000000 <names>  # results/callgas_probe.json
python3 -I harness/index_handlers.py && python3 -I harness/build_engines.py   # results/handler_index.json, engines.json
```
Negative controls:
- Byte-compare: a one-token change to `MulMod` in a scratch copy of uint256.go was reported as `diff=1` (`results/verify_src_control.txt`).
- Short-SHA pinning: a commit known to be on the branch resolved, and the live SHAs did not.
- Gas probe: MegaETH is classified as not-63/64 and Monad as neither, while the Ethereum control matches 63/64.

## Not covered read-only
- The sequencer or builder clients of the OP-stack chains, Zora, World Chain, Unichain, Ink and Soneium.
- Which celo-kona release Celo runs.
- The live nitro, bor, bsc and op-geth commits.
- The HyperEVM and MegaETH producers.
- JIT state on reth and Tempo nodes.
- Monad's compiled path.
- Whether World Chain block execution ever uses revm 43.
