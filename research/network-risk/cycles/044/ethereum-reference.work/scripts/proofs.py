"""Headers from three operators, header hash recomputed, account and storage proofs walked to the state root.
usage: proofs.py <scripts dir> <raw dir>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]
X = "0xf911a7ec46a2c6fa49193212fe4a2a9b95851c27"; RB = "0x8ceb211a7567cf399e1ee01e6974bf4a13b64c04"
PM = "000000000004444c5dc75cb358380d2e3de08a90"
slot_bal = "0x" + keccak(bytes(12) + bytes.fromhex(PM) + (3).to_bytes(32, "big")).hex()
fin = rpc("publicnode", "eth_getBlockByNumber", ["finalized", False])
FIN = int(fin["number"], 16)
events = [26209876, 26347329, 26362365, 26445646, 26447499, 26449000, 26481881, 26481994]
blocks = sorted(set([b - 1 for b in events] + events + [26477497, 26534649, FIN]))
res = {"finalizedAtRun": FIN, "slotGonBalancePoolManager": slot_bal, "blocks": []}
def proof(addr, keys, n):
    last = None
    for ep in ("mevblocker", "blast"):
        try: return ep, rpc(ep, "eth_getProof", [addr, keys, hex(n)])
        except Exception as e: last = e
    raise last
def check_account(p, state_root, addr):
    v = verify_proof(state_root, h2b(addr), p["accountProof"])
    assert v is not None, "account absent"
    acc = rlp_decode(v)
    assert acc[2] == h2b(p["storageHash"]) and acc[3] == h2b(p["codeHash"])
    vals = {}
    for s in p["storageProof"]:
        key = int(s["key"], 16).to_bytes(32, "big")
        sv = verify_proof(acc[2], key, s["proof"])
        val = int.from_bytes(rlp_decode(sv), "big") if sv is not None else 0
        assert val == int(s["value"], 16)
        vals[s["key"]] = val
    return acc, vals
for n in blocks:
    hs = {}
    for ep in ("publicnode", "tenderly", "mevblocker"):
        try:
            h = rpc(ep, "eth_getBlockByNumber", [hex(n), False]); hh, extra = header_hash(h)
            assert "0x" + hh.hex() == h["hash"], (ep, n, "header hash does not recompute", extra)
            hs[ep] = h
        except Exception as e:
            hs[ep] = None; print("header", ep, n, "FAILED", str(e)[:200])
    got = [h for h in hs.values() if h]
    assert len(got) >= 2 and len({h["hash"] for h in got}) == 1, (n, "operators disagree")
    h = got[0]; sr = h2b(h["stateRoot"])
    ep, p = proof(X, ["0x0", "0x1", "0x2", slot_bal], n)
    acc, v = check_account(p, sr, X)
    ep2, p2 = proof(RB, ["0x0", "0x2", "0x5", "0x6", "0x7", "0x8"], n)
    acc2, v2 = check_account(p2, sr, RB)
    gons, gpf = v[slot_bal], v["0x2"]
    row = {"number": n, "hash": h["hash"], "stateRoot": h["stateRoot"], "receiptsRoot": h["receiptsRoot"], "timestamp": int(h["timestamp"], 16),
           "headerOperators": [k for k, x in hs.items() if x], "atOrBelowFinalized": n <= FIN, "proofFrom": [ep, ep2],
           "token": {"owner": hex(v["0x0"]), "totalSupply": v["0x1"], "gonsPerFragment": str(gpf), "gonBalancePoolManager": str(gons),
                     "balanceOfPoolManager": gons // gpf, "gonRemainder": str(gons % gpf), "codeHash": p["codeHash"]},
           "rebaser": {"owner": hex(v2["0x0"]), "token": hex(v2["0x2"]), "lastRebase": v2["0x5"], "timeBetweenRebases": v2["0x6"], "lastExchangeRate": v2["0x7"], "guarded": v2["0x8"], "codeHash": p2["codeHash"]}}
    res["blocks"].append(row)
    json.dump({"header": h, "tokenProof": p, "rebaserProof": p2}, open(f"{out}/proof_{n}.json", "w"))
    print(n, row["headerOperators"], "supply", row["token"]["totalSupply"], "PM balance", row["token"]["balanceOfPoolManager"], "lastRebase", row["rebaser"]["lastRebase"], "guarded", row["rebaser"]["guarded"], "rate", row["rebaser"]["lastExchangeRate"])
json.dump(res, open(f"{out}/proofs_summary.json", "w"), indent=1)
