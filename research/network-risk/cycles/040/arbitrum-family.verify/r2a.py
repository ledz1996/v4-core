"""R2 leg 1: rollup words on the parent chain, by eth_call on several providers."""
import json, sys
from vk import keccak, rpc, h2b
def sel(sig): return "0x" + keccak(sig.encode())[:4].hex()
ROLL = {42161: ("0x4DCeB440657f21083db8aDd07665f8ddBe1DCfc0", ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://public-eth.nownodes.io"]),
        4663: ("0x23A19d23e89166adedbDcB432518AB01e4272D94", ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io", "https://public-eth.nownodes.io"]),
        99901: ("0x508C173dFe5F737B3493195Bf785d71fA76fD217", ["https://rpc.hypurrscan.io", "https://hyperliquid.drpc.org", "https://rpc.hyperliquid.xyz/evm"])}
SIGS = ["chainId()", "wasmModuleRoot()", "latestConfirmed()", "confirmPeriodBlocks()", "validatorWhitelistDisabled()",
        "getValidators()", "validatorCount()", "baseStake()", "stakeToken()", "challengeManager()", "anyTrustFastConfirmer()",
        "owner()", "bridge()", "sequencerInbox()", "outbox()", "validatorAfkBlocks()", "challengeGracePeriodBlocks()",
        "paused()", "latestNodeCreated()", "minimumAssertionPeriod()", "genesisAssertionHash()", "rollupDeploymentBlock()",
        "loserStakeEscrow()", "stakerCount()", "extraChallengeTimeBlocks()", "numValidators()"]
out = {}
for cid, (addr, urls) in ROLL.items():
    out[cid] = {"rollup": addr, "byProvider": {}}
    for u in urls:
        try:
            bn = rpc(u, "eth_getBlockByNumber", ["finalized" if cid != 99901 else "latest", False])
        except Exception as e:
            bn = rpc(u, "eth_getBlockByNumber", ["latest", False])
        tag = bn["number"]
        res = {"block": int(tag, 16), "hash": bn["hash"]}
        for s in SIGS:
            try:
                res[s] = rpc(u, "eth_call", [{"to": addr, "data": sel(s)}, tag], tries=2)
            except Exception as e:
                res[s] = "ERR " + str(e)[-120:]
        out[cid]["byProvider"][u] = res
        print(cid, u, json.dumps(res, indent=1)[:3000])
json.dump(out, open("out/r2a_rollup_calls.json", "w"), indent=1)
