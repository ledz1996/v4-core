import sys, json, subprocess, os
from vlib import rpc, keccak
import replay
A = "https://api.avax.network/ext/bc/C/rpc"; PM = replay.CFG[43114]["pm"]
T_XFER = "0x" + keccak(b"Transfer(address,address,address,uint256,uint256)").hex()
latest = int(rpc(A, "eth_blockNumber", []), 16) - 60
want = {replay.T_MOD: 6, T_XFER: 4, replay.T_SWAP: 3}
picked = []
for lo in range(latest - 4000, latest, 100):
    logs = rpc(A, "eth_getLogs", [{"address": PM, "fromBlock": hex(lo), "toBlock": hex(lo + 99), "topics": [list(want)]}])
    for l in logs:
        t = l["topics"][0]; n = int(l["blockNumber"], 16)
        if want[t] > 0 and all(abs(n - p) > 12 for p in picked): want[t] -= 1; picked.append(n)
print("picked", picked, flush=True)
for n in picked:
    r = subprocess.run([sys.executable, os.path.join(replay.HERE, "avax.py"), str(n), "--tag", "recent"], capture_output=True, text=True)
    print((r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1][:420], flush=True)
