#!/usr/bin/env python3
"""Verifier live harness, part 2: own lean round priced on Arc, fee sample. Read-only.
usage: python3 -I harness/v_live2.py <tree/out> <results dir> <raw dir>
"""
import hashlib, json, random, sys, time, urllib.request

RPC = "https://rpc.mainnet.arc.io"
FACE = "0x3600000000000000000000000000000000000000"
ARC_PM = "0x8366a39CC670B4001A1121B8F6A443A643e40951"  # address from state/networks.json (balance read only)
UNIT = 10**12
OUT, RES, RAW = sys.argv[1], sys.argv[2], sys.argv[3]
_log = open(RAW + "/rpc_log2.jsonl", "a")
_id = 0


def rpc(method, params, keep=True):
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-client"})
    time.sleep(0.35)
    with urllib.request.urlopen(req, timeout=120) as r:
        ans = json.loads(r.read())
    if keep:
        short = json.dumps(params)
        if len(short) > 600:
            short = short[:200] + "...<%d chars>" % len(short)
        a = json.dumps(ans)
        _log.write(json.dumps({"method": method, "params": short, "answer": a if len(a) < 4000 else a[:4000] + "..."}) + "\n")
    return ans


def scratch(label):
    return "0x" + hashlib.sha256(("verify-arc-face-unit-ledger-1/" + label).encode()).hexdigest()[:40]


def art(p):
    return json.load(open(OUT + "/" + p))


def runtime(p, self_addr=None):
    a = art(p)
    code = bytearray.fromhex(a["deployedBytecode"]["object"][2:])
    for _, places in a["deployedBytecode"].get("immutableReferences", {}).items():
        for pl in places:
            code[pl["start"]:pl["start"] + 32] = bytes(12) + bytes.fromhex(self_addr[2:])
    return "0x" + code.hex()


def word(v):
    if isinstance(v, str):
        v = int(v, 16)
    return "%064x" % v


def words(h):
    h = h[2:]
    return [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]


M, SKIM, ORCH, EOA = (scratch(x) for x in ("manager", "skimlean", "orchlean", "eoa"))
pm_code = runtime("PoolManager.sol/PoolManager.json", M)
skim_code = runtime("VLean.sol/SkimLean.json")
orch_code = runtime("VLean.sol/OrchLean.json")
GO = art("VLean.sol/OrchLean.json")["methodIdentifiers"]["go(address,address,address,uint256)"]
RUN = art("VLean.sol/SkimLean.json")["methodIdentifiers"]["run(address,address,uint256)"]

res = {}
head = rpc("eth_getBlockByNumber", ["latest", False])["result"]
block = head["number"]
latest = int(block, 16)
bf = int(head["baseFeePerGas"], 16)
res["block"], res["baseFeePerGas"] = block, bf


def over(skim=skim_code):
    return {M: {"code": pm_code, "balance": hex(10**18)}, SKIM: {"code": skim, "balance": "0x0"},
            ORCH: {"code": orch_code}, EOA: {"balance": hex(10**21)}}


lean = {}
for n in (0, 1, 100, 200, 1000):
    ans = rpc("eth_call", [{"from": EOA, "to": ORCH, "data": "0x" + GO + word(M) + word(SKIM) + word(FACE) + word(n), "gas": hex(29_000_000)}, block, over()])
    w = words(ans["result"])
    lean[n] = dict(zip(["pm0", "pm1", "skim1", "roundsGas", "runGas"], w))
    assert w[2] == n * (UNIT - 1) and w[0] - w[1] == w[2], w
res["lean"] = lean
marg = (lean[1000]["roundsGas"] - lean[200]["roundsGas"]) / 800
res["leanMarginalGasPerRound"] = marg
res["leanMarginalGasPerRound_100_200"] = (lean[200]["roundsGas"] - lean[100]["roundsGas"]) / 100

# whole-transaction gas as the node estimates it (EOA -> SkimLean.run), if the endpoint takes overrides here
est = {}
for n in (1, 100, 1000):
    ans = rpc("eth_estimateGas", [{"from": EOA, "to": SKIM, "data": "0x" + RUN + word(M) + word(FACE) + word(n)}, block, over()])
    est[n] = int(ans["result"], 16) if "result" in ans else {"error": ans.get("error")}
res["estimateGas_wholeTx"] = est
# control: a SkimLean whose code is STOP gains nothing (the call does nothing)
ans = rpc("eth_call", [{"from": EOA, "to": SKIM, "data": "0x" + RUN + word(M) + word(FACE) + word(5)}, block, over("0x00")])
res["CTL_stop_code_result"] = ans.get("result", ans.get("error"))

# face constants
res["face_decimals"] = int(rpc("eth_call", [{"to": FACE, "data": "0x313ce567"}, block])["result"], 16)
res["face_DECIMALS_SCALING_FACTOR"] = int(rpc("eth_call", [{"to": FACE, "data": "0xccd92d3e"}, block])["result"], 16)
fp = rpc("eth_call", [{"to": "0x3600000000000000000000000000000000000001", "data": "0x9242164f"}, block])
res["protocolConfig_feeParams_words"] = [str(x) for x in words(fp["result"])] if "result" in fp else fp.get("error")
bal = int(rpc("eth_getBalance", [ARC_PM, block])["result"], 16)
res["arcPoolManagerAddressNativeBalance"] = str(bal)
res["arcPoolManagerAddressNativeBalance_mod_unit"] = bal % UNIT

# fee sample: 60 windows of 1024 blocks at random heights (seed 4812) plus the newest window and the first one
rnd = random.Random(4812)
ends = sorted(set([latest, 1024] + [rnd.randrange(1024, latest) for _ in range(60)]))
lo, hi, nblk, fails = None, None, 0, 0
lo_at = None
for e in ends:
    ans = rpc("eth_feeHistory", [hex(1024), hex(e), []], keep=False)
    if "result" not in ans:
        fails += 1
        continue
    oldest = int(ans["result"]["oldestBlock"], 16)
    fees = [int(x, 16) for x in ans["result"]["baseFeePerGas"]][:-1]
    for i, f in enumerate(fees):
        if oldest + i < 2:
            continue
        nblk += 1
        if lo is None or f < lo:
            lo, lo_at = f, oldest + i
        if hi is None or f > hi:
            hi = f
res["feeSample"] = {"windows": len(ends), "failed": fails, "blocksFrom2": nblk, "minBaseFee": lo, "minAtBlock": lo_at, "maxBaseFee": hi, "seed": 4812}
for b in (0, 1, 2):
    res["baseFee_block_%d" % b] = int(rpc("eth_getBlockByNumber", [hex(b), False])["result"]["baseFeePerGas"], 16)

gain = UNIT - 1
res["price"] = {
    "gainPerRoundWei": gain,
    "costPerRoundWei_at_%d" % bf: int(marg * bf),
    "costOverGain_at_current": marg * bf / gain,
    "costOverGain_at_block1_fee": marg * res["baseFee_block_1"] / gain,
    "breakEvenBaseFeeWei": gain / marg,
    "breakEvenGasPerRound_at_current": gain / bf,
}
json.dump(res, open(RES + "/v_live2.json", "w"), indent=1)
print(json.dumps(res, indent=1))
