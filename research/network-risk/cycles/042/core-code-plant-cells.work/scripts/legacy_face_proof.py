"""A3, network half, OP Mainnet (10) and Zora (7777777): the LegacyERC20ETH predeploy as a face of the native asset.
For each chain, at one block: header, eth_getProof for the PoolManager and for 0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000,
both account proofs walked from the header's state root (own verifier below), keccak of eth_getCode against the proven
code hash, balanceOf(PoolManager) on the face against the proven balance, and transfer(to, 0) and transfer(to, 1) as
eth_call with the PoolManager as sender. Read-only JSON-RPC, no keys. Raw answers to <outdir>/legacy_<chainId>.json.
Usage: python3 -I scripts/legacy_face_proof.py <networks.json> <outdir>"""
import json, sys, urllib.request, sha3
FACE = "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000"
def k(b): return sha3.keccak_256(b).digest()
def rlp_dec(b, i=0):
    x = b[i]
    if x < 0x80: return b[i:i+1], i+1
    if x < 0xb8: l = x-0x80; return b[i+1:i+1+l], i+1+l
    if x < 0xc0: ll = x-0xb7; l = int.from_bytes(b[i+1:i+1+ll], 'big'); return b[i+1+ll:i+1+ll+l], i+1+ll+l
    if x < 0xf8: l = x-0xc0; s = i+1
    else: ll = x-0xf7; l = int.from_bytes(b[i+1:i+1+ll], 'big'); s = i+1+ll
    out = []; j = s
    while j < s+l:
        v, j = rlp_dec(b, j); out.append(v)
    return out, s+l
def nib(b): return [n for x in b for n in (x >> 4, x & 15)]
def walk(root, addr, proof):
    path = nib(k(bytes.fromhex(addr[2:]))); want = root; pi = 0
    for raw in proof:
        nb = bytes.fromhex(raw[2:])
        assert k(nb) == want, "node hash mismatch"
        node, _ = rlp_dec(nb)
        if len(node) == 17:
            want = node[path[pi]]; pi += 1
            if want == b'': return None
        else:
            hp = nib(node[0]); seg = hp[1:] if hp[0] & 1 else hp[2:]
            if path[pi:pi+len(seg)] != seg: return None
            pi += len(seg)
            if hp[0] & 2: return rlp_dec(node[1])[0]
            want = node[1]
    raise Exception("proof ended early")
def mk(url):
    def rpc(m, p):
        req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(), headers={"Content-Type": "application/json", "User-Agent": "research-client"})
        return json.loads(urllib.request.urlopen(req, timeout=40).read())
    return rpc
nets = {n["chainId"]: n for n in json.load(open(sys.argv[1]))["networks"]}
for cid in (10, 7777777):
    n = nets[cid]; rpc = mk(n["rpc"]); pm = n["poolManager"]; raw = {"chainId": cid, "rpc": n["rpc"]}
    try:
        raw["clientVersion"] = rpc("web3_clientVersion", [])
        bn = hex(int(rpc("eth_blockNumber", [])["result"], 16) - 2)
        hdr = rpc("eth_getBlockByNumber", [bn, False])["result"]; raw["header"] = hdr
        root = bytes.fromhex(hdr["stateRoot"][2:])
        res = {"chainId": cid, "block": int(bn, 16), "blockHash": hdr["hash"], "stateRoot": hdr["stateRoot"]}
        for name, a in (("poolManager", pm), ("face", FACE)):
            pr = rpc("eth_getProof", [a, [], bn]); raw["proof_" + name] = pr
            if "result" not in pr: res[name + "_proof"] = {"refused": pr.get("error")}; continue
            acct = walk(root, a, pr["result"]["accountProof"])
            res[name + "_proof"] = None if acct is None else {"nonce": int.from_bytes(acct[0], 'big'), "balance": str(int.from_bytes(acct[1], 'big')), "storageRoot": "0x" + acct[2].hex(), "codeHash": "0x" + acct[3].hex()}
        code = rpc("eth_getCode", [FACE, bn]); raw["code_face"] = code
        cb = bytes.fromhex(code["result"][2:]); res["face_code_len"] = len(cb); res["face_code_keccak"] = "0x" + k(cb).hex()
        bo = rpc("eth_call", [{"to": FACE, "data": "0x70a08231" + "0" * 24 + pm[2:]}, bn]); raw["balanceOf"] = bo
        res["face_balanceOf_poolManager"] = str(int(bo["result"], 16)) if "result" in bo else bo
        gb = rpc("eth_getBalance", [pm, bn]); res["eth_getBalance_poolManager"] = str(int(gb["result"], 16))
        to = "0" * 24 + "000000000000000000000000000000000000bEEF"
        for amt in (0, 1):
            t = rpc("eth_call", [{"from": pm, "to": FACE, "data": "0xa9059cbb" + to + "%064x" % amt}, bn]); raw["transfer_%d" % amt] = t
            res["transfer_%d_from_poolManager" % amt] = t.get("result") or t.get("error")
        for slot_name, slot in (("eip1967_impl", "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"),):
            res[slot_name] = rpc("eth_getStorageAt", [FACE, slot, bn]).get("result")
        raw["summary"] = res
        print(json.dumps(res, indent=1))
    except Exception as e:
        raw["exception"] = repr(e); print(cid, "ERR", repr(e))
    json.dump(raw, open(sys.argv[2] + "/legacy_%d.json" % cid, "w"))
