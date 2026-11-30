import sys, json; sys.path.insert(0, "scripts")
from lib import *
U = "https://forno.celo.org"
FCD = "0x15F344b9E6c3Cb6F0376A36A64928b13F62C6276"
PM = "0x288dc841A52FCA2707c6947B3A777c5E56cd87BC"
sel = lambda s: h(keccak(s.encode())[:4])
blk = rpc(U, "eth_getBlockByNumber", ["latest", False]); n = blk["number"]
out = {"endpoint": U, "client": rpc(U, "web3_clientVersion", []), "block": q(n), "blockHash": blk["hash"], "directory": FCD}
raw = rpc(U, "eth_call", [{"to": FCD, "data": sel("getCurrencies()")}, n])
b = hx(raw); cnt = int.from_bytes(b[32:64], "big"); cur = ["0x" + b[64 + 32 * i + 12: 96 + 32 * i].hex() for i in range(cnt)]
out["currencies"] = []
for c in cur:
    row = {"feeCurrency": c}
    def call(to, sig, args=b""):
        try: return rpc(U, "eth_call", [{"to": to, "data": sel(sig) + args.hex()}, n])
        except Exception as e: return None
    ad = call(c, "adaptedToken()")
    tok = "0x" + ad[-40:] if ad and len(ad) == 66 else c
    row["token"] = tok; row["isAdapter"] = tok != c
    sy = call(tok, "symbol()")
    try: bb = hx(sy); row["symbol"] = bb[64:64 + int.from_bytes(bb[32:64], "big")].decode()
    except Exception: row["symbol"] = None
    row["decimals"] = q(call(tok, "decimals()") or "0x0")
    row["pmBalance"] = q(call(tok, "balanceOf(address)", bytes(12) + hx(PM)) or "0x0")
    row["codeLen"] = len(hx(rpc(U, "eth_getCode", [c, n])))
    cfg = call(FCD, "getCurrencyConfig(address)", bytes(12) + hx(c)); row["config"] = cfg
    out["currencies"].append(row)
out["directoryOwner"] = "0x" + rpc(U, "eth_call", [{"to": FCD, "data": sel("owner()")}, n])[-40:]
json.dump(out, open("out/fcd.json", "w"), indent=1)
for r in out["currencies"]: print(r["feeCurrency"], r["token"], r["symbol"], r["decimals"], r["pmBalance"], r["isAdapter"])
print(out["directoryOwner"], out["block"], out["client"])
