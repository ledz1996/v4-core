#!/usr/bin/env python3
"""Write cycles/042/op-stack-custom-gas.research.json from the facts collected in this work directory."""
import json, os
W = "research/network-risk/cycles/042/op-stack-custom-gas.work"
CELO_PM = "0x288dc841A52FCA2707c6947B3A777c5E56cd87BC"
XL_PM = "0x360e68faccca8ca495c1b759fd9eee466db9fb32"
FACE = "0x471EcE3750Da237f93B8E339c536989b8978a438"
TX = "0xf25fad637d6b0be67b4f67f62faa2b93f231efef2a8dd0178e1c36777d4350b0"

celo_summary = (
    "A3 fails on Celo, grade A. The CELO token proxy " + FACE + " is a second face of the native asset: balanceOf(x) returns the native balance of x in wei, "
    "and transfer moves native balance from the caller to the recipient through precompile 0xfd with msg.value 0 and without running the recipient's code. "
    "At block 84200231 the PoolManager held 6091.580105828554011495 CELO as native balance and the face reported the same number.")
xl_summary = (
    "The face clause of A3 holds on X Layer, grade C. The chain has a native asset, OKB with 18 decimals, moved by msg.value. "
    "No address was found that answers balanceOf with the native balance, and neither client source registers a precompile that reads or moves native balance. "
    "Both WOKB contracts are wrappers with their own ledgers: at block 77332164 the PoolManager held 282.408649547412192877 native OKB and 73.468044930135901723 WOKB at 0xe538905cf8410324e03A5A23C1c177a474D59b2b.")

