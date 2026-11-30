"""R3 on Arc: the fee growth words of the researcher's four Donate blocks, proven by eth_getProof from
https://arc.drpc.org against the stateRoot of the header, header hash recomputed, and the same hash
required from the official endpoint (which serves no proofs). Expected difference recomputed here from
the block's logs: floor(donate*2^128/L) + sum floor(fee_i*2^128/L), fee_i = in_i - floor(in_i*(1e6-f)/1e6)
for swaps that take the word's currency as input (exact-input, single step, SwapMath.sol:64-82)."""
import json, subprocess, sys, os, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from rpc import rpc, sha
spec = importlib.util.spec_from_file_location("dp", os.path.join(HERE, "donate_proof.py"))
src = open(os.path.join(HERE, "donate_proof.py")).read().replace("\nmain()\n", "\n")
dp = {"__file__": os.path.join(HERE, "donate_proof.py")}; exec(compile(src, "donate_proof.py", "exec"), dp)
OFF, DRPC, PM = "https://rpc.mainnet.arc.io", "https://arc.drpc.org", "0x8366a39CC670B4001A1121B8F6A443A643e40951"
blocks = [int(x) for x in sys.argv[2:]]
out = {"official": OFF, "proofs": DRPC, "clientOfficial": rpc(OFF, "web3_clientVersion", []), "clientProofs": rpc(DRPC, "web3_clientVersion", []), "cases": []}
for n in blocks:
    logs = rpc(OFF, "eth_getLogs", [{"address": PM, "fromBlock": hex(n), "toBlock": hex(n)}])
    pools = sorted({l["topics"][1] for l in logs if l["topics"][0] == dp["T_DONATE"]})
    for pool in pools:
        mine = [l for l in logs if len(l["topics"]) > 1 and l["topics"][1] == pool]
        don = [(int(l["data"][2:66], 16), int(l["data"][66:130], 16)) for l in mine if l["topics"][0] == dp["T_DONATE"]]
        swaps = [(dp["s128"](l["data"][2:66]), dp["s128"](l["data"][66:130]), int(l["data"][194:258], 16), int(l["data"][322:386], 16)) for l in mine if l["topics"][0] == dp["T_SWAP"]]
        others = [l["topics"][0] for l in mine if l["topics"][0] not in (dp["T_DONATE"], dp["T_SWAP"])]
        base = int(dp["k"](pool[2:] + (6).to_bytes(32, "big").hex()), 16)
        slots = [hex(base + i) for i in (0, 1, 2, 3)]
        case = {"block": n, "pool": pool, "donates": [[str(a), str(b)] for a, b in don], "swaps": [[str(x) for x in s] for s in swaps], "otherPoolEvents": len(others)}
        try:
            before, h0 = dp["proven"](DRPC, PM, slots, n - 1); after, h1 = dp["proven"](DRPC, PM, slots, n)
        except Exception as e:
            case["error"] = str(e)[:300]; out["cases"].append(case); print(n, "proof error", case["error"]); continue
        o0 = rpc(OFF, "eth_getBlockByNumber", [hex(n - 1), False]); o1 = rpc(OFF, "eth_getBlockByNumber", [hex(n), False])
        case["officialServesSameHashesAndRoots"] = o0["hash"] == h0["hash"] and o1["hash"] == h1["hash"] and o0["stateRoot"] == h0["stateRoot"] and o1["stateRoot"] == h1["stateRoot"]
        case["headerHashRecomputed"] = [before["headerHashMatches"], after["headerHashMatches"]]
        case["proofsConnect"] = [before["allProofsConnect"], after["allProofsConnect"]]
        case["blockHash"] = h1["hash"]; case["stateRoot"] = h1["stateRoot"]
        vb = [int(before["slots"][s]) for s in slots]; va = [int(after["slots"][s]) for s in slots]
        # official eth_getStorageAt for the same words (what the researcher read)
        offv = [int(rpc(OFF, "eth_getStorageAt", [PM, s, hex(n)]), 16) for s in slots[1:3]]
        case["officialGetStorageAtEqualsProven"] = offv == va[1:3]
        L0, L1 = vb[3] & ((1 << 128) - 1), va[3] & ((1 << 128) - 1)
        case["liquidity"] = [str(L0), str(L1)]
        words = []
        for i, name in ((0, "feeGrowthGlobal0X128"), (1, "feeGrowthGlobal1X128")):
            diff = (va[1 + i] - vb[1 + i]) % (1 << 256)
            exp = sum((d[i] << 128) // L0 for d in don if d[i] > 0)
            for s in swaps:
                paid = -s[i]
                if paid > 0:
                    f = s[3]; fee = paid - (paid * (10**6 - f)) // 10**6
                    exp += (fee << 128) // s[2]
            st = "equal" if exp == diff and L0 == L1 and not others else ("DIFFERENT" if L0 == L1 and not others else "not predicted")
            words.append({"word": name, "provenBefore": str(vb[1 + i]), "provenAfter": str(va[1 + i]), "provenDifference": str(diff), "expectedDifference": str(exp), "status": st})
        case["words"] = words
        out["cases"].append(case)
        print(n, pool[:12], don, swaps, case["officialServesSameHashesAndRoots"], case["headerHashRecomputed"], case["proofsConnect"], case["officialGetStorageAtEqualsProven"], [(w["word"][-6:], w["status"]) for w in words])
json.dump(out, open(sys.argv[1], "w"), indent=1)
