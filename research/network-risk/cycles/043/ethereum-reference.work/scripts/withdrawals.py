"""For each withdrawal recipient of the finalized block N: proof-verified balance at N-1 and N,
code length, and whether a plain value call with empty calldata would be accepted (eth_call)."""
import json, sys, urllib.request, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ethlib import keccak, rlp_decode, verify_proof, h2b, header_hash
URL = "https://eth.blockrazor.xyz"; URL2 = "https://eth.blockrazor.xyz"
def rpc(url, method, params, raw=False):
    time.sleep(1.5)
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"content-type": "application/json", "user-agent": "curl/8"})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    if raw: return r
    if "error" in r: raise RuntimeError(r["error"])
    return r["result"]
hdr = json.load(open(sys.argv[1])); n = hdr["number"]
parent = rpc(URL2, "eth_getBlockByNumber", [hex(n - 1), False])
assert "0x" + header_hash(parent).hex() == hdr["header"]["parentHash"], "parent header does not hash to parentHash"
roots = {n - 1: h2b(parent["stateRoot"]), n: h2b(hdr["header"]["stateRoot"])}
blk = rpc(URL2, "eth_getBlockByNumber", [hex(n), True])
txaddrs = set()
for t in blk["transactions"]:
    txaddrs.add(t["from"].lower()); txaddrs.add((t.get("to") or "").lower())
def bal(a, num):
    p = rpc(URL, "eth_getProof", [a, [], hex(num)])
    v = verify_proof(roots[num], keccak(h2b(a)), [h2b(x) for x in p["accountProof"]])
    if v is None: return 0, keccak(b"")
    f = rlp_decode(v); return int.from_bytes(f[1], "big"), f[3]
sums = {}
for w in hdr["withdrawals"]:
    sums[w["address"]] = sums.get(w["address"], 0) + int(w["amount"], 16) * 10**9
out = []
for a, s in sums.items():
    b0, _ = bal(a, n - 1); b1, ch = bal(a, n)
    code = h2b(rpc(URL2, "eth_getCode", [a, hex(n)]))
    try:
        r = rpc(URL2, "eth_call", [{"from": "0x000000000000000000000000000000000000dEaD", "to": a, "value": "0x1"}, hex(n),
                                   {"0x000000000000000000000000000000000000dEaD": {"balance": "0xde0b6b3a7640000"}}], raw=True)
    except Exception as ex:
        r = {"error": "endpoint refused the call: " + str(ex)[:80]}
    e = {"address": a, "withdrawnWei": s, "balanceBefore": b0, "balanceAfter": b1, "delta": b1 - b0, "deltaEqualsWithdrawals": b1 - b0 == s,
         "codeLen": len(code), "codeHashProven": "0x" + ch.hex(), "codeMatches": keccak(code) == ch,
         "isTxSenderOrTargetInBlock": a.lower() in txaddrs,
         "plainValueCallAccepted": None if "refused" in json.dumps(r) else "error" not in r, "plainValueCallAnswer": json.dumps(r)[:160]}
    out.append(e); print(e, flush=True)
    json.dump({"block": n, "parentHashChecked": True, "endpoint": URL, "recipients": out}, open(sys.argv[2], "w"), indent=1)
json.dump({"block": n, "parentHashChecked": True, "recipients": out}, open(sys.argv[2], "w"), indent=1)
