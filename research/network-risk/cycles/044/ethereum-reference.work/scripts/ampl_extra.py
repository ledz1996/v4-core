"""Token proofs at extra blocks and two read-only calls at the finalized block. usage: ampl_extra.py <scripts dir> <raw dir> <block,...>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from lib import *
out = sys.argv[2]; blocks = [int(x) for x in sys.argv[3].split(",")]
A = "0xd46ba6d942050d489dbd938a2c909a5d5039a161"; PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
bal_slot = "0x" + keccak(bytes(12) + h2b(PM) + (158).to_bytes(32, "big")).hex()
rows = []
for n in blocks:
    hs = {}
    for ep in ("publicnode", "tenderly", "drpc"):
        try:
            h = rpc(ep, "eth_getBlockByNumber", [hex(n), False]); hh, _ = header_hash(h); assert "0x" + hh.hex() == h["hash"]; hs[ep] = h
        except Exception as e: print("header", ep, n, "FAILED", str(e)[:150])
    assert len(hs) >= 2 and len({h["hash"] for h in hs.values()}) == 1
    h = list(hs.values())[0]; p = None
    for ep in ("mevblocker", "blast"):
        try: p = rpc(ep, "eth_getProof", [A, [hex(156), hex(157), bal_slot], hex(n)], timeout=90); src = ep; break
        except Exception as e: print("proof", ep, n, str(e)[:150])
    acc = rlp_decode(verify_proof(h2b(h["stateRoot"]), h2b(A), p["accountProof"])); v = {}
    for s in p["storageProof"]:
        sv = verify_proof(acc[2], int(s["key"], 16).to_bytes(32, "big"), s["proof"]); v[int(s["key"], 16)] = int.from_bytes(rlp_decode(sv), "big") if sv is not None else 0
    row = {"number": n, "hash": h["hash"], "headerOperators": list(hs), "proofFrom": src, "totalSupply": v[156], "balanceOfPoolManager": v[int(bal_slot, 16)] // v[157]}
    rows.append(row); print(row)
calls = []
fin = rpc("publicnode", "eth_getBlockByNumber", ["finalized", False])["number"]
for amt in (16, 17):
    data = "0xa9059cbb" + "0" * 24 + "000000000000000000000000000000000000dead" + hex(amt)[2:].rjust(64, "0")
    for ep in ("publicnode", "tenderly"):
        p = subprocess.run(["curl", "-s", "-m", "40", "-X", "POST", "-H", "content-type: application/json", "--data", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": PM, "to": A, "data": data}, fin]}), EP[ep]], capture_output=True)
        calls.append({"endpoint": ep, "block": int(fin, 16), "call": f"AMPL.transfer(0x...dead, {amt}) from the PoolManager address", "answer": p.stdout.decode()[:300]}); print(calls[-1])
json.dump({"proofs": rows, "gradeDCalls": calls}, open(out + "/ampl_extra.json", "w"), indent=1)
