"""R3: Donate on a network, tied to the state root by Merkle proof.
usage: donate_proof.py <label> <rpcA> <rpcB or -> <poolManager> <logs json> <out json> [max candidates]
For each Donate log: all PoolManager logs of the block are read; the block is used only if every
event of that pool in the block is a Donate, or a Swap whose input currency differs from the donated
one (then the swap fee goes to the other fee growth word). The fee growth words and liquidity of the
pool at block N-1 and N are proven with out/goproof (own keccak, own trie walk) against the stateRoot
of the header, the header hash is recomputed from its fields, and rpcB must serve the same hash.
Expected: after - before == sum(floor(amount * 2^128 / liquidity)) mod 2^256.  Sends nothing."""
import json, subprocess, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from rpc import rpc, sha
HERE = os.path.dirname(os.path.abspath(__file__))
GOPROOF = os.path.join(HERE, "..", "out", "goproof")
T_DONATE = "0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb"
def k(hexs): return subprocess.check_output([GOPROOF, "keccak", hexs]).decode().strip()
T_SWAP = k(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)".hex())
T_ML = k(b"ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)".hex())
ORDER = ["parentHash", "sha3Uncles", "miner", "stateRoot", "transactionsRoot", "receiptsRoot", "logsBloom", "difficulty",
         "number", "gasLimit", "gasUsed", "timestamp", "extraData", "mixHash", "nonce", "baseFeePerGas",
         "withdrawalsRoot", "blobGasUsed", "excessBlobGas", "parentBeaconBlockRoot", "requestsHash"]
def s128(h):
    v = int(h, 16); v &= (1 << 128) - 1
    return v - (1 << 128) if v >> 127 else v
def proven(url, pm, slots, block):
    hdr = rpc(url, "eth_getBlockByNumber", [hex(block), False])
    pr = rpc(url, "eth_getProof", [pm, slots, hex(block)])
    order = [f for f in ORDER if f in hdr]
    inp = json.dumps({"header": hdr, "proof": pr, "headerFieldOrder": order}).encode()
    p = subprocess.run([GOPROOF], input=inp, capture_output=True)
    res = json.loads(p.stdout.decode())
    res["blockHash"] = hdr["hash"]; res["stateRoot"] = hdr["stateRoot"]; res["exit"] = p.returncode
    res["rawSha256"] = sha(inp)
    return res, hdr
def main():
    label, A, B, pm, logsf, outf = sys.argv[1:7]
    maxc = int(sys.argv[7]) if len(sys.argv) > 7 else 3
    logs = json.load(open(logsf))["logs"]
    out = {"label": label, "endpointA": A, "endpointB": B, "poolManager": pm, "topics": {"Donate": T_DONATE, "Swap": T_SWAP, "ModifyLiquidity": T_ML}, "cases": [], "skipped": []}
    try: out["clientVersionA"] = rpc(A, "web3_clientVersion", [])
    except Exception as e: out["clientVersionA"] = "error " + str(e)[:80]
    if B != "-":
        try: out["clientVersionB"] = rpc(B, "web3_clientVersion", [])
        except Exception as e: out["clientVersionB"] = "error " + str(e)[:80]
    seen = set()
    for lg in reversed(logs):
        if len(out["cases"]) >= maxc: break
        n = int(lg["blockNumber"], 16); pool = lg["topics"][1]
        if (n, pool) in seen: continue
        seen.add((n, pool))
        blk = rpc(A, "eth_getLogs", [{"address": pm, "fromBlock": hex(n), "toBlock": hex(n)}])
        mine = [l for l in blk if len(l["topics"]) > 1 and l["topics"][1] == pool]
        don = [(int(l["data"][2:66], 16), int(l["data"][66:130], 16)) for l in mine if l["topics"][0] == T_DONATE]
        swaps = [(s128(l["data"][2:66]), s128(l["data"][66:130]), int(l["data"][194:258], 16)) for l in mine if l["topics"][0] == T_SWAP]
        others = [l["topics"][0] for l in mine if l["topics"][0] not in (T_DONATE, T_SWAP)]
        # which fee growth words can be predicted: word i is predictable if no swap in the block has currency i as input
        swapIn0 = any(a0 < 0 for a0, a1, _ in swaps); swapIn1 = any(a1 < 0 for a0, a1, _ in swaps)
        if others:
            out["skipped"].append({"block": n, "pool": pool, "why": "ModifyLiquidity or other pool event in block"}); continue
        base = int(k(pool[2:] + (6).to_bytes(32, "big").hex()), 16)
        slots = [hex(base + i) for i in (0, 1, 2, 3)]
        try:
            before, h0 = proven(A, pm, slots, n - 1)
            after, h1 = proven(A, pm, slots, n)
        except Exception as e:
            out["skipped"].append({"block": n, "pool": pool, "why": "proof fetch failed: " + str(e)[:160]}); continue
        vb = [int(before["slots"][s]) for s in slots]; va = [int(after["slots"][s]) for s in slots]
        liqB, liqA = vb[3] & ((1 << 128) - 1), va[3] & ((1 << 128) - 1)
        case = {"block": n, "tx": lg["transactionHash"], "pool": pool, "donates": [[str(a), str(b)] for a, b in don], "swapsInBlockSamePool": len(swaps),
                "slotBase": hex(base), "before": before, "after": after, "liquidityBefore": str(liqB), "liquidityAfter": str(liqA)}
        ok = before["exit"] == 0 and after["exit"] == 0 and before["headerHashMatches"] and after["headerHashMatches"]
        ok = ok and h1["parentHash"] == h0["hash"]
        case["parentLinkHolds"] = h1["parentHash"] == h0["hash"]
        if B != "-":
            try:
                b0 = rpc(B, "eth_getBlockByNumber", [hex(n - 1), False]); b1 = rpc(B, "eth_getBlockByNumber", [hex(n), False])
                case["secondProviderSameHashes"] = (b0["hash"] == h0["hash"] and b1["hash"] == h1["hash"] and b1["stateRoot"] == h1["stateRoot"] and b0["stateRoot"] == h0["stateRoot"])
            except Exception as e:
                case["secondProviderSameHashes"] = "error " + str(e)[:120]
        words = []
        for i, name in ((0, "feeGrowthGlobal0X128"), (1, "feeGrowthGlobal1X128")):
            total = sum(d[i] for d in don)
            diff = (va[1 + i] - vb[1 + i]) % (1 << 256)
            w = {"word": name, "donated": str(total), "provenBefore": str(vb[1 + i]), "provenAfter": str(va[1 + i]), "provenDifference": str(diff)}
            if (swapIn0 if i == 0 else swapIn1):
                w["status"] = "not predicted: a swap in the block pays its fee into this word"
            elif liqB != liqA:
                w["status"] = "not predicted: liquidity changed in the block"
            else:
                exp = sum((d[i] * (1 << 128)) // liqB for d in don if d[i] > 0) % (1 << 256)
                w["expectedDifference"] = str(exp); w["status"] = "equal" if exp == diff else "DIFFERENT"
            words.append(w)
        case["words"] = words; case["proofsAndHeadersOk"] = ok
        out["cases"].append(case)
        print(n, pool[:12], "donates", don, "swaps", len(swaps), "ok", ok, [(w["word"][-6:], w["status"]) for w in words], case.get("secondProviderSameHashes"))
    json.dump(out, open(outf, "w"), indent=1)
main()
