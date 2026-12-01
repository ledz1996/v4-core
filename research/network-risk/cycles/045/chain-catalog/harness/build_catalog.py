#!/usr/bin/env python3
"""Builds catalog.json, RESULT.json and RESULT.md for chain-catalog (cycle 045).
Run: python3 -I harness/build_catalog.py   (from the work directory)
All evidence strings point at files under raw/ (RPC answers, script in harness/) or at
source commits that were fetched in this run (excerpts under raw/source_excerpts/)."""
import json, os
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PM = {  # lever legend
 "P1": "CALL transfer(address,uint256) on a currency address, from the PoolManager (take, and sending out ERC-20)",
 "P2": "STATICCALL balanceOf(address) on a currency for the PoolManager (sync, settle)",
 "P3": "CALL hook functions on a hook address chosen by the pool creator (low 14 address bits pick the calls)",
 "P4": "CALL unlockCallback(bytes) on msg.sender of unlock",
 "P5": "plain CALL with native value to any recipient (take of address(0))",
 "T":  "transient storage wiped at end of transaction",
 "V":  "msg.value (settle) / own native balance / checked arithmetic",
}

E = []
def add(**k): E.append(k)

# ---------------------------------------------------------------- MECHANISM 1
add(id="M1-CELO", mech=1, status="confirmed", networks=[42220],
 title="CELO native asset has a full ERC-20 face at 0x471EcE3750Da237f93B8E339c536989b8978a438",
 mechanism=("balanceOf(x) returns x.balance and transfer(to,v) calls the transfer precompile at 0xfd, which moves native balance from the caller's caller to `to` "
            "without creating an EVM frame for `to` (no recipient code runs). The precompile only accepts the CELO token contract as caller; the token is callable by anyone, "
            "is not payable, has 18 decimals (same as the native unit) and rejects to==address(0)."),
 evidence=[
  "RPC https://forno.celo.org block 0x5052f30 (raw/celo_polygon_probe.json): eth_getCode(0x471E..)=2585 bytes sha256[:16]=cdbcf2c8f3277ee8; name='Celo native asset', symbol='CELO', decimals=0x12; balanceOf(PoolManager)=0x14a193de7eea41442fa and eth_getBalance(PoolManager)=0x14a193de7eea41442fa (equal).",
  "RPC same block: eth_call to 0x..fd from the PoolManager -> error 'unable to call transfer from unpermissioned address' (caller gate).",
  "celo-org/op-geth @ c69d62ac387bd3f90e76ce13702cf3f781ec0faa core/vm/celo_contracts.go L19-117 (raw/source_excerpts/celo_op-geth_c69d62ac_transfer_precompile.txt): TransferPrecompileAddress=0xfd, caller must equal addresses.CeloToken, readOnly -> ErrWriteProtection, CanTransfer then ctx.Transfer (balance move only), from/to warmed since Jovian.",
  "celo-org/celo-monorepo @ 4c7f82ccca95bb92cb73a1f375db8037245790f7 packages/protocol/contracts/common/GoldToken.sol L71-80, L224-226, L248-266: balanceOf=_owner.balance; transfer -> _transferWithCheck (to!=0, value<=balanceOf(msg.sender)) -> TRANSFER.call(abi.encode(msg.sender,to,value)).",
 ],
 levers=["P1","P2","V"],
 ordinary_account_attempt=("Create a pool pairing the CELO face with address(0): both names are backed by the same native balance, so try to get one native inflow credited under both ids "
   "(settle{value} as native, and a balanceOf delta after sync(face) as the face), or to take face tokens against a native-only credit. Note settle() with a synced ERC-20 reverts if msg.value>0, "
   "so the face credit can only come from native arriving without msg.value (SELFDESTRUCT force-feed in a creation tx) between sync and settle."),
 notes="Hook-address flags of the token: low14=0x2438 -> invalid hook address (BEFORE_SWAP_RETURNS_DELTA without BEFORE_SWAP).")

add(id="M1-POLYGON", mech=1, status="confirmed", networks=[137],
 title="POL native asset is mirrored at the MRC20 contract 0x0000000000000000000000000000000000001010 (balanceOf follows native, transfer needs msg.value == value)",
 mechanism=("balanceOf(x) returns x.balance (18 decimals). transfer(to,v) is payable and returns false unless msg.value == v; when it passes it forwards v with Solidity .transfer (2300 gas stipend, so recipient code runs with 2300 gas) and refuses to==the MRC20 itself. "
            "Because the PoolManager calls it with value 0, any amount>0 returns false (ERC20TransferFailed) and only amount 0 succeeds, and amount 0 to a contract without a payable fallback reverts."),
 evidence=[
  "RPC https://polygon-bor-rpc.publicnode.com block 0x5dba52c (raw/celo_polygon_probe.json): code 5315 bytes sha256[:16]=2fc83432559fa97e; decimals 0x12; balanceOf(PoolManager)=0x2b4ebe33c13823a9cfdc0 = eth_getBalance(PoolManager).",
  "RPC block 0x5dba539 (raw/polygon_mrc20_calls.json): eth_call transfer(0x11..11,1) from PoolManager -> 0x..00 (false); transfer(.,0) to EOA -> true; transfer(.,0) to Permit2 (no receive) -> revert; same call with value=1 -> true; transfer to the MRC20 itself -> revert \"can't send to MRC20\".",
  "maticnetwork/contracts @ 26597015dfd67d1d1ded3dacebce35de99b6f983 (master) contracts/child/MRC20.sol L84-86, L92-97, L103-109 (raw/source_excerpts/maticnetwork-contracts_26597015_MRC20.txt). The deployed bytecode was not diffed against this source; the eth_call results above are the behavioural proof.",
 ],
 levers=["P1","P2","P3","V"],
 ordinary_account_attempt=("Pool with currency 0x1010: P1 can never move value (always false for amount>0), so any credit in that currency is unwithdrawable; the only way to obtain a positive settle delta is native arriving without msg.value "
   "(force-feed) after sync(0x1010). Also 0x1010 has hook flags AFTER_INITIALIZE|AFTER_DONATE (valid hook address): a pool naming it as hook makes initialize/donate call an unknown selector and revert."))

