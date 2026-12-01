"""Tie of OP Mainnet tx 0x0bbad5e6...7ed0 (block 160,230,318) to game 21711 on Ethereum.
Own code only (vk.py, l1.py). Writes raw answers to raw/ and prints a JSON summary."""
import sys, json, os; sys.path.insert(0, os.path.dirname(__file__)); from vk import *; from l1 import *
L2 = "https://optimism.drpc.org"; L2b = sys.argv[1] if len(sys.argv) > 1 else "https://optimism-rpc.publicnode.com"
T = 160230318; PM = "0x9a13f98cb987694c9f086b1f5eb990eea8264ec3"; MP = "0x4200000000000000000000000000000000000016"
POOL = "c68a16ae9f4ef1f071d2e14e76d50990728c14f2ea46e28c995a173735068310"
GAME = "0xf177be1cc911f7283685eb2e4816f83f489c312a"
FIELDS = ["parentHash","sha3Uncles","miner","stateRoot","transactionsRoot","receiptsRoot","logsBloom","difficulty","number","gasLimit","gasUsed","timestamp","extraData","mixHash","nonce","baseFeePerGas","withdrawalsRoot","blobGasUsed","excessBlobGas","parentBeaconBlockRoot","requestsHash"]
SCAL = {"difficulty","number","gasLimit","gasUsed","timestamp","baseFeePerGas","blobGasUsed","excessBlobGas"}
def hhash(h):
    items = []
    for f in FIELDS:
        if f not in h: break
        items.append(qint(h[f]) if f in SCAL else H(h[f]))
    return "0x" + keccak(rlp(items)).hex(), len(items)
res = {}
hdr = {}
for b in (T - 1, T):
    h = call(L2, "eth_getBlockByNumber", [hex(b), False]); h2 = call(L2b, "eth_getBlockByNumber", [hex(b), False])
    json.dump(h, open(f"raw/op_hdr_{b}.json", "w"))
    rh, nf = hhash(h)
    res[f"hdr{b}"] = {"servedHash": h["hash"], "recomputed": rh, "fields": nf, "secondProviderHash": h2["hash"], "match": rh == h["hash"] == h2["hash"]}
    hdr[b] = h
res["parentLink"] = hdr[T]["parentHash"] == hdr[T - 1]["hash"]
# message passer storage root at T
p = call(L2, "eth_getProof", [MP, [], hex(T)]); json.dump(p, open("raw/op_proof_mp.json", "w"))
acct = mpt_get(H(hdr[T]["stateRoot"]), H(MP), p["accountProof"]); a = unrlp(acct)
mpRoot = a[2]
res["msgPasser"] = {"storageRootProven": "0x" + mpRoot.hex(), "equalsWithdrawalsRoot": "0x" + mpRoot.hex() == hdr[T].get("withdrawalsRoot")}
out = keccak(b"\x00" * 32 + H(hdr[T]["stateRoot"]) + mpRoot + H(hdr[T]["hash"]))
ts = int(hdr[T]["timestamp"], 16)
sup = b"\x01" + ts.to_bytes(8, "big") + (10).to_bytes(32, "big") + out
ed = both(GAME, "extraData()"); edb = H(ed)[64:64 + int(ed[66:130], 16)]
rc = both(GAME, "rootClaim()")
res["outputRoot"] = "0x" + out.hex(); res["superRootPreimageEqualsExtraData"] = sup == edb
res["rootClaimOnL1"] = rc; res["keccakSuperRoot"] = "0x" + keccak(sup).hex(); res["rootClaimMatch"] = rc == "0x" + keccak(sup).hex()
res["gameCreator"] = addr(both(GAME, "gameCreator()")); res["gameStatus"] = word(both(GAME, "status()"))
# pool words
base = int.from_bytes(keccak(H(POOL) + (6).to_bytes(32, "big")), "big")
slots = {"slot0": base, "feeGrowth0": base + 1, "feeGrowth1": base + 2, "liquidity": base + 3}
words = {}
for b in (T - 1, T):
    pr = call(L2, "eth_getProof", [PM, ["0x%064x" % s for s in slots.values()], hex(b)]); json.dump(pr, open(f"raw/op_proof_pm_{b}.json", "w"))
    acc = unrlp(mpt_get(H(hdr[b]["stateRoot"]), H(PM), pr["accountProof"]))
    sr = acc[2]; words[b] = {}
    for (name, s), sp in zip(slots.items(), pr["storageProof"]):
        assert int(sp["key"], 16) == s
        v = mpt_get(sr, s.to_bytes(32, "big"), sp["proof"]); v = int.from_bytes(unrlp(v), "big") if v else 0
        words[b][name] = v
        assert v == int(sp["value"], 16), "proof value differs from served value"
    words[b]["codeHash"] = "0x" + acc[3].hex()
def dec0(w):
    sp = w & ((1 << 160) - 1); t = (w >> 160) & 0xffffff; t = t - (1 << 24) if t >> 23 else t
    return {"sqrtPriceX96": sp, "tick": t, "protocolFee": (w >> 184) & 0xffffff, "lpFee": (w >> 208) & 0xffffff}
res["pool"] = {b: {"slot0": dec0(words[b]["slot0"]), "liquidity": words[b]["liquidity"], "fg0": words[b]["feeGrowth0"], "fg1": words[b]["feeGrowth1"], "codeHash": words[b]["codeHash"]} for b in (T - 1, T)}
code = call(L2, "eth_getCode", [PM, hex(T)]); res["codeHashMatchesServedCode"] = "0x" + keccak(H(code)).hex() == words[T]["codeHash"]
logs = call(L2, "eth_getLogs", [{"fromBlock": hex(T), "toBlock": hex(T), "address": PM, "topics": [None, "0x" + POOL]}])
json.dump(logs, open("raw/op_logs_T.json", "w")); res["poolLogsInT"] = [(l["transactionHash"], l["logIndex"], l["topics"][0][:10]) for l in logs]
print(json.dumps(res, indent=1, default=str))
