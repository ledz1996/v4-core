import json,os,sys
W=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(W,'harness'))
import build_catalog as B
cat,conf,unc=B.main()
names={1:'Ethereum',10:'Optimism',8453:'Base',130:'Unichain',7777777:'Zora',480:'World Chain',57073:'Ink',1868:'Soneium',42220:'Celo',196:'X Layer',42161:'Arbitrum One',4663:'Robinhood',99901:'Elysium',137:'Polygon',56:'BNB',43114:'Avalanche',143:'Monad',4326:'MegaETH',4217:'Tempo',5042:'Arc',999:'HyperEVM'}
def nets(l):
    return 'all 21' if len(l)>=20 and 1 in l and 999 in l else ', '.join(names.get(x,str(x)) for x in l)
head={1:'1. Native asset with an ERC-20 face',2:'2. Native balance changes with no CALL value',3:'3. Transaction boundaries, transient storage, code on EOAs',4:'4. Precompiles / system contracts at fixed addresses',5:'5. Gas and opcode rules',6:'6. Address rules, blocklists, code changes'}
res={"id":"chain-catalog","summary":{"confirmed":len(conf),"unconfirmed":len(unc)},
 "caller_favouring_discrepancy_in_src":None,
 "headline":"No discrepancy in src/ was examined by this unit; the catalog lists the specification-level chain differences the PoolManager can meet. Native-face mirrors with live balanceOf==native: Celo (full ERC-20 face, transfer works), Polygon 0x1010 (read mirror, transfer fails for amount>0 from the PoolManager), Arc USDC (6-decimal view of the 18-decimal native balance), Optimism and Zora 0xDead..0000 (read mirror, transfer reverts). Tempo has no native balance.",
 "confirmed_ids":[e['id'] for e in conf],"unconfirmed_ids":[e['id'] for e in unc],
 "not_covered":["Transient storage reset at transaction end (not observable over RPC; taken from client behaviour)","No SELFDESTRUCT/TSTORE-persistence behaviour tested by transaction (rules forbid transactions)","Closed clients (HyperEVM, MegaETH, Tempo zones, Base/Unichain/World/Ink/Soneium/X Layer forks) were read only through RPC answers and official docs","BNB TokenHub/StakeHub, Monad staking payouts, Tempo TIP-403/receive-policy internals, Arbitrum retryable submit refunds not read to source","Elysium native-token identity","Fork-activation timing after 2026-12-01 (Tempo T14 mainnet 2026-12-08; Tempo T15 targeted 2027-01-12)"],
 "commands":"python3 -I harness/<script>.py from the work directory; RPC helper harness/rpc.py (urllib via the agent proxy CA bundle). Order: op_predeploys, op_face, legacy_eth, p_celo_poly, p_poly2, p_arc, p_arc2, p_tempo, p_tempo_opcode, p_hyper, p_arb, p_bsc, p_opcodes, p_7702, p_4337, p_xlayer, p_sys, p_op_impl, p_op_unset_proxy, hook_flags, build_catalog, build_result. No seeds (deterministic reads).",
 "negative_controls":["eth_call state-override probe: Avalanche returns 0 for the EIP-7702 designator while 20 chains return 0x2a, so the probe discriminates","BLOBBASEFEE errors on Arbitrum/Polygon while other chains return values, so the opcode probe reports unsupported opcodes","Polygon transfer(.,1) false vs transfer(.,0) true vs with value true: the probe separates the three paths","Arc: a value call to the face fails 'Blocked address' while a value call to 0x11..11 succeeds"],
 "git_note":"Nothing outside the work directory was modified; clones of client repositories were deleted after excerpts were saved under raw/source_excerpts."}
json.dump(res,open(os.path.join(W,'RESULT.json'),'w'),indent=1)
L=["# chain-catalog (cycle 45): specification-level differences the PoolManager can meet","",
"No transaction was sent. Evidence is RPC output saved under `raw/` (scripts in `harness/`), client or system-contract source at the commits named below, and official specification pages. Levers: P1 transfer(), P2 balanceOf(), P3 hooks, P4 unlockCallback, P5 native CALL value, T transient storage, V msg.value/balance/checked arithmetic.","",
"**Headline.** Four chains expose an address whose `balanceOf(x)` equals x's native balance: Celo (full ERC-20 face, transfer moves native balance without running recipient code), Arc (6-decimal view of the 18-decimal native USDC balance, transfer works), Polygon 0x1010 (balanceOf follows native but transfer from the PoolManager always fails for amount>0 because it needs msg.value==amount) and Optimism/Zora 0xDead..0000 (balanceOf follows native, every transfer reverts). Tempo has no native balance at all. Nothing found lets an ordinary account move the PoolManager's balance; the realistic levers are shared backing of two currency ids (Celo, Arc), balanceOf-follows-native with force-fed value, and ERC-4337 bundles sharing transient storage on every chain.","",
"Commits fetched: celo-org/op-geth c69d62ac387bd3f90e76ce13702cf3f781ec0faa; celo-org/celo-monorepo 4c7f82ccca95bb92cb73a1f375db8037245790f7; maticnetwork/contracts 26597015dfd67d1d1ded3dacebce35de99b6f983; circlefin/arc-node 6e764023ee6515fe70573e123ed2db912a7207b4; tempoxyz/tempo f34489d0a8717fb55e4904b31bd90dad98724840; OffchainLabs/nitro ccc5c828d9ea22f161efc784bac4d4a6559b7e59; ava-labs/coreth cde9154e68214f6a0763801436bc5bb76a26a50a; category-labs/monad 3f09c610e (HEAD 3f09c610edd... at fetch, short hash recorded in git ls-remote output 3f09c610e); bnb-chain/bsc 4bd1c73016e31038a0ce9fdadce24d19d7128e25; ethereum-optimism/optimism 6f1ba79592847aaa91451e581377576156c47119.",""]
for m in range(1,7):
    L.append("## "+head[m]); L.append("")
    for e in [x for x in conf if x['mech']==m]:
        L.append(f"### {e['id']}: {e['title']}")
        L.append(f"- Networks: {nets(e['networks'])}")
        L.append(f"- Mechanism: {e['mechanism']}")
        L.append("- Evidence:")
        for ev in e['evidence']: L.append(f"  - {ev}")
        L.append(f"- Levers: {', '.join(e['levers']) or 'none'}")
        L.append(f"- Ordinary account: {e['ordinary_account_attempt']}")
        if e.get('notes'): L.append(f"- Note: {e['notes']}")
        L.append("")
L.append("## Unconfirmed (kept out of the confirmed list)"); L.append("")
for e in unc:
    L.append(f"- **{e['id']}** ({nets(e['networks'])}): {e['title']}. {e['mechanism']}")
L.append("")
L.append("## What this did not cover"); L.append("")
for x in res['not_covered']: L.append("- "+x)
L.append(""); L.append("## Negative controls"); L.append("")
for x in res['negative_controls']: L.append("- "+x)
L.append(""); L.append("## Commands"); L.append(""); L.append(res['commands'])
open(os.path.join(W,'RESULT.md'),'w').write("\n".join(L)+"\n")
print(len(L),'lines')
