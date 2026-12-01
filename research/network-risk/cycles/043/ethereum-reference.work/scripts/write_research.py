"""Assemble cycles/043/ethereum-reference.research.json from the facts recorded under raw/."""
import json, os, sys
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(os.path.dirname(W), "ethereum-reference.research.json")
bf = json.load(open(os.path.join(W, "raw/basefee.json")))
pr = json.load(open(os.path.join(W, "raw/proofs.json")))
pm = [a for a in pr["accounts"] if a["label"] == "PoolManager"][0]
assert bf["chainedToFinalizedHash"] and bf["atFinalized"] == 63019353 and pm["balance"] == 48604982442119575178382
GETH = "https://github.com/ethereum/go-ethereum/blob/9dffe6e976cbbb87a84c5fd395448f0950290def/"
EVM2 = "https://github.com/alloy-rs/evm2/blob/66687c18b34d3bdbb899f5eb7605070615c03475/"
RETH = "https://github.com/paradigmxyz/reth/blob/b9abbcc1b982755baa9021e6874e2e58936ca65f/"
WD = "research/network-risk/cycles/043/ethereum-reference.work/"
c = bf["costWei"]; fh = bf["feeHistory1024"]
fee_text = ("Base fee in the 64 headers 26533821 to 26533884, each hashed and chained by parentHash to the finalized hash: "
            f"lowest {bf['min']:,} wei, median {bf['median']:,} wei, highest {bf['max']:,} wei, and {bf['atFinalized']:,} wei (0.063 gwei) at block 26533884. "
            f"At {bf['atFinalized']:,} wei, 58,000 gas costs {c['atFinalized']['58000']:,} wei (0.00000366 ETH) and 94,000 gas costs {c['atFinalized']['94000']:,} wei (0.00000592 ETH), before any priority fee. "
            f"Across the 64 headers the range is {c['min']['58000']:,} to {c['max']['58000']:,} wei for 58,000 gas and {c['min']['94000']:,} to {c['max']['94000']:,} wei for 94,000 gas. "
            f"A fee history call over the last 1,025 base fees (grade D, one endpoint) gave lowest {fh['min']:,}, median {fh['median']:,}, highest {fh['max']:,} wei, "
            f"so 58,000 gas cost between {fh['costWei']['min']['58000']:,} and {fh['costWei']['max']['58000']:,} wei and 94,000 gas between {fh['costWei']['min']['94000']:,} and {fh['costWei']['max']['94000']:,} wei. "
            "Every one of these costs is above 1e12 wei.")
searched = ("Searched: the precompile tables of go-ethereum at commit 9dffe6e (tag v1.17.9, the version in the extraData of mainnet block 26533852) and of evm2 at commit 66687c1, "
            "which reth v2.11.0 (commit b9abbcc) pins and loads through Precompiles::base; the system address constants of both; the mainnet chain spec of go-ethereum; "
            "the 8,893 accounts of the genesis allocation as shipped by both clients; and the code proven at 27 addresses in the state of finalized block 26533884.")
