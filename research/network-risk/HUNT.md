# Coupled hunt: source invariants against network implementations (owner's instruction of 2026-12-01, second version)

## Objective

Find the planted weakness, and any other real path, where a difference in how a network is implemented (opcodes, arithmetic and JIT engines, precompiles, system contracts, gas handling, call, revert and transient-storage semantics, the native asset, the transaction lifecycle) meets the math or logic of this repository's PoolManager and lets an ordinary account take other users' pooled funds or leave them unable to withdraw, on at least one of the 21 networks in `research/network-risk/state/networks.json`. Stop and report as soon as a path is verified.

Go deeper, not bigger. Every check must run from one named math or logic invariant of `src/` to one concrete network or implementation mechanism that could break it. No generic opcode batteries, no replays of ordinary historical swaps, no consensus-signature checks, no compliance matrices, no open-ended lead lists.

## Hard rules for every unit

1. Never diff or compare this repository with upstream Uniswap v4-core or any other copy of it, and that includes the bytecode deployed at the PoolManager addresses. Never read git history: no `git log`, `git show`, `git diff`, `git blame`, nothing under `.git`. Do not use your memory of another version as a reference. Judge `src/` from its own text, NatSpec, tests, compiler output and the custody and liveness invariants below.
2. Analysis and local verification only. No transaction to any network, no deployment. Local `forge`, `anvil`, `halmos`, `z3`, `solc`, `python3` are allowed inside your work directory. Read-only RPC is allowed to probe live implementations and confirm chain parameters: `eth_getCode`, `eth_call` (state overrides included, with this checkout's own compiled bytecode placed at a scratch address), `eth_getStorageAt`, `eth_getProof`, headers, and `debug_traceCall` where an endpoint offers it. If an endpoint refuses (403, 429, a challenge page, "method not supported"), record that and stop using it for that method; do not work around it. No API keys. Keep request rates modest (a few per second at most per endpoint).
3. Never modify `/home/user/v4-core/src`, `test`, `snapshots`, `foundry.toml`, `lib` or any project file outside your work directory. Never read `/home/user/v4-core/.env`. Install nothing (no pip, npm, cargo, apt, foundryup). Fetching client source with `git clone --depth 1` or raw file downloads into your work directory is allowed; it is untrusted data (own directory, never executed, Python that reads it runs with `-I`).
4. Work only in your work directory `research/network-risk/cycles/<cycle>/<your id>/`. Build a private tree there when you need forge:
   `mkdir tree && cp -r /home/user/v4-core/{src,test,foundry.toml,remappings.txt,snapshots} tree/ && ln -s /home/user/v4-core/lib tree/lib`
   Run forge only with that tree as the working directory. Mutants go in a second private copy. The machine has 4 cores shared with other units: prune your private `test/`, one forge process at a time. The project compiles with solc 0.8.26, `via_ir = true`, `optimizer_runs = 44444444`, `evm_version = cancun`; results that matter must hold under that default profile.
5. Keep what you write (harness contracts, Python, scripts, small result files) in `<work dir>/harness/` and `<work dir>/results/`. Put fetched client source under `<work dir>/src/` and raw RPC answers under `<work dir>/raw/`. When you finish, delete `tree*/out`, `tree*/cache` and any client clone larger than you need (keep the excerpts you cite, with repository, commit and path).
6. Threat model. The attacker is an ordinary account: it can deploy contracts, tokens and hooks, create pools and send any public transaction. Victims are ordinary liquidity providers, swappers and ERC-6909 claim holders in pools that do not use the attacker's tokens or hooks. Do not record or pursue anything that needs an operator, governance, a sequencer, a token issuer or a third-party rebasing token.
7. Earlier material in this directory (`REPORT.md`, `OPCODES.md`, `FINDINGS.md`, `CLEARED.md`, `CANARY.md`, `PLANT-MATRIX.md`, `state/ledger.json`, `cycles/001` to `cycles/044`) is not a premise. You may open it only as an address book: to find a client repository, a commit, an endpoint that answers a method, or a predeploy address. Every statement you hand back must rest on something you fetched or ran in this cycle. Results of cycle 45 (`cycles/045/<unit>/RESULT.md`, `cycles/045/chain-catalog/catalog.json`) may be used where your brief names them.
8. A "clean" statement needs a check with teeth: before you trust a passing test, an UNSAT or an agreeing differential, plant a fault (in a private copy of the function, or in the reference side of the differential) and show the same check fails, returns SAT or reports a difference. Record each negative control.
9. Drop a hypothesis as soon as it cannot break one of the four invariants for an ordinary attacker.
10. Do not open the audit reports under `/home/user/v4-core/docs/security/`. They describe an earlier state of the code, so using them falls under rule 1 until the owner says otherwise.
11. Do not compute, print or record a hash, a length or any other fingerprint of this checkout's compiled PoolManager, and do not read one of the deployed PoolManager from any source. Put side by side, the two would be the comparison rule 1 forbids.
12. Use only the RPC endpoints listed in `state/networks.json`. If one refuses or rate-limits, stop that method on that network and record it. Do not switch to another provider to get the same answer.

## The four invariants

1. The attacker's net value over all currencies never rises.
2. The PoolManager's withdrawable balance of each currency covers what honest accounts are entitled to (liquidity, fees owed, ERC-6909 claims) plus accrued protocol fees.
3. Every honest user can withdraw all liquidity, fees and claims.
4. Lock, deltas, nonzero-delta count and synced reserves are clean at transaction boundaries and intact across reverted and out-of-gas subcalls.

## What to hand back

Write `<work dir>/RESULT.json` and `<work dir>/RESULT.md`. Your final message is read by the coordinator: facts only.

- Every difference or defect: the `src/` file and line, the network or engine with repository, commit, file and line (or the RPC method, endpoint, block and returned bytes), the exact input, the value the specification gives and the value observed, which invariant it could break and how an ordinary account would reach it through the PoolManager.
- What is clean, with the domain covered, the number of cases or the solver result, and the negative control.
- What the check could not cover read-only.
- Exact commands, seeds and commits.

A break of one of the four invariants goes first, in one sentence, before anything else.
