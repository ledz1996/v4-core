import sys, json; sys.path.insert(0, "scripts")
from lib import *
EP = {10: ["https://mainnet.optimism.io", "https://optimism.drpc.org", "https://optimism-rpc.publicnode.com", "https://op-pokt.nodies.app", "https://optimism.api.pocket.network"],
      8453: ["https://mainnet.base.org", "https://base.drpc.org", "https://base-rpc.publicnode.com", "https://base.api.pocket.network", "https://base.llamarpc.com", "https://developer-access-mainnet.base.org", "https://base.gateway.tenderly.co", "https://1rpc.io/base"],
      130: ["https://mainnet.unichain.org", "https://unichain-rpc.publicnode.com"],
      7777777: ["https://rpc.zora.energy", "https://zora.drpc.org"],
      480: ["https://worldchain-mainnet.g.alchemy.com/public", "https://480.rpc.thirdweb.com"],
      57073: ["https://rpc-gel.inkonchain.com", "https://rpc-qnd.inkonchain.com", "https://ink.drpc.org"],
      1868: ["https://rpc.soneium.org", "https://soneium.drpc.org", "https://soneium-rpc.publicnode.com"]}
MP = "0x4200000000000000000000000000000000000016"
BACK = {10: 200000, 8453: 2300000, 130: 400000, 7777777: 200000, 480: 200000, 57073: 400000, 1868: 200000}
want = [int(x) for x in sys.argv[1:]] or list(EP)
out = {}
for cid in want:
    out[cid] = []
    for e in EP[cid]:
        r = {"rpc": e}
        try:
            r["client"] = rpc(e, "web3_clientVersion", [], tries=2)
            hd = rpc(e, "eth_getBlockByNumber", ["latest", False], tries=2); r["head"] = q(hd["number"])
            r["hashOk"] = h(header_hash(hd)) == hd["hash"]; r["fields"] = sorted(set(hd) - {"transactions", "uncles", "size", "totalDifficulty", "hash"})[:40] if not r["hashOk"] else None
            n = r["head"] - BACK[cid]
            for name, m, p in (("proofOld", "eth_getProof", [MP, [], hex(n)]), ("receiptsOld", "eth_getBlockReceipts", [hex(n)]), ("logsOld", "eth_getLogs", [{"fromBlock": hex(n), "toBlock": hex(n + 50), "address": MP}])):
                try:
                    x = rpc(e, m, p, tries=2); r[name] = True if x is not None else "null"
                except Exception as ex: r[name] = str(ex)[:80]
            try:
                blk = rpc(e, "eth_getBlockByNumber", [hex(n), True], tries=2); tx = blk["transactions"][-1]["hash"]
                x = rpc(e, "debug_traceTransaction", [tx, {"tracer": "callTracer"}], tries=1); r["traceOld"] = bool(x)
            except Exception as ex: r["traceOld"] = str(ex)[:80]
        except Exception as ex: r["error"] = str(ex)[:120]
        out[cid].append(r); print(cid, json.dumps(r), flush=True)
json.dump(out, open("out/l2probe2-%s.json" % "-".join(map(str, want)), "w"), indent=1)
