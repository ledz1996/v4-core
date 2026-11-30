"""Arc: the fee growth words after the researcher's Donate blocks, for pools whose words have not changed
since, proven at a recent block R by eth_getProof from a provider other than the official endpoint,
against the header of R that the official endpoint serves with the same hash. The word before the
Donate block still comes from eth_getStorageAt on the official endpoint (no provider holds that state
for proofs), so this ties the word after to a state root and leaves the word before at grade D."""
import json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from rpc import rpc
src = open(os.path.join(HERE, "donate_proof.py")).read().replace("\nmain()\n", "\n")
dp = {"__file__": os.path.join(HERE, "donate_proof.py")}; exec(compile(src, "donate_proof.py", "exec"), dp)
OFF, PM = "https://rpc.mainnet.arc.io", "0x8366a39CC670B4001A1121B8F6A443A643e40951"
PROV = sys.argv[2]
cases = [(32745052, "0xbb9185ad3ee4a89805a50d29b831fc401225e4339b100bbc98c34efe084fbc1b"), (32242489, "0xeb5437ebb5c3884d2245a7e3f6ca32d85800af119571393765caebd975928b82")]
import subprocess, time
R = int(rpc(OFF, "eth_blockNumber", []), 16) - 6
def proven2(block, slots):
    """proof at "latest" from the other provider (it serves no other block); the header it belongs to is
    found on the official endpoint by matching keccak(first account proof node) with a stateRoot."""
    pr = None
    for i in range(8):
        try:
            pr = rpc(PROV, "eth_getProof", [PM, slots, "latest"], tries=1); break
        except Exception as e:
            err = str(e); time.sleep(5)
    if pr is None: raise RuntimeError("proof provider: " + err)
    root = dp["k"](pr["accountProof"][0][2:])
    head = int(rpc(OFF, "eth_blockNumber", []), 16); hdr = None
    for n in range(head + 2, head - 400, -1):
        try: h = rpc(OFF, "eth_getBlockByNumber", [hex(n), False], tries=1)
        except Exception: continue
        if h and h["stateRoot"] == root: hdr = h; break
    if hdr is None: raise RuntimeError("no official header with the proof's root " + root)
    order = [f for f in dp["ORDER"] if f in hdr]
    p = subprocess.run([dp["GOPROOF"]], input=json.dumps({"header": hdr, "proof": pr, "headerFieldOrder": order}).encode(), capture_output=True)
    return json.loads(p.stdout.decode()), hdr
out = {"official": OFF, "proofProvider": PROV, "clientOfficial": rpc(OFF, "web3_clientVersion", []), "R": R, "cases": []}
for n, pool in cases:
    base = int(dp["k"](pool[2:] + (6).to_bytes(32, "big").hex()), 16)
    slots = [hex(base + i) for i in (0, 1, 2, 3)]
    res, hdr = proven2(R, slots)
    o = hdr
    atN = [int(rpc(OFF, "eth_getStorageAt", [PM, s, hex(n)]), 16) for s in slots]
    atN1 = [int(rpc(OFF, "eth_getStorageAt", [PM, s, hex(n - 1)]), 16) for s in slots]
    pv = [int(res["slots"][s]) for s in slots]
    logs = rpc(OFF, "eth_getLogs", [{"address": PM, "fromBlock": hex(n), "toBlock": hex(n)}])
    mine = [l for l in logs if len(l["topics"]) > 1 and l["topics"][1] == pool]
    don = [(int(l["data"][2:66], 16), int(l["data"][66:130], 16)) for l in mine if l["topics"][0] == dp["T_DONATE"]]
    swaps = [(dp["s128"](l["data"][2:66]), dp["s128"](l["data"][66:130]), int(l["data"][194:258], 16), int(l["data"][322:386], 16)) for l in mine if l["topics"][0] == dp["T_SWAP"]]
    L = atN1[3] & ((1 << 128) - 1)
    words = []
    for i in (0, 1):
        exp = sum((d[i] << 128) // L for d in don if d[i] > 0)
        for s in swaps:
            paid = -s[i]
            if paid > 0:
                fee = paid - (paid * (10**6 - s[3])) // 10**6; exp += (fee << 128) // s[2]
        words.append({"word": f"feeGrowthGlobal{i}X128", "provenAtR": str(pv[1 + i]), "getStorageAtN": str(atN[1 + i]), "getStorageAtNminus1": str(atN1[1 + i]),
                      "unchangedSinceN": pv[1 + i] == atN[1 + i], "expectedDifference": str(exp), "provenAtR_minus_before_equals_expected": (pv[1 + i] - atN1[1 + i]) % (1 << 256) == exp})
    c = {"donateBlock": n, "pool": pool, "donates": [[str(a), str(b)] for a, b in don], "swaps": [[str(x) for x in s] for s in swaps], "liquidityBefore": str(L),
         "headerHashRecomputed": res["headerHashMatches"], "proofsConnect": res["allProofsConnect"], "headerFrom": "official endpoint", "proofFrom": PROV,
         "blockR": int(hdr["number"], 16), "blockHashR": hdr["hash"], "stateRootR": hdr["stateRoot"], "words": words}
    out["cases"].append(c)
    print(n, pool[:12], don, swaps, c["headerHashRecomputed"], c["proofsConnect"], [(w["unchangedSinceN"], w["provenAtR_minus_before_equals_expected"]) for w in words])
json.dump(out, open(sys.argv[1], "w"), indent=1)