add(id="M1-ARC", mech=1, status="confirmed", networks=[5042],
 title="USDC is the native asset (18 decimals) with an ERC-20 face at 0x3600000000000000000000000000000000000000 (6 decimals, same balance)",
 mechanism=("balanceOf(x) returns floor(x.balance / 1e12) and transfer(to,v) moves v*1e12 of the same native balance through the Native Coin Authority precompile 0x1800..0000, which only accepts the face as caller, "
            "reverts on the zero address and on blocklisted from/to, and does not run recipient code. A value CALL to the face address itself is rejected ('Blocked address')."),
 evidence=[
  "RPC https://rpc.mainnet.arc.io block 0x2083322 (raw/arc_face.json, raw/arc_blocked.json): face code 1798 bytes sha256[:16]=d06405421b354a12, decimals 6, symbol USDC; native(PoolManager)=2805851874254772541202097, face balanceOf(PoolManager)=2805851874254 = floor(native/1e12).",
  "RPC (raw/arc_face.json): transfer(0x11..,1) from PoolManager -> true; transfer to 0x0 -> 'ERC20: transfer to the zero address'; the same call with value=1 -> 'Blocked address'; eth_call with value to the face from PoolManager -> 'Blocked address' (raw/arc_blocked.json).",
  "circlefin/arc-node @ 6e764023ee6515fe70573e123ed2db912a7207b4 crates/precompiles/src/native_coin_authority.rs L43-44, L120, L212, L300-340 (ALLOWED_CALLER=NATIVE_FIAT_TOKEN_ADDRESS; zero-address and blocklist checks; transfer() balance move + EIP-7708 log).",
  "Official spec https://docs.arc.io/arc/references/evm-differences.md and /arc/concepts/stablecoin-native-model.md (two interfaces, one balance; 18 vs 6 decimals; truncation; 'do not pair native against the face').",
 ],
 levers=["P1","P2","P5","V"],
 ordinary_account_attempt=("Pair address(0) with the face in one pool (they are one asset) and try rounding games: P2 floors to 6 decimals while msg.value credits 18-decimal wei, so look for amounts below 1e12 wei that move PoolManager's native balance without moving balanceOf, and for a native credit that is withdrawn through the face (or the reverse) with a mismatch in units."))

add(id="M1-OP-LEGACY-ETH", mech=1, status="confirmed", networks=[10, 7777777],
 title="Legacy ETH ERC-20 mirror at 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000 on Optimism and Zora only: balanceOf = native balance, every mutator reverts",
 mechanism=("LegacyERC20ETH returns x.balance for balanceOf(x) (decimals 18, totalSupply 0, name 'Ether', symbol 'ETH') and reverts 'LegacyERC20ETH: <fn> is disabled' for transfer (even amount 0), transferFrom, approve and mint; a value-bearing call reverts. "
            "The address has no code on Base, Unichain, World Chain, Ink, Soneium, Celo and X Layer."),
 evidence=[
  "RPC https://mainnet.optimism.io block 0x98d6ed8 and https://rpc.zora.energy block 0x342e7cf (raw/legacy_eth_dead0000.json, harness/legacy_eth.py): code 3671 bytes sha256[:16]=1aa6745308017f58 on both; balanceOf(PoolManager) equals eth_getBalance(PoolManager) (OP 0xd8dbff96c8207737d, Zora 0x21e8ffc18ce283c); transfer(1 wei), transfer(0), transferFrom, mint, approve each revert with the 'is disabled' message; balanceOf with value=1 reverts.",
  "raw/op_predeploy_code.json: eth_getCode(0xDead..0000) is empty on 8453, 130, 480, 57073, 1868, 42220, 196 (block numbers inside the file). The source file of LegacyERC20ETH was not found at the op-contracts v1.4.0 tag path, so behaviour rests on the eth_call results and the 3671-byte code, not on source.",
 ],
 levers=["P1","P2"],
 ordinary_account_attempt=("Name the mirror as a currency: sync/settle would read the PoolManager's native balance, take() always reverts, so only a native inflow without msg.value (force-feed) inside the sync->settle window can produce a delta, and that credit could never be withdrawn in this currency."))

add(id="M1-TEMPO", mech=1, status="confirmed", networks=[4217],
 title="Tempo has no native token: BALANCE returns 0, eth_getBalance returns a placeholder, transactions must carry value 0; assets are TIP-20 precompile tokens (6 decimals)",
 mechanism=("eth_getBalance answers a fixed placeholder for every address while the BALANCE/SELFBALANCE opcodes return the real state balance (0). The Tempo transaction spec requires every call value to be 0. "
            "Stablecoins are TIP-20 tokens implemented as precompiles whose account code is the single byte 0xef at addresses 0x20c0...; they answer balanceOf and transfer like an ERC-20 but add TIP-403 transfer policies, receive policies and virtual-address forwarding."),
 evidence=[
  "RPC https://rpc.mainnet.tempo.xyz block 0x3150d11 (raw/tempo_probe.json): eth_getBalance of PoolManager, of 0x0 and of 0x11..11 all return 0x9612084f0316e0ebd5182f398e5195a51b5ca47667d4c9b26c9b26c9b26c9b2; pathUSD (0x20c0..0000) code is the single byte 0xef, decimals 6, balanceOf(PoolManager)=0x4817bd674, transfer(.,1) from PoolManager returns true.",
  "RPC block 0x3150d53 (raw/tempo_balance_opcode.json, eth_call with state override code CALLER BALANCE / SELFBALANCE): both return 0 for the PoolManager.",
  "tempoxyz/tempo @ f34489d0a8717fb55e4904b31bd90dad98724840 crates/node/src/rpc/mod.rs L82-85, L337 (NATIVE_BALANCE_PLACEHOLDER); official spec https://tempo.com/developers/docs/protocol/transactions/spec-tempo-transaction.md ('Every call MUST have value = 0').",
 ],
 levers=["P1","P2","P5","V"],
 ordinary_account_attempt=("Native currency is unusable (settle credits msg.value=0, take of address(0) can only send 0); try a pool on a TIP-20 whose issuer is the attacker (issuer powers: pause, policies, burnAt) -- outside the stated threat model for victims in other pools."))

add(id="M1-HYPEREVM", mech=1, status="confirmed", networks=[999],
 title="HYPE is the native asset; 0x2222...2222 is a payable system contract that credits the sender's HyperCore account; spot-token system addresses 0x20.. are code-less",
 mechanism=("A native value CALL to 0x2222..2222 runs a 122-byte receive() that emits Received(msg.sender, amount) and HyperCore credits msg.sender's Core account with that HYPE; for linked ERC-20s a Transfer event to the token's 0x20.. system address credits the event's `from` on Core. "
            "No ERC-20 face of native HYPE exists (WHYPE 0x5555..5555 is an ordinary wrapper). The 0x20.. addresses have no code, so transfer() to them succeeds with empty return data (accepted by Currency.transfer) and balanceOf reverts on the extcodesize check."),
 evidence=[
  "RPC https://rpc.hyperliquid.xyz/evm block 0x324a94d (raw/hyperevm_probe.json): 0x2222..2222 code 122 bytes sha256[:16]=89c9f51d82a9ec4b, balanceOf/transfer revert, eth_call with value=1 from PoolManager succeeds; 0x2000..00c8, 0x2000..0000, 0x2000..0001 have no code and return 0x for transfer; WHYPE 0x5555..5555 code 2041 bytes, balanceOf(PoolManager)=0xae3395c0079cf8b2 vs native 0x7ec19ab00f959a8b (no duality).",
  "Official spec (raw/source_excerpts/hyperliquid_docs_core_evm_transfers.txt, https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/hyperevm/hypercore-less-than-greater-than-hyperevm-transfers): system addresses, Received event, 'tokens are credited by a system transaction that calls transfer(recipient, amount) on the linked contract as the system address, where recipient is the sender of the sendAsset action'.",
 ],
 levers=["P1","P5"],
 ordinary_account_attempt=("Set a recipient of take(address(0)) or of a linked token to a system address: the amount is credited to the PoolManager's own HyperCore account, which only a Core-side signature (the PoolManager has none) could move; only the taker's own funds are affected."),
 notes="HyperEVM node code is closed; everything here rests on RPC answers and the official docs. CoreWriter (0x3333..3333) reverts for balanceOf/transfer selectors; its flags 0x3333 are an invalid hook address.")

