"""Probe endpoints: build string, head, eth_getProof at head and at head-1000, debug_traceTransaction support."""
import json, sys, urllib.request, ssl, time
EP = {
 137: ["https://polygon-bor-rpc.publicnode.com","https://polygon.gateway.tenderly.co","https://polygon-rpc.com","https://polygon.drpc.org","https://1rpc.io/matic","https://rpc.ankr.com/polygon","https://polygon.llamarpc.com","https://polygon-mainnet.public.blastapi.io","https://polygon.meowrpc.com","https://polygon.api.onfinality.io/public","https://endpoints.omniatech.io/v1/matic/mainnet/public","https://polygon.rpc.subquery.network/public","https://rpc-mainnet.matic.quiknode.pro","https://polygon-public.nodies.app","https://polygon.lava.build"],
 56: ["https://bsc-dataseed1.bnbchain.org","https://bsc-dataseed2.bnbchain.org","https://bsc-rpc.publicnode.com","https://bsc.drpc.org","https://1rpc.io/bnb","https://binance.llamarpc.com","https://bsc.meowrpc.com","https://bsc-mainnet.public.blastapi.io","https://bnb.api.onfinality.io/public","https://bsc.rpc.subquery.network/public","https://rpc-bsc.48.club","https://bsc.gateway.tenderly.co","https://bsc-public.nodies.app","https://bsc.lava.build","https://bsc-dataseed.nariox.org","https://bsc.blockrazor.xyz"],
 43114: ["https://api.avax.network/ext/bc/C/rpc","https://avalanche-c-chain-rpc.publicnode.com","https://avalanche.drpc.org","https://1rpc.io/avax/c","https://avax.meowrpc.com","https://avalanche-mainnet.public.blastapi.io/ext/bc/C/rpc","https://avalanche.api.onfinality.io/public/ext/bc/C/rpc","https://avalanche.gateway.tenderly.co","https://avalanche-public.nodies.app/ext/bc/C/rpc","https://avax.lava.build","https://endpoints.omniatech.io/v1/avax/mainnet/public","https://avalanche.rpc.subquery.network/public/ext/bc/C/rpc","https://rpc.ankr.com/avalanche","https://avalanche-c-chain.blockpi.network/v1/rpc/public" if False else "https://avalanche.public-rpc.com","https://api.zan.top/avax-mainnet/ext/bc/C/rpc"],
}
PM = {137:"0x67366782805870060151383f4bbff9dab53e5cd6",56:"0x28e2ea090877bf75740558f6bfb36a5ffee9e9df",43114:"0x06380c0e0912312b5150364b9dc4542ba0dbbc85"}
def rpc(url, method, params, timeout=20):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req = urllib.request.Request(url, body, {"content-type":"application/json","user-agent":"curl/8"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r: d = json.load(r)
    if "error" in d: raise RuntimeError(str(d["error"])[:160])
    return d["result"]
def t(f):
    try: return f()
    except Exception as e: return "ERR " + str(e)[:140]
if __name__ == '__main__':
    out = []
    for cid in [int(x) for x in sys.argv[1:]] or EP:
        for u in EP[cid]:
            row = {"chainId": cid, "rpc": u}
            row["client"] = t(lambda: rpc(u, "web3_clientVersion", []))
            h = t(lambda: rpc(u, "eth_blockNumber", []))
            row["head"] = h
            if isinstance(h, str) and h.startswith("0x"):
                n = int(h, 16)
                for name, b in (("proofHead", n-5), ("proof1k", n-1000), ("proof100k", n-100000)):
                    r = t(lambda: rpc(u, "eth_getProof", [PM[cid], ["0x0"], hex(b)]))
                    row[name] = ("ok storageHash " + r["storageHash"][:18]) if isinstance(r, dict) else r
                row["traceBlock"] = t(lambda: str(rpc(u, "debug_traceBlockByNumber", [hex(n-5), {"tracer":"callTracer"}]))[:60])
            out.append(row); print(json.dumps(row), flush=True)
    json.dump(out, open("out/probe_%s.json" % "_".join(sys.argv[1:] or ["all"]), "w"), indent=1)