d = {
 "unit": "ethereum-reference",
 "_lenses": ["L3"],
 "profiles": [{
   "chainId": 1, "lens": "L3",
   "summary": ("A3 holds on Ethereum mainnet. No precompile, system contract or genesis address answers balanceOf(PoolManager) with the PoolManager's native balance, and no address other than the PoolManager can lower that balance. "
               "The native unit is wei in msg.value, BALANCE and SELFBALANCE. An ordinary account can raise the native balance of a contract that has no payable function with SELFDESTRUCT, inside its own transaction. " + fee_text),
   "deltas": [
     {"delta": "None for A3. Mainnet has 18 precompiles (0x01 to 0x11 and 0x0100) that compute on calldata only, 5 system contracts with code, no predeploy namespace and no code in the genesis allocation. The active fork is Osaka with the BPO2 blob schedule (bpo2Time 1767747671). The chain spec carries no amsterdamTime.",
      "source": GETH + "params/chainspecs/mainnet.json", "relevance": "none"},
     {"delta": "Client source already names addresses for a later fork: the EIP-8282 builder deposit and exit contracts (0x0000BFF46984E3725691FA540A8C7589300D8282, 0x000064D678505AD48F8CCB093BC65613800E8282), the EIP-7997 factory (0x4e59b44847b379578588920cA78FbF26c0B4956C) and EIP-7708 transfer logs emitted with the system caller 0xfffffffffffffffffffffffffffffffffffffffe as log address. The three contracts already have code on mainnet equal to the source constants, with no balanceOf selector and no BALANCE opcode. The system caller has no code. EIP-7708 writes logs and adds no callable face.",
      "source": GETH + "params/protocol_params.go#L244-L273", "relevance": "low"}
   ]}],
 "findings": [],
 "cleared": [
   {"chainIds": [1], "lens": "L3",
    "check": "Does the genesis allocation put code at any address, which is the only way a genesis address could be a native face?",
    "result": "A. The allocation shipped in go-ethereum (mainnetAllocData) and the one shipped in reth (mainnet.json) each decode to 8,893 accounts with a balance only: 0 with code, 0 with a nonce, 0 with storage, 72,009,990.49948 ETH in total. The state root computed locally from each allocation is 0xd7f8974fb5ac78d9ac099b9ad5018bedc2ce0a72dad1827a1709da30580f0544, equal to the stateRoot of block 0, and the header of block 0 hashes to 0xd4e56740f876aef8c010b86a40d5f56745a118d0906a34e69aec8c0db1cb8fa3, the MainnetGenesisHash constant in the client source. An allocation with code at any address would give a different root.",
    "source": WD + "raw/genesis_alloc.json (scripts/genesis.py); " + GETH + "core/genesis_alloc.go#L24"},
   {"chainIds": [1], "lens": "L3",
    "check": "Is any precompile address a native face: does it hold code, or does the client compute its answer from account balances?",
    "result": "A for the code, B for the behaviour. Account proofs walked from the state root of finalized block 26533884 show the empty code hash at 0x01 to 0x11 and at 0x0100. In go-ethereum the precompile interface is Run(input []byte) with no state argument, and the Osaka set is exactly those 18 addresses. In evm2 every base precompile is wrapped as f(message input, gas) and base_precompiles(OSAKA) yields the same 18 addresses. Neither table holds a token, a balance reader or a transfer function. In a read-only call at block 26533992 with the PoolManager's native balance overridden to 1 wei and then to 1e24 wei, balanceOf(PoolManager) at each of the 18 addresses gave the same answer in both runs on a reth v2.11.0 node and on a geth v1.17.5 node: empty data at 0x01 and 0x0100, a hash of the calldata at 0x02 and 0x03, the calldata itself at 0x04, an error at the rest.",
    "source": GETH + "core/vm/contracts.go#L50-L54 and #L152-L172; " + EVM2 + "crates/evm2/src/precompiles/table.rs#L474-L527 and precompiles/mod.rs#L237-L289; " + RETH + "crates/ethereum/evm/src/factory.rs#L81-L82; " + WD + "raw/proofs.json, raw/faces_reth_publicnode.json, raw/faces_geth_blockrazor.json"},
   {"chainIds": [1], "lens": "L3",
    "check": "Is any system contract a native face: the EIP-4788 beacon roots contract, the EIP-2935 history contract, the EIP-7002 withdrawal request contract, the EIP-7251 consolidation request contract or the deposit contract?",
    "result": "A. The code at each address was fetched, hashed and matched to the code hash in an account proof walked from the state root of finalized block 26533884. The four request and history contracts (97, 83, 504 and 414 bytes) equal the constants in go-ethereum's protocol_params.go byte for byte. None of the five contains the balanceOf selector 0x70a08231, the transfer selector 0xa9059cbb, or a BALANCE or SELFBALANCE opcode in a linear disassembly. The deposit contract (6,358 bytes) dispatches on four selectors: supportsInterface, deposit, get_deposit_count and get_deposit_root. balanceOf(PoolManager) reverts at all five on both nodes, with either override of the PoolManager's balance.",
    "source": WD + "raw/proofs.json, raw/system_code_vs_geth_source.json, raw/code_*.hex; " + GETH + "params/protocol_params.go#L244-L263; " + EVM2 + "crates/evm2/src/evm/system.rs#L28-L59"},
   {"chainIds": [1], "lens": "L3",
    "check": "Can any address other than the PoolManager lower the PoolManager's native balance, with or without value attached?",
    "result": "C. In go-ethereum at commit 9dffe6e every write of a native balance outside tests, tools and the state package is one of these: Transfer in core/evm.go, which debits the caller of a CALL or CREATE or the sender of a transaction; SELFDESTRUCT, which debits the contract that executes it; the gas purchase and refund of the transaction sender; the priority fee credit to the block's fee recipient; the withdrawal credit; block rewards before the merge; the DAO fork at block 1,920,000; and the genesis allocation. A debit therefore needs the debited account's own code or its own signature. A search of core/, core/vm/, core/types/ and params/ for balanceOf and erc20 found nothing. I read this enumeration in one client only.",
    "source": GETH + "core/evm.go#L137-L149; core/vm/instructions.go#L932-L963; core/state_transition.go#L517 and #L818 and #L1102; core/state_processor.go#L233-L241"},
   {"chainIds": [1], "lens": "L3",
    "check": "Can an ordinary account raise the native balance of a contract that has no payable function, and can it do so between two calls of one transaction?",
    "result": "B for SELFDESTRUCT, A for withdrawals. SELFDESTRUCT credits the whole balance of the executing contract to the beneficiary with no call into the beneficiary, in go-ethereum (opSelfdestruct6780) and in evm2 (selfdestruct). In a read-only call with a state override at block 26533992, a contract holding 1 ether that runs SELFDESTRUCT(PoolManager) raised the PoolManager's balance from 48,627.505817434352467457 ETH to 48,628.505817434352467457 ETH, the same on the reth node and on the geth node. This route sits inside the attacker's own transaction, so it can be placed between sync and settle. A plain call of 1 wei with empty calldata to the PoolManager reverted on both nodes. I did not locate a mined SELFDESTRUCT into a contract without a payable function, so this half stays at B. Withdrawals: in finalized block 26533884 the 16 withdrawals went to 8 addresses, two of them contracts of 3,816 bytes. For each, the balance proven at block 26533883 and at block 26533884 differs by exactly the withdrawn amount (for example 0xa8894a95ab429d5490b6bd68d98db136010d3054: 0.113540470312500000 ETH to 0.125164503312500000 ETH, withdrawal 11,624,033 gwei), and none of the 8 is the sender or target of a transaction in that block. A withdrawal is applied after the last transaction of a block, so it cannot fall between two calls of one transaction, and its block is chosen by the consensus layer. Priority fees reach only the block's fee recipient, which needs a proposer or builder and is outside the threat model.",
    "source": GETH + "core/vm/instructions.go#L932-L963; core/state_processor.go#L233-L241; " + EVM2 + "crates/evm2/src/evm/mod.rs#L2088-L2129 and crates/evm2/src/block/ethereum/execution.rs#L568-L570; " + WD + "raw/faces_reth_publicnode.json, raw/faces_geth_blockrazor.json, raw/withdrawals_26533884.json"},
   {"chainIds": [1], "lens": "L3",
    "check": "What do 58,000 and 94,000 gas cost at the base fee in recent headers?",
    "result": "A for the 64 chained headers, D for the 1,025 fee history values. " + fee_text + " The finalized execution header 26533884 hashes to 0x47f1e1b7b59a142a1446350ebebe83401a4a7c99365911b8f04340c5c593ebdb on three endpoints, and the beacon block at slot 15773952, reported finalized by one public beacon API, carries that hash, the same state root and base_fee_per_gas 63019353. I did not verify a sync committee signature.",
    "source": WD + "raw/basefee.json, raw/finalized_header.json, raw/beacon_block_15773952.json, raw/fee_history_1024.json (scripts/basefee.py, scripts/headers.py)"}
 ],
 "leads": [],
 "assumption": {
   "id": "A3",
   "perChain": [{
     "chainId": 1,
     "fails": False,
     "face": "",
     "unit": "No face exists. The native asset is ETH in wei with 18 decimals, and msg.value, BALANCE and SELFBALANCE use that one unit: a 1 ether (1e18 wei) balance sent by SELFDESTRUCT raised BALANCE(PoolManager) by exactly 1e18, and withdrawals stated in gwei raised proven balances by exactly amount times 1e9 wei. The PoolManager held 48,604.982442119575178382 ETH at finalized block 26533884 by account proof.",
     "transferRequires": "Not applicable: no client-defined address moves native balance on behalf of another account. Native value moves only as the value of a call, a create or a transaction, debited from the caller or sender, or by SELFDESTRUCT, debited from the contract that executes it. No transfer from the PoolManager can be started by another address, with or without value attached. A transfer to the PoolManager with no msg.value is possible only through SELFDESTRUCT or a consensus layer withdrawal.",
     "canForceNativeIn": "Yes. Route 1: a contract that runs SELFDESTRUCT with the target as beneficiary. Any amount, no code runs at the target, and it happens inside the attacker's transaction, so it can sit between sync and settle. Shown at +1 ETH on the PoolManager in a state override call on a reth node and on a geth node, and read in both client sources. Route 2: a beacon chain withdrawal whose withdrawal credentials name the target. It needs a validator deposit, lands after the last transaction of a block chosen by the consensus layer, and so cannot fall between two calls of one transaction. Seen mined in block 26533884 for 8 recipients, two of them contracts. A plain value call with empty calldata to the PoolManager reverts. The priority fee credit needs a block proposer and is out of scope.",
     "grade": "B",
     "baseFee": {"headers": "26533821 to 26533884, chained by hash to the finalized block", "minWei": bf["min"], "medianWei": bf["median"], "maxWei": bf["max"], "atFinalizedWei": bf["atFinalized"],
                 "cost58000GasWei": c["atFinalized"]["58000"], "cost94000GasWei": c["atFinalized"]["94000"],
                 "cost58000GasRangeWei": [c["min"]["58000"], c["max"]["58000"]], "cost94000GasRangeWei": [c["min"]["94000"], c["max"]["94000"]],
                 "feeHistory1025GradeD": {"minWei": fh["min"], "medianWei": fh["median"], "maxWei": fh["max"]}},
     "evidence": (searched + " Grade A parts: the genesis state root recomputed from both allocations equals block 0, with no code in any of the 8,893 accounts; account proofs from the state root of finalized block 26533884 show empty code at the 18 precompile addresses and at the system caller, and code at the 5 system contracts that equals the client source constants and contains no balanceOf selector and no BALANCE opcode; the withdrawal credits are proven at two consecutive state roots. "
                  "Grade B parts: two clients that share no code, go-ethereum and evm2 under reth, agree on the precompile list, on precompiles taking calldata only, on the system addresses and on SELFDESTRUCT crediting the beneficiary, and nodes of both clients gave the same balance-independent answers at all 27 addresses. "
                  "Grade C part: the list of every native balance write was read in go-ethereum only. "
                  "The overall grade is B because the statement that no other client-defined address exists rests on source reading in two clients. "
                  "Limits: I did not read Nethermind, Besu or Erigon. The finalized header was matched to one public beacon API answer and no sync committee signature was checked. An ordinary account can deploy a contract whose balanceOf(x) returns BALANCE(x); such a contract is defined by its deployer and cannot debit the PoolManager, and I did not scan mainnet for one because a scan over RPC is grade D. "
                  "Refusals recorded: the GitHub API returned 403 for the evm2 tree, so the commit was fetched over git; two public endpoints returned 429 during proofs and three refused proofs at the depth of the finalized block, so proofs came from another public endpoint and were checked against the state root locally.")
   }]
 }
}
json.dump(d, open(out, "w"), indent=1)
print("wrote", out)
