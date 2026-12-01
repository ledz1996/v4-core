"""Find Elysium transactions in raw/ely_logs.json that send a Universal Router V4_SWAP (command 0x10) whose actions hold
SWAP_EXACT_OUT_SINGLE (0x08) or SWAP_EXACT_OUT (0x09). Shuffled with seed 41043, at most N transactions read."""
import sys, json, random, os
sys.path.insert(0, os.path.dirname(__file__)); from rpc import rpc
from eth_abi_lite import dec_bytes, dec_bytes_array
U = "https://rpc.elysium.kinetiq.xyz"; UR = {"0x1b341fdd55d56f8e08409a2c25ddfad93eb03c1a", "0xa13f7611115752deb2b13813bdde16a5073e4b45"}
d = json.load(open(os.path.join(os.path.dirname(__file__), "..", "raw", "ely_logs.json")))
hs = sorted({l["transactionHash"] for l in d["logs"]}); random.Random(41043).shuffle(hs)
hits = []; seen = 0
for h in hs[:int(sys.argv[1])]:
    t = rpc(U, "eth_getTransactionByHash", [h])[0]; seen += 1
    if t["to"] not in UR: continue
    data = bytes.fromhex(t["input"][10:])
    try:
        cmds = dec_bytes(data, 0); inputs = dec_bytes_array(data, 32)
        for c, inp in zip(cmds, inputs):
            if c & 0x3f == 0x10:
                actions = dec_bytes(inp, 0)
                if 0x08 in actions or 0x09 in actions: hits.append({"tx": h, "block": int(t["blockNumber"], 16), "actions": actions.hex()})
    except Exception as e: pass
json.dump({"seed": 41043, "read": seen, "hits": hits}, open(os.path.join(os.path.dirname(__file__), "..", "out", "ely_exactout.json"), "w"), indent=1)
print(seen, len(hits), hits[:5])
