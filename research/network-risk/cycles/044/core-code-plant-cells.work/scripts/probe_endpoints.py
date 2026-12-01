import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
XAMP = "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
pad = "0x" + "0"*24 + PM[2:]
urls = ["https://ethereum-rpc.publicnode.com", "https://eth.llamarpc.com", "https://eth.drpc.org", "https://1rpc.io/eth",
        "https://rpc.flashbots.net", "https://eth.merkle.io", "https://cloudflare-eth.com", "https://ethereum.blockpi.network/v1/rpc/public",
        "https://eth-mainnet.public.blastapi.io", "https://rpc.mevblocker.io", "https://eth.meowrpc.com", "https://rpc.payload.de", "https://eth.blockrazor.xyz", "https://gateway.tenderly.co/public/mainnet", "https://mainnet.gateway.tenderly.co"]
out = {}
for u in urls:
    r = {}
    r["blockNumber"] = call(u, "eth_blockNumber", [])
    r["logs_1000"] = call(u, "eth_getLogs", [{"address": XAMP, "fromBlock": hex(26477497), "toBlock": hex(26478497), "topics": [T, pad]}])
    r["logs_all"] = call(u, "eth_getLogs", [{"address": XAMP, "fromBlock": hex(26477497), "toBlock": hex(26534649), "topics": [T, pad]}])
    r["archive_call"] = call(u, "eth_call", [{"to": XAMP, "data": "0x70a08231" + pad[2:]}, hex(26477497)])
    def short(x):
        s = json.dumps(x)
        return s[:200]
    print(u, {k: short(v) for k, v in r.items()})
    out[u] = r
json.dump(out, open(sys.argv[2], "w"), indent=1)
