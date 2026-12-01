#!/usr/bin/env python3
"""Assemble cycles/043/hyperevm.research.json from the raw files of this work directory."""
import json, os, sys, glob, statistics

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(W), "hyperevm.research.json")
PM = "0x12D4Fd9C5DeDd00ab8a0bCe2CF0167bbf94b6B1F"


def n(x):
    return f"{x:,}"


# ---- system transaction scans
scans = []
for p in sorted(glob.glob(os.path.join(W, "raw", "systx-5*.json"))):
    scans.append(json.load(open(p)))
lo = min(s["start"] for s in scans)
hi = max(s["end"] for s in scans)
blocks = sum(s["end"] - s["start"] + 1 for s in scans)
systx = sum(s["systemTxs"] for s in scans)
native = [t for s in scans for t in s["native"]]
failed_batches = sum(s["failedBatches"] for s in scans)
gas_limits = sorted(set(t["gas"] for t in native))
mult = sum(1 for t in native if t["value"] % 10**10 == 0)
status = json.load(open(os.path.join(W, "raw", "systx-status.json")))
rows = status["rows"]
recips = len(status["codeLens"])
recips_code = sum(1 for v in status["codeLens"].values() if v > 0)

# ---- headers
hdr = json.load(open(os.path.join(W, "raw", "headers-A-52723649-52723712.json")))
fees = [int(h["baseFeePerGas"], 16) for _, h in sorted(hdr.items(), key=lambda kv: int(kv[0]))]
anchor = hdr["52723712"]
fmin, fmed, fmax = min(fees), int(statistics.median(fees)), max(fees)
fa = int(anchor["baseFeePerGas"], 16)
fh = json.load(open(os.path.join(W, "raw", "feehistory-rpc.hyperlend.finance.json")))["result"]
fhf = [int(x, 16) for x in fh["baseFeePerGas"]][:-1]
samp = json.load(open(os.path.join(W, "raw", "headers-sample-40000000-52723712-640.json")))
sf = [int(h["baseFeePerGas"], 16) for h in samp.values()]

