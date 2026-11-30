"""R3 supplement for Robinhood Chain: the public endpoint keeps state for about the newest 100
blocks only, so a storage proof at the confirmed block cannot be had from it. This proves the pool
words at a recent block whose header hash is recomputed here, and compares them with the newest Swap
event of that pool. The recent block is not yet covered by a confirmed assertion."""
import json, time
from vk import keccak, rpc, h2b, header_rlp, prove_storage
U = "https://rpc.mainnet.chain.robinhood.com"; pm = "0x8366a39cc670b4001a1121b8f6a443a643e40951"
SWAP = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()
out = []
for attempt in range(6):
    head = int(rpc(U, "eth_blockNumber", []), 16); N = head - 3
    h = rpc(U, "eth_getBlockByNumber", [hex(N), False])
    assert "0x" + keccak(header_rlp(h)).hex() == h["hash"]
    logs = rpc(U, "eth_getLogs", [{"address": pm, "fromBlock": hex(N - 3000), "toBlock": hex(N), "topics": [SWAP]}])
    if not logs: continue
    seen = {}
    for l in logs: seen[l["topics"][1]] = l
    pools = list(seen.items())[-6:]
    for pool, l in pools:
        allp = rpc(U, "eth_getLogs", [{"address": pm, "fromBlock": l["blockNumber"], "toBlock": hex(N), "topics": [None, pool]}])
        later = [x for x in allp if (int(x["blockNumber"], 16), int(x["logIndex"], 16)) > (int(l["blockNumber"], 16), int(l["logIndex"], 16))]
        d = h2b(l["data"]); w = [int.from_bytes(d[i:i + 32], "big") for i in range(0, len(d), 32)]
        slot = int.from_bytes(keccak(h2b(pool) + (6).to_bytes(32, "big")), "big")
        try:
            vals, acct = prove_storage(U, pm, [slot, slot + 3], hex(N), h2b(h["stateRoot"]))
        except Exception as e:
            out.append({"block": N, "pool": pool, "error": str(e)[-100:]}); continue
        s0 = vals[slot]
        out.append({"block": N, "blockHash": h["hash"], "pool": pool, "swapBlock": int(l["blockNumber"], 16), "swapTx": l["transactionHash"], "laterPoolEvents": len(later),
                    "sqrtPriceEqualsEvent": s0 & ((1 << 160) - 1) == w[2], "tickEqualsEvent": (s0 >> 160) & 0xffffff == w[4] & 0xffffff,
                    "liquidityEqualsEvent": vals[slot + 3] & ((1 << 128) - 1) == w[3], "codeHash": acct["codeHash"]})
    if any("error" not in o for o in out): break
    time.sleep(2)
json.dump(out, open("out/r3b_4663_recent.json", "w"), indent=1)
for o in out: print(o)