add(id="M1-XLAYER", mech=1, status="confirmed", networks=[196],
 title="OKB is the native asset (OP-stack custom gas token via NativeAssetLiquidity/LiquidityController); no ERC-20 face follows it",
 mechanism=("LiquidityController (0x4200..002a) reports gasPayingTokenName/Symbol 'OKB' and lets owner-authorised minters move native value out of NativeAssetLiquidity (0x4200..0029) with a SafeSend selfdestruct-style transfer to an arbitrary address (no CALL value into the recipient's code). "
            "The WOKB contract 0xe538905cf8410324e03A5A23C1c177a474D59b2b and the 0x4200..0006 wrapper are ordinary wrappers: their balanceOf does not follow the native balance."),
 evidence=[
  "RPC https://rpc.xlayer.tech block 0x49c64c3 (raw/xlayer_probe.json): LiquidityController gasPayingTokenName()='OKB', symbol()='OKB', minters(PoolManager)=false, NativeAssetLiquidity version 1.0.0 with native balance 0; WOKB balanceOf(PoolManager)=0x3fdb2b4c8fa705f22 vs native 0xf5d9985dee8f6d0f9; raw/op_predeploy_impl.json: impl slots of 0x..29 and 0x..2a are c0d3..0029 / c0d3..002a on 196 only.",
  "ethereum-optimism/optimism @ 6f1ba79592847aaa91451e581377576156c47119 packages/contracts-bedrock/src/L2/LiquidityController.sol and NativeAssetLiquidity.sol (raw/source_excerpts/optimism_6f1ba795_*.txt): mint() requires minters[msg.sender], pays via `new SafeSend{value}(_to)`.",
 ],
 levers=["V","P5"],
 ordinary_account_attempt="Nothing reachable by an ordinary account: minting is minter-gated (operator).")

add(id="M1-NEGATIVES", mech=1, status="confirmed", networks=[10,8453,130,7777777,480,57073,1868,42220,196,56,43114,143,4326,42161,4663,99901],
 title="Checked and found NOT to be a native face",
 mechanism=("OP-stack wrapper 0x4200..0006 is a WETH9-style token (Wrapped Ether / Wrapped OKB) on all nine OP-derived chains: balanceOf is its own ledger, not the native balance. "
            "Unassigned OP predeploy proxies (every 0x4200..00xx has the 2055/2059-byte proxy) revert with 'Proxy: implementation not initialized' for balanceOf, transfer and value calls, so they are not no-op tokens. "
            "BNB system contracts 0x1000-0x2006 revert for balanceOf/transfer (except 0x2003/0x2005 which answer balanceOf and revert on transfer with a custom error). Avalanche native-asset precompiles are deprecated. Arbitrum precompiles revert for both selectors. Monad: 0x1000/0x1001 revert 'method not supported'/empty; 0x0100 returns empty; WMON is ordinary."),
 evidence=[
  "raw/op_face_calls.json (balanceOf of 0x4200..0006 vs native on 9 chains), raw/op_unset_proxy_calls.json (blocks 0x98d70f4 / 0x3db0932 / ...), raw/bsc_probe.json (block in file), raw/arbitrum_probe.json (blocks in file), raw/system_contract_probe.json (Monad, Avalanche, MegaETH, Tempo).",
  "ava-labs/coreth @ cde9154e68214f6a0763801436bc5bb76a26a50a params/hooks_libevm.go L58-84: Banff and Granite precompile maps map 0x0100..0000/01/02 to DeprecatedContract; RPC eth_call on 0x0100..0001/02 reverts with empty data (raw/system_contract_probe.json).",
 ],
 levers=["P1","P2"],
 ordinary_account_attempt="No face to exploit; these addresses can only be used as dead currencies of the caller's own pool.")

# ---------------------------------------------------------------- MECHANISM 2
add(id="M2-ARB-DEPOSIT", mech=2, status="confirmed", networks=[42161,4663,99901],
 title="L1->L2 ETH deposits credit any L2 address by a bare balance move, no EVM frame",
 mechanism=("ArbitrumDepositTx is processed in the tx processor by MintBalance(from) followed by core.Transfer(from,to,value) and returns before any EVM call, so an L1 depositor can raise the native balance of any L2 address (including the PoolManager, which has no receive()) with no CALL and no recipient code. "
            "An on-chain filter (tx-hash keyed, delayed messages only, operator-added) can redirect such a deposit to a filtered-funds recipient; Robinhood Chain has it enabled from 1782295200 (0x6a3baaa0 = 2026-06-24 10:00 UTC), Arbitrum One and Elysium report 0."),
 evidence=[
  "OffchainLabs/nitro @ ccc5c828d9ea22f161efc784bac4d4a6559b7e59 arbos/tx_processor.go L237-266 (raw/source_excerpts/nitro_ccc5c828_deposit_tx.txt).",
  "RPC ArbOwnerPublic(0x6b).getTransactionFilteringFrom() = 0 (42161), 0x6a3baaa0 (4663), 0 (99901) (raw/arb_txfiltering.txt); getNativeTokenManagementFrom()=0 and no native-token owners on all three (raw/arb_native_token_mgmt.txt), so ArbNativeTokenManager mint/burn is unusable.",
 ],
 levers=["P5","V","P2"],
 ordinary_account_attempt="Force-feed native value into the PoolManager (baseline-possible with SELFDESTRUCT in a creation tx on every chain) and see whether any currency read via balanceOf (faces, or sync of an ERC-20 whose balance includes native) counts it; no accounting path credits it in native.")

add(id="M2-AVAX-ATOMIC", mech=2, status="confirmed", networks=[43114],
 title="Atomic ImportTx credits AVAX (and multicoin assets) to any C-Chain address in the block state transition",
 mechanism="EVMStateTransfer adds Outs[i].Amount * X2C rate to Outs[i].Address with state.AddBalance for the AVAX asset (AddBalanceMultiCoin for other assets) outside any EVM call; the destination is chosen by the importer, so the PoolManager's native balance can be raised with no CALL.",
 evidence=["ava-labs/coreth @ cde9154e68214f6a0763801436bc5bb76a26a50a plugin/evm/atomic/import_tx.go L333-349 (raw/source_excerpts/coreth_cde9154e_import_tx.txt)."],
 levers=["V","P5"], ordinary_account_attempt="Donation only; PoolManager native accounting uses msg.value, not its balance.")

