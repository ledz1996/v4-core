"""Read each rollup contract on its parent chain at one pinned block. Raw answers go to raw/rollup-<chain>.json."""
import sys; from lib import *
R = {
 "42161": {"parent": "https://ethereum-rpc.publicnode.com", "second": "https://eth.drpc.org", "more": ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io"], "rollup": "0x4DCeB440657f21083db8aDd07665f8ddBe1DCfc0", "tag": "finalized"},
 "4663":  {"parent": "https://ethereum-rpc.publicnode.com", "second": "https://eth.drpc.org", "more": ["https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io"], "rollup": "0x23a19d23e89166adedbdcb432518ab01e4272d94", "tag": "finalized"},
 "99901": {"parent": "https://rpc.hyperliquid.xyz/evm", "second": "https://hyperliquid.drpc.org", "more": ["https://rpc.hyperlend.finance", "https://rpc.hypurrscan.io"], "rollup": "0x508C173dFe5F737B3493195Bf785d71fA76fD217", "tag": "latest"},
}
VIEWS = ["latestConfirmed()", "wasmModuleRoot()", "chainId()", "confirmPeriodBlocks()", "baseStake()", "stakeToken()", "stakerCount()",
         "validatorWhitelistDisabled()", "getValidators()", "anyTrustFastConfirmer()", "challengeManager()", "owner()", "bridge()",
         "sequencerInbox()", "outbox()", "validatorAfkBlocks()", "minimumAssertionPeriod()", "genesisAssertionHash()", "paused()",
         "rollupDeploymentBlock()", "loserStakeEscrow()", "challengeGracePeriodBlocks()", "latestNodeCreated()", "inbox()", "rollupEventInbox()"]
if __name__ == "__main__":
    for cid in sys.argv[1:]:
        c = R[cid]; out = {"chainId": cid, **c}
        head = rpc(c["parent"], "eth_getBlockByNumber", [c["tag"], False])
        num = head["number"]; out["header"] = head; out["headerHashRecomputed"] = header_hash(head)
        out["client"] = rpc(c["parent"], "web3_clientVersion", [])
        out["views"] = {}
        for v in VIEWS:
            try: out["views"][v] = call(c["parent"], c["rollup"], sel(v), num)
            except Exception as e: out["views"][v] = "ERR " + str(e)[:160]
        out["code"] = rpc(c["parent"], "eth_getCode", [c["rollup"], num])
        # EIP-1967 slots: implementation, admin, and the secondary implementation used by the Arbitrum double logic proxy
        for nm, pre in [("impl", "eip1967.proxy.implementation"), ("admin", "eip1967.proxy.admin"), ("impl2", "eip1967.proxy.implementation.secondary")]:
            slot = hex(int.from_bytes(keccak(pre.encode()), "big") - 1)
            out[nm + "Slot"] = slot; out[nm] = rpc(c["parent"], "eth_getStorageAt", [c["rollup"], slot, num])
        save(f"rollup-{cid}.json", out)
        print(cid, int(num, 16), head["hash"], out["headerHashRecomputed"] == head["hash"], out["client"])
        for k, v in out["views"].items(): print("  ", k, v if len(v) < 140 else v[:140] + "...")
        print("   impl", out["impl"], "impl2", out["impl2"], "admin", out["admin"], "codeLen", len(out["code"]) // 2 - 1)