profiles = [
 {"chainId": 42220, "lens": "L3", "summary": celo_summary, "deltas": [
   {"delta": "Deployed token implementation 0xfea1b35f1d5f2a58532a70e7a32e6f2d3bc4f7b1 (8,810 bytes, sha256 62211cef...) was disassembled. Offset 0x05 to 0x0f reverts on any nonzero CALLVALUE for every function. balanceOf at offset 0x12c1 is one BALANCE opcode on the argument. The internal transfer at offset 0x0c65 to 0x0d70 makes a CALL with value 0 to address 0xfd with 96 bytes: from, to, amount. Revert strings: transfer value exceeded balance of sender, transfer attempted to reserved address 0x0.",
    "source": W + "/raw/celo_token_impl.asm (eth_getCode on https://forno.celo.org at block 0x504cb27)", "relevance": "high"},
   {"delta": "Mined transaction " + TX + " in block 84199563 has value 0 and calls Universal Router 0xe2023F3FA515cF070e07fD9d51c1d236e07843f4. Its receipt holds one Transfer log of the CELO token from 0x8cf6d3eb74da9e339a38f193e3fb267000ee9cdf to the PoolManager for 1319378495021994758 wei. The PoolManager native balance was 6090224949647258659385 wei at block 84199562 and 6091544328142280654143 wei at block 84199563. The rise is 1319378495021994758 wei, equal to the log. Both balances were checked by Merkle account proofs against the stateRoot of each header. No other transaction of that block emitted a PoolManager log or a CELO token log that names the PoolManager. A take or settle with no swap emits no log, so the exact match of the two numbers is what excludes another flow.",
    "source": W + "/raw/celo_tx_receipt.json, raw/celo_proof_check.jsonl, raw/celo_block_84199563_logs.json", "relevance": "high"},
   {"delta": "Client source, Go: the transfer precompile at 0xfd accepts only the CELO token address as caller, refuses a static context, takes 96 bytes (from, to, value), checks the balance of from and moves value between the two native balances. It makes no call to the recipient. Client source, Rust: the same rules. The public endpoints report reth v2.2.0-74cc8bb, which is tag celo-kona/reth-v1.0-celo-hooks-v4 of celo-org/reth. The Rust file was read at the head commit of celo-org/celo-kona, which may be newer than the running binary.",
    "source": "https://github.com/celo-org/op-geth/blob/c69d62ac387bd3f90e76ce13702cf3f781ec0faa/core/vm/celo_contracts.go and https://github.com/celo-org/celo-kona/blob/cd4c0a026088defb394294478ff56869e4c74fb4/crates/celo-revm/src/precompiles/transfer.rs", "relevance": "high"},
   {"delta": "Read-only eth_call with a state override at block 84200231, same answer from https://forno.celo.org (reth) and https://celo.drpc.org. A probe contract with 10 CELO sent 1 CELO to the PoolManager three ways. Plain value call with empty calldata: failed, PoolManager balance unchanged at 6091.580105828554011495. Face transfer with msg.value 0: returned 32 bytes true, PoolManager native balance and face balance both rose to 6092.580105828554011495, probe native balance fell from 10 to 9 CELO. Face transfer with msg.value 1 wei: reverted. Constructor selfdestruct with the PoolManager as beneficiary: PoolManager native and face balance both rose to 6093.580105828554011495.",
    "source": W + "/raw/celo_probe_forno_reth.json and raw/celo_probe_drpc.json", "relevance": "high"},
   {"delta": "Because balanceOf is the BALANCE opcode, the face balance of the PoolManager already contains the msg.value of a payable call while that call runs. This follows from the bytecode and was not exercised on chain.",
    "source": W + "/raw/celo_token_impl.asm offset 0x12c1 to 0x12e1", "relevance": "high"},
   {"delta": "The wrapped native predeploy 0x4200000000000000000000000000000000000006 is a separate ledger. In a state override call a 1 CELO deposit and transfer to the PoolManager left the PoolManager native balance unchanged and raised its wrapped balance from 0 to 1.",
    "source": W + "/raw/celo_wrapprobe_0x4200000000000000000000000000000000000006.json", "relevance": "none"}]},
 {"chainId": 196, "lens": "L3", "summary": xl_summary, "deltas": [
   {"delta": "The public endpoints report reth/v2.3.0-f60420a/xlayer/v0.0.7. okx/xlayer-reth at commit 4cc00f9 has version 0.0.7 and pins okx/reth f60420a and the submodule okx/optimism 68c911fb. The precompile table of op-revm at that commit holds the Ethereum precompiles plus P256VERIFY, the bn254 pairing variants and the BLS12-381 set. The node crates add no precompile. The Go client okx/op-geth at tag v0.0.7 lists addresses 0x01 to 0x11 and 0x0100 only.",
    "source": "https://github.com/okx/optimism/blob/68c911fb417135a06e0333e1abca7213bd9c11f4/rust/op-revm/src/precompiles.rs and https://github.com/okx/op-geth/blob/707d34e14f90555a766bee474c33d83241c32c77/core/vm/contracts.go", "relevance": "high"},
   {"delta": "On chain at block 77332164: of the 255 addresses with code in 0x4200..00 to 0x4200..ff, two answer balanceOf(PoolManager). 0x..0006 (WOKB predeploy, 2,846 bytes) answers 0 and 0x..0013 answers 26533028, while the PoolManager native balance is 282408649547412192877 wei. Addresses 0x01 to 0x1ff give no answer equal to the native balance. WOKB 0xe538905cf8410324e03A5A23C1c177a474D59b2b answers 73468044930135901723.",
    "source": W + "/raw/xlayer_predeploys.json and raw/xlayer_low_scan.json (https://rpc.xlayer.tech)", "relevance": "high"},
   {"delta": "Read-only state override calls at block 77332164, same answer from https://rpc.xlayer.tech and https://xlayer.drpc.org. Plain value call of 1 OKB to the PoolManager with empty calldata: failed, balance unchanged. Deposit of 1 OKB into either WOKB contract and transfer to the PoolManager: PoolManager native balance unchanged at 282.408649547412192877, wrapped balance up by 1, wrapper native balance up by 1. Constructor selfdestruct with the PoolManager as beneficiary: PoolManager native balance rose to 283.408649547412192877.",
    "source": W + "/raw/xlayer_probe_0xe538905cf8410324e03A5A23C1c177a474D59b2b.json, raw/xlayer_probe_drpc.json, raw/xlayer_wrapprobe_0xe538905cf8410324e03A5A23C1c177a474D59b2b.json", "relevance": "low"},
   {"delta": "The chain runs the OP Stack custom gas token predeploys. L1Block 0x4200..0015 answers isCustomGasToken true and symbol OKB. LiquidityController 0x4200..002a sends native value with a selfdestructing SafeSend contract, which would raise a balance without calling the recipient, and its mint is limited to authorised minters. A call to mint(PoolManager, 1) from an ordinary address reverts with 0x5fbc4ede, the selector of LiquidityController_Unauthorized.",
    "source": "https://github.com/okx/optimism/blob/68c911fb417135a06e0333e1abca7213bd9c11f4/packages/contracts-bedrock/src/L2/LiquidityController.sol and " + W + "/raw/xlayer_lc_mint_call.json", "relevance": "low"},
   {"delta": "Mined transaction 0xe0912f9a89c48edcbfd478d2d0c20f96422dd076215f825f846a19b6276bc9a2 in block 77332163 carries value 19523897762797 wei and succeeded, so native value moves by msg.value on this chain. eth_getProof is refused on https://rpc.xlayer.tech and https://xlayerrpc.okx.com (method not whitelisted) and fails on https://xlayer.drpc.org (unknown state), so no balance on X Layer was tied to a state root.",
    "source": W + "/raw/xlayer_tx_value.json", "relevance": "low"},
   {"delta": "The okx/optimism tree also holds XlayerTxBlacklist.sol and XlayerGaslessWhitelist.sol. They concern who may send transactions and who pays fees. They were seen and not examined, because the brief is the native face only.",
    "source": "https://github.com/okx/optimism/tree/68c911fb417135a06e0333e1abca7213bd9c11f4/packages/contracts-bedrock/src/L2", "relevance": "low"}]}]

