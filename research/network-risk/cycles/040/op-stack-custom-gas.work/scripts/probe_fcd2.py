import sys, json; sys.path.insert(0, "scripts")
from lib import *
U = "https://forno.celo.org"; PM = "0x288dc841A52FCA2707c6947B3A777c5E56cd87BC"
sel = lambda s: h(keccak(s.encode())[:4])
d = json.load(open("out/fcd.json")); n = hex(d["block"])
def call(to, sig, args=b""):
    try: return rpc(U, "eth_call", [{"to": to, "data": sel(sig) + args.hex()}, n])
    except Exception as e: return None
for r in d["currencies"]:
    for g in ("adaptedToken()", "getAdaptedToken()"):
        a = call(r["feeCurrency"], g)
        if a and len(a) == 66 and int(a, 16):
            tok = "0x" + a[-40:]; r["token"] = tok; r["isAdapter"] = True; r["adapterGetter"] = g
            r["decimals"] = q(call(tok, "decimals()")); r["pmBalance"] = q(call(tok, "balanceOf(address)", bytes(12) + hx(PM)))
            bb = hx(call(tok, "symbol()")); r["symbol"] = bb[64:64 + int.from_bytes(bb[32:64], "big")].decode()
            break
    # is the token a proxy? read EIP-1967 implementation slot and the Celo proxy slot
    r["impl1967"] = rpc(U, "eth_getStorageAt", [r["token"], "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", n])
    r["implCeloProxy"] = rpc(U, "eth_getStorageAt", [r["token"], h(keccak(b"eip1967.proxy.implementation")) if False else "0x" + (int.from_bytes(keccak(b"eip1967.proxy.implementation"), "big") - 1).to_bytes(32, "big").hex(), n])
    print(r["feeCurrency"], r["token"], r["symbol"], r["decimals"], r["pmBalance"], r["isAdapter"], r["impl1967"][-40:])
json.dump(d, open("out/fcd.json", "w"), indent=1)