add(id="M2-OP-DEPOSIT", mech=2, status="confirmed", networks=[10,8453,130,7777777,480,57073,1868,42220,196],
 title="OP-stack deposit transactions mint to `from` (the L1 sender, aliased for contracts) before the EVM runs",
 mechanism="state_transition adds msg.Mint to msg.From and then executes the deposit as a normal call; a failing call leaves the mint with `from`. The recipient `to` is called with the value (its code runs), so the PoolManager (no receive) cannot be fed through this path.",
 evidence=["celo-org/op-geth @ c69d62ac387bd3f90e76ce13702cf3f781ec0faa core/state_transition.go L207, L248, L554-559 (raw/source_excerpts/celo_op-geth_c69d62ac_deposit_mint.txt); op-geth is the common ancestor of the nine OP-derived chains (their client source was not separately fetched)."],
 levers=["V"], ordinary_account_attempt="A deposit with to=PoolManager and calldata executes a PoolManager call with msg.sender = the L1 EOA (or the aliased L1 contract); no new capability beyond a normal L2 call.")

add(id="M2-CELO-FEE", mech=2, status="confirmed", networks=[42220],
 title="Fee-currency debit/credit run as EVM calls on registered fee-currency adapters before and after the transaction",
 mechanism=("For a CIP-64 transaction (type 0x7b) the state transition calls debitGasFees(from,value) and creditGasFees(...) on the adapter chosen by the sender; the adapter must be registered in FeeCurrencyDirectory 0x15F344b9E6c3Cb6F0376A36A64928b13F62C6276 (2594 bytes). "
            "Only the tx sender, tip recipient, base-fee recipient and L1-fee recipient balances change, so the PoolManager is not touched (it cannot be a sender)."),
 evidence=["celo-org/op-geth @ c69d62ac contracts/fee_currencies.go L72-112 (raw/source_excerpts/celo_op-geth_c69d62ac_fee_currency.txt); core/types/celo_dynamic_fee_tx_v2.go L27 (type 0x7b); RPC eth_getCode(FeeCurrencyDirectory) 2594 bytes (raw/celo_polygon_probe.json)."],
 levers=[], ordinary_account_attempt="None toward the PoolManager.")

add(id="M2-POLYGON-BRIDGE", mech=2, status="confirmed", networks=[137],
 title="Bridge deposits of POL arrive through MRC20.deposit -> recipient.transfer(amount) (2300 gas stipend)",
 mechanism="deposit(user,amount) is onlyOwner (child chain) and credits the user with Solidity .transfer from the MRC20's own balance, so the recipient's code runs with 2300 gas; the PoolManager has no payable receive and cannot be a recipient.",
 evidence=["maticnetwork/contracts @ 26597015dfd67d1d1ded3dacebce35de99b6f983 contracts/child/MRC20.sol L32-50; PoolManager has no receive() or fallback() (grep of src/PoolManager.sol)."],
 levers=[], ordinary_account_attempt="None.")

add(id="M2-ARC-USDC-ISSUER", mech=2, status="confirmed", networks=[5042],
 title="Native balance changes by issuer mint/burn through the Native Coin Authority precompile, plus base fee paid to the block beneficiary",
 mechanism="mint(to,v), burn(from,v) and transfer are executable only by the NativeFiatToken face (caller gate), i.e. by the USDC issuer's minter roles; every mint/burn emits an EIP-7708 Transfer from the system emitter 0xffff..fffe. This is operator-level and not reachable by an ordinary account.",
 evidence=["arc-node @ 6e764023 crates/precompiles/src/native_coin_authority.rs L120, L212, L300; docs https://docs.arc.io/arc/references/usdc-system-events.md (raw/source_excerpts/arc_docs_*)."],
 levers=["V"], ordinary_account_attempt="None (issuer only).")

add(id="M2-TEMPO-ISSUER", mech=2, status="confirmed", networks=[4217],
 title="TIP-20 balances can change without a transfer call by issuer actions (burnAt, T12) and by virtual-address forwarding",
 mechanism="TIP-1006 'Burn At' (T12, active on mainnet) lets the token issuer burn from any address; TIP-1022 virtual addresses forward deposits to a master account inside transfer. Both are issuer- or recipient-configured and reach the PoolManager only for tokens whose issuer is the attacker.",
 evidence=["https://tempo.com/developers/docs/protocol.md (upgrade index text: 'T12 ... Active on mainnet and testnet: TIP-1006: Burn At for TIP-20 Tokens'; 'T3 ... TIP-1022: Virtual Addresses for TIP-20 Deposit Forwarding'). Only the index was read, not the TIP texts."],
 levers=["P1","P2"], ordinary_account_attempt="Out of the victim threat model (issuer).")

add(id="M2-BASELINE-FORCEFEED", mech=2, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="Baseline on every EVM here: native balance can be raised with no call by SELFDESTRUCT of a contract created in the same transaction (EIP-6780) and by fee-recipient/coinbase credits",
 mechanism="Not a network difference (all 21 run Cancun or later semantics per raw/opcode_probe_all), but it is the generic way to move the PoolManager's native balance without msg.value; Arc restricts it (self-beneficiary, zero address, blocklisted or already-destroyed beneficiary revert) and MegaETH enables 6780 only since Rex2.",
 evidence=["https://docs.arc.io/arc/references/evm-differences.md (SELFDESTRUCT table); https://docs.megaeth.com/spec/megaevm/selfdestruct.md and overview ('SELFDESTRUCT follows EIP-6780 ... Rex2'); no live SELFDESTRUCT test was run (no transactions allowed)."],
 levers=["V","P2"], ordinary_account_attempt="Force-feed inside sync->settle for any currency whose balanceOf follows the native balance (M1-CELO, M1-POLYGON, M1-ARC, M1-OP-LEGACY-ETH).")

add(id="M2-NO-REBASE", mech=2, status="unconfirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="Rebasing or yield-bearing native balances: none found",
 mechanism="No source or spec read in this run describes a native balance that changes without a transaction or system action for any of the 21 chains. This is an absence of evidence, not a proof; HyperEVM and BNB system-contract flows (TokenHub, StakeHub) were not read to source.",
 evidence=["negative search across the sources listed in raw/source_excerpts and the client clones read in this run."],
 levers=[], ordinary_account_attempt="n/a")

# ---------------------------------------------------------------- MECHANISM 3
add(id="M3-TSTORE", mech=3, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="TSTORE/TLOAD, PUSH0 and MCOPY execute on all 21 chains",
 mechanism="An eth_call with code injected by state override (TSTORE 0x2a to key 1 then TLOAD, MCOPY, PUSH0) returned 0x2a / 0x2a / 0 on every chain; BLOBBASEFEE is unsupported on Arbitrum, Robinhood, Elysium and Polygon (error) and PREVRANDAO is 1 (Arbitrum family, Polygon, Avalanche), 2 (BNB) or 0 (Tempo, Arc, HyperEVM). Clearing at transaction end cannot be tested over RPC and is taken from the clients' standard behaviour.",
 evidence=["raw/opcode_probe_1_10_8453_130_7777777_480_57073_1868_422.json (and raw/opcode_probe_1_10_42220.json), harness/p_opcodes.py; blocks recorded per chain inside the file."],
 levers=["T"], ordinary_account_attempt="None by itself.")