cleared = [
 {"chainIds": [196], "lens": "L3", "check": "Does any address on X Layer answer balanceOf with the native balance and move native balance in transfer",
  "result": "C. None found. A token contract cannot debit the native balance of its caller without a client hook, and both client sources at the pinned commits register only the standard precompiles. The predeploy range and addresses 0x01 to 0x1ff were scanned on chain and no answer equals the PoolManager native balance. The negative rests on source reading and RPC answers, and no proof was available.",
  "source": "https://github.com/okx/optimism/blob/68c911fb417135a06e0333e1abca7213bd9c11f4/rust/op-revm/src/precompiles.rs"},
 {"chainIds": [196], "lens": "L3", "check": "Can an ordinary account use LiquidityController.mint to push OKB into the PoolManager",
  "result": "C. No. The source at commit 68c911fb reverts for a caller that is not an authorised minter, and the deployed contract reverts with the same error selector 0x5fbc4ede for an ordinary caller at block 77332164.",
  "source": "https://github.com/okx/optimism/blob/68c911fb417135a06e0333e1abca7213bd9c11f4/packages/contracts-bedrock/src/L2/LiquidityController.sol"},
 {"chainIds": [42220, 196], "lens": "L3", "check": "Are the wrapped native tokens (0x4200000000000000000000000000000000000006 on both chains, 0xe538905cf8410324e03A5A23C1c177a474D59b2b on X Layer) a second face of the native balance",
  "result": "D. No. In state override calls a deposit and a transfer of 1 unit to the PoolManager left the PoolManager native balance unchanged and raised only the wrapped ledger. The evidence is RPC answers, equal on two endpoints per chain.",
  "source": W + "/raw/xlayer_wrapprobe_0xe538905cf8410324e03A5A23C1c177a474D59b2b.json"},
 {"chainIds": [42220], "lens": "L3", "check": "Is there a second face on Celo besides the CELO token proxy",
  "result": "D. None found. Addresses 0x01 to 0x1ff give no balanceOf answer equal to the PoolManager native balance at block 84200231, and the registry proxy 0x000000000000000000000000000000000000ce10 reverts on balanceOf. Both client sources name one token address as the only permitted caller of precompile 0xfd.",
  "source": W + "/raw/celo_low_scan.json"}]