base_fee = {
    "headers": "52723649 to 52723712, each hash recomputed from the header fields, 63 parent links checked, same hashes from three endpoints (two nanoreth replicas and one hl-node host)",
    "secondsSpannedBy64Headers": int(anchor["timestamp"], 16) - int(hdr["52723649"]["timestamp"], 16),
    "minWei": fmin, "medianWei": fmed, "maxWei": fmax, "atAnchorWei": fa,
    "cost58000GasWei": 58000 * fa, "cost94000GasWei": 94000 * fa,
    "cost58000GasRangeWei": [58000 * fmin, 58000 * fmax],
    "cost94000GasRangeWei": [94000 * fmin, 94000 * fmax],
    "below1e12Wei": {"58000": 58000 * fmin < 10**12, "94000": 94000 * fmin < 10**12},
    "feeHistory1024GradeD": {"oldestBlock": int(fh["oldestBlock"], 16), "minWei": min(fhf), "medianWei": int(statistics.median(fhf)), "maxWei": max(fhf)},
    "sample640HeadersGradeD": {"fromBlock": 40000000, "toBlock": 52723712, "minWei": min(sf), "medianWei": int(statistics.median(sf)), "maxWei": max(sf)},
    "baseFeeBelowWhichRoundCostsUnder1e12Wei": {"58000": 10**12 // 58000, "94000": 10**12 // 94000},
}

SRC_SYNC = "https://github.com/hyperliquid-dex/hyper-evm-sync/blob/d0945c699d9d4774417f4355b10744e7cd420df8"
SRC_NANO = "https://github.com/hl-archive-node/nanoreth/blob/7cf264f51ee1dfa50048e97a621c4f2a3c505d14"
WORK = "research/network-risk/cycles/043/hyperevm.work"

ok_rows = [r for r in rows if r["A"]["status"] == ["0x1"] and r["A"] == r["B"] and r["A"]["balAfter"] - r["A"]["balBefore"] == r["value"]]
failed_rows = [r for r in rows if "0x0" in r["A"]["status"]]
assert len(ok_rows) == len(rows) and not failed_rows, (len(ok_rows), len(rows))
log_row = [r for r in rows if r["block"] == 52690537][0]
mined = (f" Mined examples of the success case: the {len(rows)} transfers that went to contracts (blocks {', '.join(str(r['block']) for r in rows)}) all have status 1 in the block receipts of two replicas, "
         "and each recipient's balance rose from the block before by exactly the value. "
         f"In block {log_row['block']} the transfer of {n(log_row['value'])} wei to {log_row['to']} (a {log_row['codeLen']} byte contract that delegatecalls the address in its EIP-1967 implementation slot for any calldata) "
         "has a receipt with one log emitted by the recipient, with 0x2222222222222222222222222222222222222222 as the indexed sender and the value as data: the recipient's code ran with that sender and that msg.value.")
scan_sentence = (f"In blocks {lo} to {hi} ({n(blocks)} blocks) eth_getSystemTxsByBlockNumber on two hl-node hosts returned {n(systx)} system transactions, "
                 f"{len(native)} of them native transfers from 0x2222222222222222222222222222222222222222 with empty calldata; every one has gas limit {', '.join(n(g) for g in gas_limits)} "
                 f"and {mult} of {len(native)} values are multiples of 1e10 wei. They went to {recips} distinct recipients, {recips_code} of which have code. "
                 "No transfer to a contract failed in that window, so the revert case has no mined example in this file.")

summary = (
    "A3 holds on HyperEVM. The two public replay clients (hyperliquid-dex/hyper-evm-sync at d0945c69 and hl-archive-node/nanoreth at 7cf264f5), the code deployed at the three system addresses "
    "0x2222222222222222222222222222222222222222, 0x3333333333333333333333333333333333333333 and 0x5555555555555555555555555555555555555555, and the 31 precompile addresses "
    "(0x01 to 0x0a and 0x0800 to 0x0814) define no address whose balanceOf(PoolManager) follows the PoolManager's native balance. The native asset is HYPE in wei with 18 decimals. "
    "An ordinary account can raise the PoolManager's native balance with SELFDESTRUCT inside its own transaction; a transfer from HyperCore arrives as a value call with 30,000 gas and reverts at the PoolManager. "
    f"Base fee in the 64 headers 52723649 to 52723712: lowest {n(fmin)} wei, median {n(fmed)} wei, highest {n(fmax)} wei, and {n(fa)} wei at block 52723712. "
    f"At {n(fa)} wei, 58,000 gas costs {n(58000 * fa)} wei and 94,000 gas costs {n(94000 * fa)} wei, both above 1e12 wei. "
    "The block producer hl-node is closed and its binary download answered HTTP 403 on 2026-12-01, headers carry a zero state root and no endpoint serves eth_getProof, so nothing here is tied to consensus by proof, "
    "and what each read precompile computes rests on RPC answers (grade D)."
)

deltas = [
    {"delta": "The chain installs three system contracts by direct state write: 0x2222222222222222222222222222222222222222 (122 bytes) and 0x5555555555555555555555555555555555555555 (WHYPE, 2,041 bytes) at block 1, and 0x3333333333333333333333333333333333333333 (CoreWriter, 544 bytes) at block 7,578,299 in hyper-evm-sync and 7,578,300 in nanoreth. The genesis allocation has two accounts: 0x2222... with 1e27 wei and the WHYPE code with three storage slots.",
     "source": f"{SRC_SYNC}/src/run.rs lines 38 to 58 and src/state.rs lines 30 to 41; {SRC_NANO}/src/chainspec/genesis.json and src/node/evm/executor.rs lines 177 to 206",
     "relevance": "low"},
    {"delta": "Transfers from HyperCore are system transactions: legacy transactions with gas price 0 and no signature, run before the user transactions of a block with a base fee of 0 and the sender check of EIP-3607 switched off. The producer names the sender: 0x2222222222222222222222222222222222222222 for a native transfer, a token system address 0x2000... or another address it assigns for token calls. In the 1,218 system transactions of blocks 52721000 to 52722999 only the 21 sent from 0x2222... carry value.",
     "source": f"{SRC_SYNC}/src/run.rs lines 122 to 128 and 217 to 238; {SRC_NANO}/src/node/types/reth_compat.rs lines 225 to 273 and src/node/primitives/transaction.rs lines 38 to 58",
     "relevance": "low"},
    {"delta": "Read precompiles sit at 0x0800 upward. Both replay clients answer them from a table stored in the block, indexed by calldata and gas limit, and give them no access to accounts.",
     "source": f"{SRC_SYNC}/src/precompile.rs lines 11 to 27; {SRC_NANO}/src/node/evm/executor.rs lines 103 to 125 and 366 to 458",
     "relevance": "none"},
    {"delta": "Headers carry a zero state root and no endpoint serves eth_getProof, so an account balance cannot be tied to a header by proof.",
     "source": f"{WORK}/raw/headers-A-52723649-52723712.json; eth_getProof on https://rpc.hyperliquid.xyz/evm and https://rpc.hyperlend.finance/archive answered Method not found",
     "relevance": "low"},
]

unit_text = (
    "No face exists. The native asset is HYPE in wei with 18 decimals; msg.value and BALANCE use the same unit. In a read-only call at block 52723712 a contract holding 1e18 wei that runs SELFDESTRUCT "
    "raised BALANCE(PoolManager) from 9,133,751,600,250,460,811 to 10,133,751,600,250,460,811 wei, a change of exactly 1e18. "
    "HyperCore keeps a separate ledger of HYPE with 8 decimals (spotMeta token index 150: weiDecimals 8, evmContract null, grade D), and the native system transfers seen in the scan carry values that are multiples of 1e10 wei. "
    "That ledger is reachable from the EVM only through the read precompile 0x0801, which takes 64 bytes of (address, token index) with no selector and reverts on balanceOf calldata; it returned three zero words for the PoolManager and token 150."
)

transfer_text = (
    "Not applicable: no system address, precompile or client rule moves native balance on behalf of another account. In both replay clients a native balance changes only inside EVM execution: as the value of a transaction, a call or a create, "
    "debited from the sender or caller; by SELFDESTRUCT, debited from the contract that runs it; as the gas debit and refund of the sender; and as the fee credit to the block beneficiary, which is the zero address. "
    "Neither tree contains a direct balance write other than the genesis balance of 0x2222222222222222222222222222222222222222. "
    "A system transaction is the one case where an account is debited without a signature. The producer names its sender; in 1,218 system transactions sampled the only senders with value are 0x2222..., and the PoolManager's nonce is 1, so it has never been the sender of any transaction. "
    "The contract at 0x2222... has one path: with empty calldata it accepts any msg.value, emits Received(sender, value) and stops; with any calldata it reverts, so balanceOf and transfer revert. It needs a msg.value and debits only the account that sends it. "
    "CoreWriter at 0x3333... accepts the single selector 0x17938e13, takes no value and makes no call. WHYPE at 0x5555... is a WETH9 copy: deposit needs msg.value, balanceOf reads its own mapping, transfer moves ledger entries and no native balance. "
    "A transfer from the PoolManager through any of these with no value attached moves no native balance: run locally with the PoolManager address as caller, transfer(address,uint256) reverted on 0x2222... and 0x3333..., and on 0x5555... it reverted with an empty ledger and moved only the ledger after a deposit. "
    "The deployed PoolManager code (24,009 bytes) does not contain the selector 0x17938e13."
)

force_text = (
    "Yes, one way. A contract that runs SELFDESTRUCT with the PoolManager as beneficiary credits its whole balance with no call into the PoolManager, inside the attacker's own transaction, so it can sit between sync and settle. "
    "Read in revm-context 43.0.3 (journal/inner.rs line 674; crate checksum equals the nanoreth lock file) and in revm 19.2.0 (journaled_state.rs line 502; checksum equals the hyper-evm-sync lock file), both run with the Cancun rules, "
    "and shown at +1e18 wei in a state override call on three hl-node hosts and two nanoreth replicas (grade D). "
    "The other candidates fail. A plain call of 1 wei with empty calldata to the PoolManager reverts (it has no receive and no fallback function). "
    "A HYPE transfer from HyperCore to the PoolManager's address is a system transaction that calls the recipient with the value, empty calldata and 30,000 gas, so the PoolManager's code runs and reverts and no balance is credited; "
    "the same call sent as eth_call from 0x2222... with 30,000 gas reverted on all four endpoints. A mined transfer shows the recipient's code does run: in block 52690537 the receipt of the transfer to 0x270a9d32f893a5d3ff1878185010894dd890593d carries a log emitted by that recipient. I found no mined transfer from HyperCore to a contract without a payable path in 36,000 blocks, so the revert case is read from source and from that call. "
    "Fee credits go to the zero address. There are no withdrawals, no block rewards and no deposit transaction type."
)

evidence_text = (
    "Searched: (1) the system contract list and genesis of hyper-evm-sync at d0945c69 (src/run.rs lines 24 to 58 and 319 to 328, src/state.rs lines 30 to 41) and of nanoreth at 7cf264f5, tag nb-20261130-2 "
    "(src/chainspec/genesis.json, src/node/evm/executor.rs lines 177 to 206): three contracts, 0x2222..., 0x3333... and 0x5555.... "
    "(2) The code at those three addresses by eth_getCode at block 52723712 from five endpoints, byte-equal across endpoints and byte-equal to the code embedded in both source trees (122, 544 and 2,041 bytes), disassembled, and run in a local EVM with the PoolManager address as subject and caller: "
    "balanceOf(PoolManager) reverts on 0x2222... and 0x3333...; on 0x5555... it returned 0 with the PoolManager's native balance at 9e18 wei and at 500e18 wei, 2e18 after a 2e18 deposit, and stayed at 1e18 when the native balance was set to 0. "
    "(3) The precompile set: both clients build the Cancun set 0x01 to 0x0a and add replay entries from 0x0800 to the highest address named in the block (default 0x080d; nanoreth reserves 0x0800 to 0x08ff). A replay entry returns the bytes recorded in the block for the same calldata and gas limit and has no access to accounts, "
    "so no precompile can move a balance, and its answer cannot follow a balance that changes inside the block. "
    "(4) An RPC scan (grade D) of 304 addresses, 0x01 to 0x1f, 0x100 and 0x07f0 to 0x08ff, on the official endpoint with balanceOf(PoolManager) and with transfer sent from the PoolManager: 0x0800 to 0x0808 and 0x080a to 0x0814 revert on both; "
    "0x0809 returns one 32 byte word for any calldata, the HyperCore block number (1,241,386,276 in the scan and 1,241,392,956, 1,241,392,983 and 1,241,392,993 in three calls some minutes later with other calldata), which is unrelated to any balance and differs from 1, so the transfer check at src/types/Currency.sol:68 rejects it; "
    "0x02, 0x03 and 0x04 return a hash or a copy of the calldata; every other address returns nothing. "
    "(5) No code at 0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000, 0x4200000000000000000000000000000000000006, 0x0000000000000000000000000000000000001010, 0x000000000000000000000000000000000000800a, 0x471ece3750da237f93b8e339c536989b8978a438, "
    "the other twelve repeated-digit addresses, or the token system addresses 0x2000000000000000000000000000000000000000, ...0001 and ...0096 (grade D). "
    + scan_sentence + mined +
    " Limits: hl-node, the only block producer, is closed and https://binaries.hyperliquid.xyz/Mainnet/hl-node answered HTTP 403, so the producer was not read; the two replay clients reproduce its receipts and replay its precompile answers. "
    "Headers carry a zero state root and eth_getProof is not served, so no balance is proven against a header. The official endpoint and rpc.hypurrscan.io evaluate eth_call at the latest block whatever block is named (NUMBER returned 52,725,288 for a call that named 52,723,712)."
)

per_chain = {
    "chainId": 999,
    "fails": False,
    "face": "",
    "unit": unit_text,
    "transferRequires": transfer_text,
    "canForceNativeIn": force_text,
    "grade": "C",
    "baseFee": base_fee,
    "evidence": evidence_text,
}

cleared = [
    {"chainIds": [999], "lens": "L3",
     "check": "Does the code deployed at the three HyperEVM system addresses give balanceOf(PoolManager) a value that follows the PoolManager's native balance, or let transfer move native balance with no value attached?",
     "result": "B. The code at 0x2222222222222222222222222222222222222222 (122 bytes, sha256 89c9f51d82a9ec4b...), 0x3333333333333333333333333333333333333333 (544 bytes, fd053fae53aa5ff7...) and 0x5555555555555555555555555555555555555555 (2,041 bytes, f7d3c155f5cbc8c0...) is the same from five endpoints at block 52723712 and equals the bytes embedded in hyper-evm-sync and in nanoreth. "
               "Run in a local EVM (forge, Cancun, three tests pass) with the PoolManager address holding 9e18 wei: balanceOf reverts on 0x2222... and on 0x3333...; transfer from the PoolManager reverts on both and the PoolManager keeps 9e18 wei. "
               "A 1e18 wei value call with empty calldata from the PoolManager to 0x2222... lowers the PoolManager by 1e18, raises 0x2222... by 1e18 and logs Received(PoolManager, 1e18); a zero value call moves nothing. "
               "On 0x5555... balanceOf(PoolManager) is 0 at a native balance of 9e18 and of 500e18 wei; after deposit with 2e18 wei it is 2e18 and the native balance is 498e18; transfer of 1e18 to another account changes no native balance; with the native balance set to 0 the ledger still reads 1e18. "
               "The disassembly of 0x5555... has the eleven WETH9 selectors, one SELFBALANCE (totalSupply), one CALL (withdraw) and no BALANCE opcode.",
     "source": f"{WORK}/model/test/Faces.t.sol; {WORK}/raw/model-forge.log; {WORK}/raw/code-0x2222222222222222222222222222222222222222.asm; {SRC_SYNC}/src/run.rs; {SRC_NANO}/src/node/evm/executor.rs"},
    {"chainIds": [999], "lens": "L3",
     "check": "Can a precompile of HyperEVM act as a face of the native asset: answer balanceOf(PoolManager) with the native balance, or move native balance on transfer?",
     "result": "C for the structure, D for the answers. Both replay clients use the Cancun precompiles 0x01 to 0x0a, which are functions of calldata, and replay entries at 0x0800 upward that return bytes recorded in the block for the same calldata and gas limit. "
               "Neither kind receives the journal or an account, so a transfer call cannot move a balance, and one stored answer per calldata and gas limit cannot follow a balance that changes between sync and settle. "
               "By RPC on the official endpoint, of 304 addresses probed with balanceOf(PoolManager) 274 return nothing, 20 read precompiles (0x0800 to 0x0808, 0x080a to 0x0814) and 0x05, 0x06, 0x07, 0x09 answer PrecompileError, 0x08 and 0x0a run out of gas, 0x02, 0x03 and 0x04 return a function of the calldata, "
               "and 0x0809 returns the HyperCore block number for any calldata. The producer's own definition of the read precompiles was not read: the hl-node binary download answered HTTP 403.",
     "source": f"{SRC_SYNC}/src/precompile.rs lines 11 to 45; {SRC_NANO}/src/node/evm/executor.rs lines 103 to 145 and 366 to 458, src/node/evm/factory.rs lines 134 to 157, src/evm/api/mod.rs lines 33 to 55; {WORK}/raw/precompile-scan-O.json"},
    {"chainIds": [999], "lens": "L3",
     "check": "Does the client write a native balance outside EVM execution, or run a transaction whose sender is an account that did not sign it, in a way that could debit the PoolManager?",
     "result": "C, with two implementations in agreement. hyper-evm-sync writes one balance directly, 1e27 wei to 0x2222222222222222222222222222222222222222 at genesis (src/state.rs line 35); nanoreth has the same balance in its genesis file and no other balance write in src/node or src/evm. "
               "Every later change comes out of revm. The only unsigned transactions are system transactions. hyper-evm-sync sets the sender to 0x2222... for empty calldata and to the system address of the token otherwise (src/run.rs lines 223 to 227); nanoreth takes the sender the producer supplies and falls back to that rule. In the 1,218 system transactions of blocks 52721000 to 52722999 the senders are 0x2222... (21, each with value and empty calldata), token system addresses 0x2000... (511), 0x6b9e773128f453f5c2c60935ee2de2cbc5390a24 (428) and 0xc20699185c15d0a2fd65779bb5d69f5b0b113c00 (258); the last three kinds carry no value and call transfer(address,uint256) or selector 0x6ddde35e (grade D). The nonce of the PoolManager is 1 on three endpoints while 0x2222... is at 1,097,419, so no transaction of any kind has had the PoolManager as sender. Which senders the producer may name is decided in closed code. "
               "hyper-evm-sync asserts that the receipts it computes equal the producer's receipts for system and user transactions (src/run.rs lines 236 and 264). "
               "The state patches in both trees remove one account's changes in 18 blocks between 1,467,569 and 1,531,366, and the PoolManager address has no code at block 1,531,366.",
     "source": f"{SRC_SYNC}/src/run.rs and src/state.rs; {SRC_NANO}/src/node/evm/executor.rs lines 44 to 49 and 241 to 320, src/node/evm/patch.rs, src/node/types/reth_compat.rs lines 225 to 273; {WORK}/raw/systx-senders-52721000-52722999.json; {WORK}/raw/nonces.log"},
    {"chainIds": [999], "lens": "L3",
     "check": "Can an ordinary account raise the PoolManager's native balance without a call into a payable function?",
     "result": "C for the source, D for the calls. Yes, by SELFDESTRUCT: revm-context 43.0.3 (journal/inner.rs line 674) and revm 19.2.0 (journaled_state.rs line 502) add the balance of the executing contract to the target before any other step and never call the target; both crates' checksums equal the lock files of nanoreth and hyper-evm-sync, and both clients run the Cancun rules. "
               "In a read-only call with a state override at block 52723712 on rpc.hyperlend.finance, rpc.purroofgroup.com and hyperliquid-json-rpc.stakely.io, and at the latest block on rpc.hyperliquid.xyz and rpc.hypurrscan.io, BALANCE(PoolManager) went from 9,133,751,600,250,460,811 to 10,133,751,600,250,460,811 wei. "
               "Both trees list 18 early blocks under the comment \"Improper self destructs\" where the producer and revm disagreed on the destroyed account; the patch drops that account's changes only, and the override call on the hl-node hosts shows the credit to the beneficiary as the producer computes it today. "
               "No by a transfer from HyperCore: that is a value call from 0x2222... with 30,000 gas into the recipient's code, and the same call to the PoolManager reverts in eth_call on four endpoints. "
               + scan_sentence + mined,
     "source": f"https://static.crates.io/crates/revm-context/revm-context-43.0.3.crate; https://static.crates.io/crates/revm/revm-19.2.0.crate; {WORK}/raw/selfdestruct-override-0x3248000-rpc.hyperlend.finance.json; {WORK}/raw/systx-status.json; {WORK}/raw/systx-{lo}-52698999.json; {WORK}/raw/receipts-52690537-rpc.hyperlend.finance.json"},
    {"chainIds": [999], "lens": "L3",
     "check": "What is the base fee in recent headers and what do 58,000 and 94,000 gas cost in the native unit?",
     "result": f"B for the 64 headers, D for the longer windows. Headers 52723649 to 52723712 (62 seconds, 63 small blocks of 3,000,000 gas and one big block of 30,000,000 gas): each hash recomputed from its fields, parent links intact, same hashes from two nanoreth replicas and one hl-node host. "
               f"Base fee lowest {n(fmin)} wei, median {n(fmed)} wei, highest {n(fmax)} wei, {n(fa)} wei at block 52723712. 58,000 gas costs {n(58000 * fmin)} to {n(58000 * fmax)} wei (0.0000058 HYPE at the low end) and 94,000 gas costs {n(94000 * fmin)} to {n(94000 * fmax)} wei. "
               f"Both are above 1e12 wei; a round of 58,000 gas would cost under 1e12 wei only at a base fee under {n(10**12 // 58000)} wei. "
               f"Over the 1,024 headers from {int(fh['oldestBlock'], 16)} by eth_feeHistory the lowest is {n(min(fhf))} wei, the median {n(int(statistics.median(fhf)))} wei and the highest {n(max(fhf))} wei. "
               f"In 640 headers sampled evenly from block 40,000,000 to 52,723,712 on one endpoint the lowest is {n(min(sf))} wei and the highest {n(max(sf))} wei. No header seen is below 100,000,000 wei. "
               "The rule that sets the base fee is in the closed producer; in nanoreth the check of the base fee against the parent header is commented out (src/node/consensus/mod.rs lines 92 to 96).",
     "source": f"{WORK}/raw/headers-A-52723649-52723712.json; {WORK}/raw/headers-64.log; {WORK}/raw/feehistory-rpc.hyperlend.finance.json; {WORK}/raw/headers-sample-40000000-52723712-640.json"},
]

doc = {
    "unit": "hyperevm",
    "_lenses": ["L3"],
    "profiles": [{"chainId": 999, "lens": "L3", "summary": summary, "deltas": deltas}],
    "findings": [],
    "cleared": cleared,
    "leads": [],
    "assumption": {"id": "A3", "perChain": [per_chain]},
}
json.dump(doc, open(OUT, "w"), indent=1)
print("wrote", OUT, "scan", lo, hi, blocks, systx, len(native), "failed batches", failed_batches, "rows", len(rows), "failed to contracts", len(failed_rows))
