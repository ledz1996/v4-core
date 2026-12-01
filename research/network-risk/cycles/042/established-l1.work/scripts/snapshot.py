"""Pin one recent block and fetch header, face code, account proofs, native balance and face balance at that block.
usage: snapshot.py <tag> <rpc> <poolManager> <face> [second rpc]"""
import sys, json, hashlib
sys.path.insert(0, __import__('os').path.dirname(__file__))
from lib import rpc, keccak, verify_account
tag, url, pm, face = sys.argv[1:5]; url2 = sys.argv[5] if len(sys.argv) > 5 else None
head = int(rpc(url, "eth_blockNumber", [])["result"], 16); b = hex(head - 3)
out = {"rpc": url, "block": int(b, 16)}
hdr = rpc(url, "eth_getBlockByNumber", [b, False])["result"]
out["header"] = {k: hdr[k] for k in ("number", "hash", "stateRoot", "timestamp", "miner")}
code = rpc(url, "eth_getCode", [face, b]); out["faceCode"] = code.get("result", code)
pf = rpc(url, "eth_getProof", [face, [], b]); pp = rpc(url, "eth_getProof", [pm, [], b])
out["faceProof"] = pf.get("result", pf); out["pmProof"] = pp.get("result", pp)
out["pmBalance"] = rpc(url, "eth_getBalance", [pm, b]).get("result")
data = "0x70a08231" + pm[2:].rjust(64, "0")
out["faceBalanceOfPm"] = rpc(url, "eth_call", [{"to": face, "data": data}, b])
if url2:
    out["second"] = {"rpc": url2, "pmBalance": rpc(url2, "eth_getBalance", [pm, b]), "faceBalanceOfPm": rpc(url2, "eth_call", [{"to": face, "data": data}, b]),
                     "headerHash": (rpc(url2, "eth_getBlockByNumber", [b, False]).get("result") or {}).get("hash")}
json.dump(out, open(f"raw/{tag}_snapshot.json", "w"), indent=1)
chk = {"block": out["block"], "hash": hdr["hash"], "stateRoot": hdr["stateRoot"]}
if isinstance(out["faceCode"], str):
    cb = bytes.fromhex(out["faceCode"][2:]); chk["faceCodeLen"] = len(cb); chk["faceCodeKeccak"] = "0x" + keccak(cb).hex(); chk["faceCodeSha256"] = hashlib.sha256(cb).hexdigest()
    open(f"raw/{tag}_face_code.hex", "w").write(out["faceCode"][2:])
for name, p, addr in (("face", out["faceProof"], face), ("pm", out["pmProof"], pm)):
    if "accountProof" in p:
        try: chk[name + "Proved"] = verify_account(hdr["stateRoot"], addr, p["accountProof"])
        except Exception as e: chk[name + "Proved"] = "FAILED " + str(e)
    else: chk[name + "Proved"] = p
chk["pmBalanceRpc"] = int(out["pmBalance"], 16) if out["pmBalance"] else None
r = out["faceBalanceOfPm"].get("result"); chk["faceBalanceOfPm"] = int(r, 16) if r and r != "0x" else out["faceBalanceOfPm"]
if url2: chk["second"] = out["second"]
json.dump(chk, open(f"raw/{tag}_snapshot_check.json", "w"), indent=1); print(json.dumps(chk, indent=1))