assumption = {"id": "A3", "perChain": [
 {"chainId": 42220, "fails": True, "face": FACE,
  "unit": "same as native: balanceOf(x) is the BALANCE opcode on x, in wei with 18 decimals. At block 84200231 the PoolManager native balance and the face balance were both 6091580105828554011495. The chain has a native asset, CELO.",
  "transferRequires": "msg.value must be 0, because the implementation reverts on any nonzero value. The caller's native balance must cover the amount and the recipient must not be address(0). transfer needs no allowance, transferFrom needs one. The token calls precompile 0xfd with (caller, recipient, amount), which moves native balance and runs no code at the recipient. The call returns 32 bytes true and emits Transfer. A take of the token currency therefore pays out of the same native balance that a take of address(0) pays out of.",
  "canForceNativeIn": "yes, two routes. First, CELO token transfer or transferFrom to the contract with msg.value 0: the contract's native balance rises by the amount and none of its code runs. Second, a contract that selfdestructs with the target as beneficiary. A plain value call with empty calldata to the PoolManager fails because it has no receive function.",
  "grade": "A",
  "evidence": "Mined transaction " + TX + " (block 84199563, value 0): one CELO token Transfer log of 1319378495021994758 wei to the PoolManager, and the PoolManager native balance rose by exactly that amount between blocks 84199562 and 84199563, both balances verified by account proofs against the header state roots. The headers were not tied to an L1 output root. Supporting material: disassembly of the deployed implementation 0xfea1b35f1d5f2a58532a70e7a32e6f2d3bc4f7b1, the transfer precompile source in celo-org/op-geth c69d62ac and celo-org/celo-kona cd4c0a02, and state override calls on two endpoints with equal results. The selfdestruct route rests on the state override calls only, grade D."},
 {"chainId": 196, "fails": False, "face": "",
  "unit": "no face. The native asset is OKB with 18 decimals, and msg.value and balance use the same unit. The WOKB contracts at 0x4200000000000000000000000000000000000006 and 0xe538905cf8410324e03A5A23C1c177a474D59b2b keep their own ledgers, one WOKB per OKB held by the wrapper.",
  "transferRequires": "not applicable, there is no face. Native OKB moves only as the value of a call or a transaction, or as a selfdestruct payout. A WOKB transfer moves the wrapper's ledger and leaves native balances unchanged.",
  "canForceNativeIn": "yes, by the one route every Cancun EVM has: a contract that selfdestructs in its constructor with the target as beneficiary. In a state override call this raised the PoolManager native balance from 282.408649547412192877 to 283.408649547412192877 OKB. No face route exists. LiquidityController.mint would also raise a balance without a call, and it is limited to authorised minters.",
  "grade": "C",
  "evidence": "Client source at pinned commits: okx/xlayer-reth 4cc00f9 (matches the version string reth/v2.3.0-f60420a/xlayer/v0.0.7 served by the endpoint) with okx/optimism 68c911fb op-revm precompiles.rs, and okx/op-geth 707d34e1 core/vm/contracts.go. Neither registers a precompile that reads or moves native balance. On chain at block 77332164: predeploy range and low address scan, probes of both WOKB contracts on two endpoints. eth_getProof was refused on all three public endpoints, so the answer has no proof and no mined transaction for the negative."}]}

doc = {"unit": "op-stack-custom-gas", "_lenses": ["L3"], "profiles": profiles, "findings": [], "cleared": cleared, "leads": [], "assumption": assumption}
out = "research/network-risk/cycles/042/op-stack-custom-gas.research.json"
json.dump(doc, open(out, "w"), indent=1)
print("wrote", out)