add(id="M3-7702", mech=3, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,143,4326,4217,5042,999],
 title="EIP-7702 delegation designators are resolved by CALL on 20 of 21 chains; not on Avalanche C-Chain",
 mechanism=("A state-override probe (account T with code 0xef0100||D, D returning 0x2a, a caller contract CALLing T) returned 0x2a on every chain except Avalanche (43114), which returned 0 (control: the same probe distinguishes a chain without 7702 resolution). "
            "So on the 20 chains an EOA can carry code, be msg.sender of unlock and receive unlockCallback. On Monad a delegated EOA cannot dip below 10 MON and its code cannot CREATE (docs + reserve_balance.cpp L75-140)."),
 evidence=["raw/eip7702_designator_probe.json (harness/p_7702.py); category-labs/monad @ 3f09c610effc6d64502f62f41a95ee2d305d828f category/execution/monad/reserve_balance.cpp L75-140 (reserve check skips non-delegated contracts); https://docs.monad.xyz/developer-essentials/differences.md; https://docs.arc.io/arc/references/evm-differences.md ('EIP-7702 ... behave as on Ethereum')."],
 levers=["P4","T"], ordinary_account_attempt="Use a delegated EOA as the unlock caller so msg.sender == tx.origin while running contract code (defeats tx.origin==msg.sender 'is EOA' assumptions in integrations; not a PoolManager condition).")

add(id="M3-4337", mech=3, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="ERC-4337 EntryPoint v0.7 (identical 16035-byte code) is deployed on all 21 chains (Ethereum included), so one transaction can carry userOps of unrelated users",
 mechanism="handleOps executes all userOps in one transaction, so any PoolManager transient state left by one op (synced currency and reserves set by sync without settle, lock, nonzero-delta count) is visible to the next op in the bundle. This is the same on Ethereum (baseline), not a network difference, but it is the main real multi-user-per-transaction path.",
 evidence=["raw/erc4337_entrypoints.json (eth_getCode of 0x0000000071727De22E5E9d8BAf0edAc6f37da032 = 16035 bytes on every chain; v0.6 23689 bytes everywhere; v0.8 21738 bytes on the 20 non-Ethereum chains; the Ethereum query for v0.8 returned an RPC error, so it is unknown there)."],
 levers=["T","P4","V"], ordinary_account_attempt="As bundler, order an attacker op that calls sync(token) (lock-free) before a victim op that relies on a fresh sync/settle pair, and check whether a stale synced currency/reserve can mis-credit the victim's settle.")

add(id="M3-TEMPO-0x76", mech=3, status="confirmed", networks=[4217],
 title="Tempo transaction (0x76): atomic batch of calls from ONE signer with optional separate fee payer; zones deliver composable withdrawals; ConfigurableAccount at T14 (mainnet 2026-12-08)",
 mechanism=("Calls inside one 0x76 transaction share one transaction (so one transient-storage map) but have a single authorising account (value=0 per call). Zone withdrawals call IWithdrawalReceiver.onWithdrawalReceived (selector 0x0a137ff5) on a chosen target inside the portal's transaction, so a PoolManager-integrated receiver would run in the portal's tx. "
            "T14 (testnet since 2026-11-24, mainnet scheduled 2026-12-08 15:00 UTC) adds an account type whose code is the single byte 0xef executed by the evm2 opcode override `configurable_account` only for registered accounts; an EOA can be upgraded in place. On mainnet eth_getCode(0xAACC000..0) is empty at block 0x3150d11, consistent with T14 not yet active."),
 evidence=["https://tempo.com/developers/docs/protocol/transactions/spec-tempo-transaction.md (batch, value=0); https://tempo.com/developers/docs/protocol/zones/bridging.md ('Composable Withdrawals'); https://tempo.com/developers/docs/protocol.md ('Mainnet is on T13; T14 scheduled for mainnet on December 8 at 15:00 UTC').",
           "tempoxyz/tempo @ f34489d0 crates/evm/src/instructions.rs L131-... (configurable_account opcode: spec>=T14, code == CONFIGURABLE_ACCOUNT_CODE, registered commitment); crates/contracts/src/precompiles/mod.rs (CONFIGURABLE_ACCOUNT_ADDRESS 0xAACC..00); raw/system_contract_probe.json (0xAACC.. has no code on mainnet)."],
 levers=["P4","T"], ordinary_account_attempt="Upgraded accounts would have msg.sender with code that does not run arbitrary logic (shim::call dispatch); what it returns to unlockCallback was not tested (unconfirmed). Single-signer batches add no cross-user sharing.")

add(id="M3-ARC-CALLFROM", mech=3, status="confirmed", networks=[5042],
 title="CallFrom precompile (0x1800..0003) lets Multicall3From/Memo call targets with msg.sender = tx.origin",
 mechanism=("Only the allowlisted contracts Memo (0x5294E9927c3306DcBaDb03fe70b92e01cCede505, 1228 bytes) and Multicall3From (0x522fAf9A91c41c443c66765030741e4AaCe147D0, 3180 bytes) may call it; the evm refuses a changed caller unless it equals the signing EOA ('sender spoofing requires tx.origin as sender'), value is always 0. "
            "A PoolManager call routed this way sees the EOA as msg.sender while the immediate caller is Multicall3From; one signer, one transaction."),
 evidence=["arc-node @ 6e764023 crates/evm/src/evm.rs L944-955, crates/execution-config/src/call_from.rs L15-30, crates/precompiles/src/call_from.rs (allowlist); docs https://docs.arc.io/arc/concepts/batched-transactions.md; RPC code sizes in raw/arc_face.json."],
 levers=["P4","T"], ordinary_account_attempt="Chain several PoolManager calls with the same EOA identity (including an EIP-7702-delegated EOA as unlock caller) in one transaction; no unrelated user is involved.")

add(id="M3-ARB-RETRY", mech=3, status="confirmed", networks=[42161,4663,99901],
 title="Retryable redeems run as separate scheduled transactions after the redeeming transaction",
 mechanism="TxProcessor.ScheduledTxes collects retry transactions and block_processor appends them to buildState.redeems, executing each as its own transaction after the user transaction; so transient storage is not shared between the redeemer and the retry. Retry messages carry msg.sender = the L1 sender's alias (address + 0x1111000000000000000000000000000000001111) which has no code.",
 evidence=["nitro @ ccc5c828 arbos/block_processor.go L680-720 and arbos/tx_processor.go L538, L924 (scheduled txs). The reset of the transient map per transaction in the geth core was not read (assumed)."],
 levers=["P4","T"], ordinary_account_attempt="A retryable whose target is the PoolManager reaches unlock with an aliased no-code sender, so unlockCallback fails.")

