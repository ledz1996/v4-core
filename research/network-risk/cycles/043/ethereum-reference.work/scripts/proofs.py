"""For each address: eth_getProof at the finalized block, verify the account proof against the header
state root, fetch the code, check keccak(code) == codeHash from the proof, and read the code for
balanceOf(address) (0x70a08231), BALANCE (0x31) and SELFBALANCE (0x47)."""
import json, sys, urllib.request, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ethlib import keccak, rlp_decode, verify_proof, h2b, EMPTY_CODE

URL = "https://eth.blockrazor.xyz"
URL2 = "https://ethereum-rpc.publicnode.com"
URL3 = "https://eth.blockrazor.xyz"
def rpc(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"content-type": "application/json", "user-agent": "curl/8"})
    time.sleep(1.5)
    r = json.load(urllib.request.urlopen(req, timeout=60))
    if "error" in r: raise RuntimeError(r["error"])
    return r["result"]

hdr = json.load(open(sys.argv[1]))
num = hex(hdr["number"]); root = h2b(hdr["header"]["stateRoot"])
PM = "0x000000000004444c5dc75cB358380D2e3dE08A90"
addrs = [("native currency id address(0)", "0x" + "00" * 20)]
names = {1: "ECREC", 2: "SHA256", 3: "RIPEMD160", 4: "ID", 5: "MODEXP", 6: "BN254_ADD", 7: "BN254_MUL", 8: "BN254_PAIRING",
         9: "BLAKE2F", 10: "KZG_POINT_EVALUATION", 11: "BLS12_G1ADD", 12: "BLS12_G1MSM", 13: "BLS12_G2ADD", 14: "BLS12_G2MSM",
         15: "BLS12_PAIRING_CHECK", 16: "BLS12_MAP_FP_TO_G1", 17: "BLS12_MAP_FP2_TO_G2", 256: "P256VERIFY"}
for n, nm in names.items(): addrs.append(("precompile " + nm, "0x%040x" % n))
addrs += [("system caller SYSTEM_ADDRESS", "0xfffffffffffffffffffffffffffffffffffffffe"),
          ("EIP-4788 beacon roots", "0x000F3df6D732807Ef1319fB7B8bB8522d0Beac02"),
          ("EIP-2935 history storage", "0x0000F90827F1C53a10cb7A02335B175320002935"),
          ("EIP-7002 withdrawal requests", "0x00000961Ef480Eb55e80D19ad83579A64c007002"),
          ("EIP-7251 consolidation requests", "0x0000BBdDc7CE488642fb579F8B00f3a590007251"),
          ("deposit contract", "0x00000000219ab540356cBB839Cbe05303d7705Fa"),
          ("EIP-8282 builder deposit (named in client source, not active)", "0x0000BFF46984E3725691FA540A8C7589300D8282"),
          ("EIP-8282 builder exit (named in client source, not active)", "0x000064D678505AD48F8CCB093BC65613800E8282"),
          ("EIP-7997 deterministic factory (named in geth source)", "0x4e59b44847b379578588920cA78FbF26c0B4956C"),
          ("PoolManager", PM)]

def ops(code):
    """Linear disassembly: list of (pc, opcode), skipping PUSH data."""
    i = 0; out = []
    while i < len(code):
        op = code[i]; out.append((i, op))
        i += 1 + (op - 0x5f if 0x60 <= op <= 0x7f else 0)
    return out

res = []
for label, a in addrs:
    cf = os.path.join(sys.argv[2], "proof_" + a.lower() + "_" + str(hdr["number"]) + ".json")
    if os.path.exists(cf):
        p = json.load(open(cf))
    else:
        p = rpc(URL, "eth_getProof", [a, [], num]); p["_endpoint"] = URL
        json.dump(p, open(cf, "w"))
    val = verify_proof(root, keccak(h2b(a)), [h2b(x) for x in p["accountProof"]])
    if val is None:
        acct = {"exists": False, "nonce": 0, "balance": 0, "codeHash": "0x" + EMPTY_CODE.hex()}
    else:
        nonce, bal, sroot, ch = rlp_decode(val)
        acct = {"exists": True, "nonce": int.from_bytes(nonce, "big"), "balance": int.from_bytes(bal, "big"),
                "storageRoot": "0x" + sroot.hex(), "codeHash": "0x" + ch.hex()}
    code = h2b(rpc(URL3, "eth_getCode", [a, num]))
    code2 = h2b(rpc(URL2, "eth_getCode", [a, num]))
    o = ops(code)
    entry = {"label": label, "address": a, **acct, "codeLen": len(code),
             "codeMatchesProvenHash": "0x" + keccak(code).hex() == acct["codeHash"],
             "secondEndpointSameCode": code == code2,
             "hasBalanceOfSelector": bytes.fromhex("70a08231") in code,
             "hasTransferSelector": bytes.fromhex("a9059cbb") in code,
             "BALANCEopcodes": sum(1 for _, x in o if x == 0x31), "SELFBALANCEopcodes": sum(1 for _, x in o if x == 0x47),
             "push4": sorted({code[pc + 1:pc + 5].hex() for pc, x in o if x == 0x63 and pc + 5 <= len(code)})[:40] if len(code) < 8000 else "omitted"}
    if len(code) and len(code) < 30000 and label != "PoolManager":
        open(os.path.join(sys.argv[2], "code_" + a.lower() + ".hex"), "w").write(code.hex())
    res.append(entry)
    print(label, a, "exists" if acct["exists"] else "absent", "bal", acct["balance"], "codeLen", len(code), "hashOK", entry["codeMatchesProvenHash"],
          "balanceOf", entry["hasBalanceOfSelector"], "BALANCE", entry["BALANCEopcodes"], "SELFBALANCE", entry["SELFBALANCEopcodes"])
json.dump({"block": hdr["number"], "stateRoot": hdr["header"]["stateRoot"], "accounts": res}, open(os.path.join(sys.argv[2], "proofs.json"), "w"), indent=1)
