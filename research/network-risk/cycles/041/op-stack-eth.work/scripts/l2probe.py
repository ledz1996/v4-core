import sys, json; sys.path.insert(0, "scripts")
from lib import *
EP = {10: ["https://mainnet.optimism.io", "https://optimism-rpc.publicnode.com", "https://optimism.drpc.org"],
      8453: ["https://mainnet.base.org", "https://base-rpc.publicnode.com", "https://base.drpc.org"],
      130: ["https://mainnet.unichain.org", "https://unichain-rpc.publicnode.com", "https://unichain.drpc.org"],
      7777777: ["https://rpc.zora.energy", "https://zora.drpc.org"],
      480: ["https://worldchain-mainnet.g.alchemy.com/public", "https://worldchain.drpc.org", "https://480.rpc.thirdweb.com"],
      57073: ["https://rpc-gel.inkonchain.com", "https://rpc-qnd.inkonchain.com", "https://ink.drpc.org"],
      1868: ["https://rpc.soneium.org", "https://soneium.drpc.org", "https://soneium-rpc.publicnode.com"]}
MP = "0x4200000000000000000000000000000000000016"
out = {}
for cid, eps in EP.items():
    out[cid] = []
    for e in eps:
        r = {"rpc": e}
        try:
            r["client"] = rpc(e, "web3_clientVersion", [], tries=2)
            hd = rpc(e, "eth_getBlockByNumber", ["latest", False], tries=2); r["head"] = q(hd["number"])
            fin = rpc(e, "eth_getBlockByNumber", ["finalized", False], tries=2); r["finalized"] = q(fin["number"])
            for back, name in ((3000, "proof-3k"), (100000, "proof-100k"), (800000, "proof-800k")):
                try:
                    rpc(e, "eth_getProof", [MP, [], hex(r["head"] - back)], tries=1); r[name] = True
                except Exception as ex: r[name] = str(ex)[:90]
        except Exception as ex: r["error"] = str(ex)[:120]
        out[cid].append(r); print(cid, json.dumps(r))
json.dump(out, open("out/l2probe.json", "w"), indent=1)