add(id="M3-HYPEREVM-SYSTEM", mech=3, status="unconfirmed", networks=[999],
 title="HyperCore->EVM credits run as system transactions with msg.sender = the 0x20.. system address",
 mechanism="Per the official docs a system transaction calls transfer(recipient, amount) on the linked ERC-20 as the system address (200k gas). Each is its own transaction (not shared with users' transactions) but the node is closed source, so isolation of transient storage cannot be confirmed from client code.",
 evidence=["raw/source_excerpts/hyperliquid_docs_core_evm_transfers.txt (doc text only)."],
 levers=["T"], ordinary_account_attempt="Link an attacker ERC-20 (needs a Core spot deployment) whose transfer() calls the PoolManager as a system-initiated transaction; no victim state is shared.")

add(id="M3-BNB-SYSTEM", mech=3, status="confirmed", networks=[56],
 title="BNB: gas fees accrue to 0xffff..fffe and validators run system transactions from the system address",
 mechanism="Fees are credited with AddBalance(SystemAddress) and distributed by system transactions (caller 0xff..fe is skipped by value checks in geth-derived code); a user cannot make a call whose msg.sender is that address.",
 evidence=["bnb-chain/bsc @ 4bd1c73016e31038a0ce9fdadce24d19d7128e25 core/state_transition.go L698-710, core/vm/evm.go L291-292 (isSystemCall), params/protocol_params.go L238."],
 levers=[], ordinary_account_attempt="None.")

# ---------------------------------------------------------------- MECHANISM 4
add(id="M4-HOOK-FLAGS", mech=4, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="Which system addresses are valid hook addresses (low 14 bits, Hooks.isValidHookAddress) and what answers there",
 mechanism=("Computed from Hooks.sol flags: valid non-dynamic-fee hook addresses among the system addresses probed are Polygon 0x1010 (AFTER_INITIALIZE|AFTER_DONATE), 0x1000 (AFTER_INITIALIZE; this is Monad's staking precompile, BNB's 0x1000 ValidatorSet and Polygon's ValidatorSet), Monad P256 0x0100 (AFTER_REMOVE_LIQUIDITY; Monad probe returns empty data), HyperEVM 0x800 (BEFORE_ADD_LIQUIDITY), OP L2StandardBridge 0x4200..0010 (AFTER_DONATE), Arbitrum ArbSys 0x64, Arc Multicall3From (0x07d0) and WHYPE 0x5555 (0x1555). "
            "Each answers a hook call with a revert (unknown selector) or empty data, never with the hook selector, so a pool naming it as hook reverts on the first hooked action. Tempo's code-0xef system addresses have low bits 0 (valid only with a dynamic fee and then never called); TIP-20 token addresses (0x20c0...) can have any low bits because the id sits in the low bytes."),
 evidence=["raw/hook_flags.json (harness/hook_flags.py, flags from src/libraries/Hooks.sol L29-47, L100-127); raw/system_contract_probe.json, raw/bsc_probe.json, raw/arbitrum_probe.json, raw/hyperevm_probe.json for the answers."],
 levers=["P3"], ordinary_account_attempt="A pool creator can brick only its own pool (the first hooked action reverts); no other pool uses that hook address.")

add(id="M4-FIXED-ADDRESS-CALLEES", mech=4, status="confirmed", networks=[42220,5042,4217,999,143,4326,43114,137,56,42161,4663,99901],
 title="Fixed-address callees that anyone can call, and what they do for balanceOf(address)/transfer(address,uint256) called by the PoolManager",
 mechanism=("Celo 0xfd: caller-gated, reverts for non-token callers (balanceOf: PrecompileError). Arc 0x1800..0000-0004: revert 'Invalid selector' / 'unauthorized caller' (CallFrom). Tempo precompiles 0xfeec/0x403C/0x20FC/0xdec0/0x4E4F/0xCCCC/0xAAAA/0xFDC0/0x5165/0xB10C/0xC077: revert with custom error 0xaa4bc69a..; 0x1060 StorageCredits answers balanceOf(PoolManager)=0x17 (per-account storage credit balance, non-transferable, transfer reverts) and its value changes when the PoolManager's own SSTOREs clear slots (TIP-1060). "
            "HyperEVM 0x800-0x810 read precompiles: PrecompileError on bad input and consume all gas passed (2000+65*(in+out) gas on valid input); 0x3333 CoreWriter reverts; 0x2222 reverts for selectors. Monad 0x1000/0x1001: revert; 0x0100 returns empty. MegaETH 0x6342..0001-06: revert. Avalanche 0x0200..05 (Warp) reverts 'invalid function selector'. Arbitrum 0x64-0x74: revert (0x6a has no code and succeeds with empty data; 0x70 ArbOwner: unauthorized). BNB 0x1000-0x2006: revert except 0x2003/0x2005 which answer balanceOf. None accepts arbitrary calldata and returns it."),
 evidence=["raw/system_contract_probe.json, raw/bsc_probe.json, raw/arbitrum_probe.json, raw/hyperevm_probe.json, raw/celo_polygon_probe.json, raw/arc_face.json; tempoxyz/tempo @ f34489d0 tips/tip-1060.md (credits are minted to the account whose slot is cleared; non-transferable) and crates/evm/src/instructions.rs L100-130."],
 levers=["P1","P2","P3"], ordinary_account_attempt=("Name 0x1060 (Tempo) as a currency: sync/settle would read PoolManager's storage-credit balance, which rises when PoolManager's own storage slots are cleared in the same transaction (e.g. burning a position fully), producing a positive settle delta in a currency nobody else holds; transfer() reverts so it can only be turned into ERC-6909 claims of that attacker-named currency."))

add(id="M4-OP-PREDEPLOYS", mech=4, status="confirmed", networks=[10,8453,130,7777777,480,57073,1868,42220,196],
 title="OP predeploy namespace 0x4200..00xx: every address has proxy code; unassigned ones revert even for value calls",
 mechanism="eth_getCode returns the 2055- or 2059-byte proxy at every 0x4200..0000-006f probed; for an unassigned entry (impl slot 0) balanceOf, transfer and a value call all revert 'Proxy: implementation not initialized'. Assigned ones: 0x06 WETH, 0x07 L2CrossDomainMessenger, 0x10 L2StandardBridge, 0x15 L1Block, 0x16 L2ToL1MessagePasser, 0x42 GovernanceToken (10, 7777777, 480, 57073, 1868). 0x24/0x25 (SuperchainETHBridge/ETHLiquidity) and 0x22/0x23/0x26 are unassigned on all nine chains; 0x29/0x2a assigned on X Layer only.",
 evidence=["raw/op_predeploy_code.json, raw/op_predeploy_impl.json, raw/op_unset_proxy_calls.json (blocks inside files); Predeploys.sol at ethereum-optimism/optimism @ 6f1ba795 L91, L100-109."],
 levers=["P1","P2","P3","P5"], ordinary_account_attempt="Use an unassigned predeploy as a recipient/currency: every call reverts, so it can only make the caller's own action fail.")

# ---------------------------------------------------------------- MECHANISM 5
add(id="M5-GAS-CAPS", mech=5, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="Block and transaction gas limits seen in this run",
 mechanism=("GASLIMIT per eth_call probe: Ethereum 60M, Optimism 40M, Base 40M, Unichain 60M, Zora 30M, World Chain 0x10b07600 (280M), Ink 30M, Soneium 40M, Celo 30M, X Layer 0xc845880 (210M), Arbitrum family 0x4000000000000 (opcode value, not a limit; max tx gas 32,000,000 and speed limit 7,000,000 gas/s from ArbGasInfo.getGasAccountingParams), Polygon 0x9896800 (160M), BNB 80M, Avalanche 80M, Monad 150M (docs: tx cap 30M), MegaETH 0x2540be400 (10B; per-tx compute gas limit 200M, KV updates 500,000, data 13,107,200 B, state growth 1,000), Tempo 0x1dcd6500 (500M; general lane 30M, so a non-payment tx effectively <= 30M), Arc 30M, HyperEVM 30M on a big block (docs: small blocks 1 s with 3M, big blocks 1 min with 30M, selected per Core account)."),
 evidence=["raw/opcode_probe_*.json GASLIMIT field; raw/arb_gas_accounting.txt; https://docs.monad.xyz/developer-essentials/gas-pricing.md (30M tx, 150M block); https://docs.megaeth.com/spec/megaevm/resource-limits.md; tempoxyz/tempo tips/tip-1010.md L61-70; HyperEVM dual-block page (raw/source_excerpts/hyperliquid_docs_dual_block.txt)."],
 levers=["V"], ordinary_account_attempt="Choose pool parameters (tick spacing, many initialised ticks) so that a swap or an honest withdrawal needs more gas than the target chain admits; smallest bound: HyperEVM small blocks (3M) unless the account opts into big blocks, Tempo/Monad ~30M.")

add(id="M5-TEMPO-STORAGE", mech=5, status="confirmed", networks=[4217],
 title="Tempo prices new storage at 250,000 gas per zero->nonzero SSTORE (credits for same-account deletions), contract creation 500,000 gas, new-account nonce 250,000",
 mechanism="TIP-1000 (active) sets SSTORE_CREATE_COST=250,000; TIP-1060 (active since T7) turns clearing refunds into non-transferable per-account credits (245,000 gas each) and removes the one-fifth refund cap. With a ~30M general-lane cap an operation creating ~120 new slots (first-time tick or position initialisation, first crossing of ticks with zero feeGrowthOutside) cannot fit in one transaction.",
 evidence=["tempoxyz/tempo @ f34489d0 tips/tip-1000.md L55-58, L77-108, tips/tip-1060.md (raw/source_excerpts/tempo_f34489d0_tip-*.md); crates/evm/src/instructions.rs L100-150 (sstore override)."],
 levers=["V","T"], ordinary_account_attempt="Spread liquidity over many ticks so a swap must initialise/cross more new slots than one transaction can pay for (liveness of swaps; withdrawals do not cross ticks).")

add(id="M5-MEGAETH", mech=5, status="confirmed", networks=[4326],
 title="MegaEVM: 98/100 gas forwarding, dual (compute+storage) gas, volatile-data detention, per-transaction resource ceilings, SELFDESTRUCT per EIP-6780 since Rex2",
 mechanism="CALL-like opcodes and CREATE forward 98/100 of remaining gas; reading block-environment data or the beneficiary account or oracle storage caps further compute gas at +20,000,000 relative to the use at that point; resource limits (compute 200M, data 13.1 MB, KV updates 500k, state growth 1,000) fail the transaction (status 0) when exceeded; storage gas has a SALT bucket multiplier.",
 evidence=["https://docs.megaeth.com/spec/megaevm/overview.md, gas-forwarding.md, gas-detention.md, resource-limits.md, selfdestruct.md (raw/source_excerpts/megaeth_docs_*); system contract addresses live: raw/system_contract_probe.json (code sizes 2664/1106/515/397/362/5365 bytes at 0x6342..0001-06)."],
 levers=["V","P1","P5"], ordinary_account_attempt="Make a hook or recipient burn compute gas after a block-env read to push a withdrawal past the detention cap, or grow state in a pool so a swap exceeds the KV-update or state-growth ceiling.")

add(id="M5-MONAD", mech=5, status="confirmed", networks=[143],
 title="Monad: cold access repriced (8100 gas cold SLOAD; storage warmed per 128-slot page), tx gas limit 30M charged by limit, 8 MB memory cap, reserve balance 10 MON for EOAs",
 mechanism=("Cold SLOAD 8100 so the 2300 stipend of .transfer/.send cannot read storage (PoolManager uses call(gas()), unaffected). Reserve balance: a transaction reverts when an undelegated EOA or a delegated EOA other than the sender ends below min(balance_at_start, 10 MON) after a debit (sender may dip once per k=3 blocks if undelegated); smart-contract accounts (non-delegated code) are skipped by reserve_balance.cpp, so PoolManager balance withdrawals are not reserve-limited."),
 evidence=["https://docs.monad.xyz/developer-essentials/differences.md, reserve-balance.md, gas-pricing.md, opcode-pricing.md; category-labs/monad @ 3f09c610effc6d64502f62f41a95ee2d305d828f category/execution/monad/reserve_balance.cpp L75-140 (raw/source_excerpts/monad_3f09c610_reserve_balance.txt)."],
 levers=["P5","V"], ordinary_account_attempt="Use a delegated EOA as unlock caller/payer: its own native debits (settle{value}, gas) revert when its balance would end below min(start balance, 10 MON); this limits only that attacker account, not the PoolManager (contract, exempt)."),

add(id="M5-OPCODES", mech=5, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,43114,143,4326,4217,5042,999],
 title="Opcode values that differ by chain (observed through eth_call)",
 mechanism="PREVRANDAO: 1 on Arbitrum family, Polygon, Avalanche; 2 on BNB; 0 on Tempo, Arc, HyperEVM; random on Ethereum, OP-stack, Monad, MegaETH, Celo. COINBASE: 0x4200..0011 (OP/Celo/X Layer/MegaETH vault), 0xa4b0.. (Arbitrum), 0 (HyperEVM). BLOBBASEFEE unsupported on Arbitrum family and Polygon, 1 on the others except Ethereum. GASLIMIT is 2^50 on Arbitrum. Arc: BLOBHASH 0/BLOBBASEFEE 1 and EIP-4788 root not available (docs). TSTORE/MCOPY/PUSH0 work everywhere. The PoolManager reads none of these.",
 evidence=["raw/opcode_probe_1_10_8453_130_7777777_480_57073_1868_422.json; https://docs.arc.io/arc/references/evm-differences.md."],
 levers=[], ordinary_account_attempt="None (PoolManager does not use them).")

# ---------------------------------------------------------------- MECHANISM 6
add(id="M6-BLOCKLISTS", mech=6, status="confirmed", networks=[5042,56,4217,42161,4663],
 title="Protocol-level rejection of value or token movement",
 mechanism=("Arc: a native value transfer to or from a blocklisted address (or to the zero address, or to the USDC face address) reverts at runtime and an included reverting transaction still pays gas; the face address itself is rejected as a CALL value recipient (live). "
            "BNB: NanoBlackList (3 fixed addresses) is checked only on the transaction's from/to, not on inner calls. Tempo: TIP-403 policies and receive policies (blocked payments are held, not failed) apply inside TIP-20 transfers. "
            "Arbitrum family: on-chain filter of delayed messages by tx hash (see M2-ARB-DEPOSIT)."),
 evidence=["RPC raw/arc_blocked.json ('Blocked address' for value to the face); arc docs evm-differences.md 'Value transfer rules'; bnb-chain/bsc @ 4bd1c730 core/types/blacklist.go L6-11 and core/state_transition.go L560-572 (raw/source_excerpts/bsc_4bd1c730_nano_blacklist.txt); https://tempo.com/developers/docs/protocol/tip403/receive-policies.md (not fetched in full)."],
 levers=["P1","P5"], ordinary_account_attempt="A take(address(0), recipient, x) with recipient chosen by the caller can be made to revert on Arc (blocklisted, zero or the face address): self-inflicted unless the recipient is a contract whose address an honest user cannot avoid; no path found to make the PoolManager itself blocklisted.")

add(id="M6-ALIAS", mech=6, status="confirmed", networks=[10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901],
 title="L1->L2 aliasing: a contract's L1 address + 0x1111000000000000000000000000000000001111 is msg.sender of its deposits and retryables",
 mechanism="Deposit and retry transactions from L1 contracts execute on L2 with the aliased address (has no code, no key). An L1 contract cannot reach unlockCallback because the alias has no code; EOAs are not aliased. The alias of a given L1 contract equals the PoolManager address only if an L1 contract could be deployed at PoolManager-0x1111..1111 (160-bit target, infeasible).",
 evidence=["nitro @ ccc5c828 arbos/tx_processor.go (retry/deposit handling), op-geth state_transition L554-559 (deposit from); the alias constant itself is stated in the Arbitrum and OP docs and was not re-fetched here."],
 levers=["P4"], ordinary_account_attempt="None.")

add(id="M6-CODE-CHANGE", mech=6, status="confirmed", networks=[1,10,8453,130,7777777,480,57073,1868,42220,196,42161,4663,99901,137,56,143,4326,4217,5042,999],
 title="Accounts whose code can change after deployment by specification",
 mechanism="EIP-7702 delegation (20 chains, see M3-7702) and Tempo T14 ConfigurableAccount (in-place upgrade of an EOA to a 0xef-code account, mainnet 2026-12-08). Proxies/upgradeable system contracts exist on OP predeploys (impl slot), Arbitrum ArbOS precompiles (code 0xfe, native) and BNB system contracts (hard-fork rewrites). A currency or hook can therefore change behaviour after a pool exists.",
 evidence=["raw/eip7702_designator_probe.json; raw/op_predeploy_impl.json; raw/arbitrum_probe.json (code 0xfe len 1); instructions.rs L131."],
 levers=["P1","P2","P3","P4"], ordinary_account_attempt="Create a pool whose hook/currency is a 7702-delegated EOA or an upgradeable proxy of the attacker, then change its behaviour after liquidity arrives (affects only that pool).")

# ---------------------------------------------------------------- unconfirmed list
add(id="U-ELYSIUM-NATIVE", mech=1, status="unconfirmed", networks=[99901],
 title="Native asset of Elysium (99901)",
 mechanism="Confirmed only: Arbitrum-family (ArbSys.arbChainID=0x1863d, arbOSVersion=0x74), 18-decimal native, ArbNativeTokenManager disabled (management-from 0, no owners). Which parent-chain token backs the native balance (earlier cycle notes say HYPE) was not confirmed from primary material.",
 evidence=["raw/arbitrum_probe.json, raw/arb_native_token_mgmt.txt"], levers=[], ordinary_account_attempt="n/a")
add(id="U-TEMPO-INTERNAL-VALUE", mech=1, status="unconfirmed", networks=[4217],
 title="Whether an internal CALL with value>0 is rejected on Tempo", mechanism="Spec forbids value in transaction calls; internal value CALLs from a contract with zero balance cannot succeed anyway; not separately tested.", evidence=["spec-tempo-transaction.md"], levers=["P5"], ordinary_account_attempt="n/a")
add(id="U-T14-SHIM", mech=3, status="unconfirmed", networks=[4217],
 title="Behaviour of a ConfigurableAccount as msg.sender of unlock (unlockCallback) after T14", mechanism="shim::call(account,input) dispatch for unknown selectors was not read.", evidence=["instructions.rs L131-170"], levers=["P4"], ordinary_account_attempt="n/a")
add(id="U-BNB-BRIDGE", mech=2, status="unconfirmed", networks=[56],
 title="BNB TokenHub/StakeHub native credits to arbitrary receivers", mechanism="Contracts exist (0x1004 8309 bytes, 0x2002 47087 bytes, raw/bsc_probe.json) but their cross-chain credit paths were not read.", evidence=["raw/bsc_probe.json"], levers=["V"], ordinary_account_attempt="n/a")
add(id="U-OP-SOURCE", mech=1, status="unconfirmed", networks=[10,7777777],
 title="Source of LegacyERC20ETH at 0xDead..0000", mechanism="Behaviour confirmed by eth_call; Solidity source not fetched (path missing at tag op-contracts/v1.4.0).", evidence=["raw/legacy_eth_dead0000.json"], levers=["P1","P2"], ordinary_account_attempt="n/a")
add(id="U-MONAD-STAKING-PAYOUTS", mech=2, status="unconfirmed", networks=[143],
 title="Monad staking precompile payouts (withdraw/claimRewards) as native credits", mechanism="Docs mention the precompile 0x1000; the payout mechanics were not read.", evidence=["https://docs.monad.xyz/developer-essentials/precompiles.md"], levers=["V"], ordinary_account_attempt="n/a")

def main():
    cat = {"id": "chain-catalog", "cycle": 45, "levers": PM, "entries": E,
           "environment": {"date_utc": "2026-12-01", "note": "All RPC reads are read-only (eth_getCode, eth_call incl. state-override probes, eth_getBalance, eth_getStorageAt, headers). No transaction was sent."}}
    json.dump(cat, open(os.path.join(W, "catalog.json"), "w"), indent=1)
    conf = [e for e in E if e["status"] == "confirmed"]
    unc = [e for e in E if e["status"] != "confirmed"]
    return cat, conf, unc

if __name__ == "__main__":
    cat, conf, unc = main()
    print(len(conf), "confirmed", len(unc), "unconfirmed")
