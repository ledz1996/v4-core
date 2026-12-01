"""Were the position NFTs of the depositor moved to the account that later withdrew? ERC-721 Transfer logs of the
PositionManager between the deposit and the withdrawal. Usage: python3 -I posm_transfers.py <scriptsdir> <out.json>"""
import sys, json
sys.path.insert(0, sys.argv[1])
from rpc import call
URL = "https://gateway.tenderly.co/public/mainnet"
POSM = "0xbd216513d74c8cf14cf4747e6aaa6420ff64ee9e"
T = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
A = "0x019211f714755fe64dd947c1938aedc019038788"; B = "0xd0389521699a1d5fa96a59c00b63dd7f794575b2"
p = lambda a: "0x" + "0" * 24 + a[2:]
r1 = call(URL, "eth_getLogs", [{"address": POSM, "topics": [T, p(A), p(B)], "fromBlock": hex(26449000), "toBlock": hex(26481881)}], 90)
r2 = call(URL, "eth_getLogs", [{"address": POSM, "topics": [T, "0x" + "0" * 64, p(A)], "fromBlock": hex(26449000), "toBlock": hex(26449000)}], 90)
r3 = call(URL, "eth_getLogs", [{"address": POSM, "topics": [T, p(B), "0x" + "0" * 64], "fromBlock": hex(26481881), "toBlock": hex(26481881)}], 90)
out = {"movedFromDepositorToWithdrawer": r1.get("result"), "mintedToDepositorAtDeposit": r2.get("result"), "burnedByWithdrawer": r3.get("result")}
json.dump(out, open(sys.argv[2], "w"), indent=1)
ids = lambda L: sorted(int(l["topics"][3], 16) for l in (L or []))
print("minted to depositor in block 26449000:", ids(out["mintedToDepositorAtDeposit"]))
print("moved depositor -> withdrawer:", [(int(l["topics"][3], 16), int(l["blockNumber"], 16), l["transactionHash"]) for l in (out["movedFromDepositorToWithdrawer"] or [])])
print("burned by withdrawer in block 26481881:", ids(out["burnedByWithdrawer"]))
for k, v in (("r1", r1), ("r2", r2), ("r3", r3)):
    if "result" not in v: print(k, json.dumps(v)[:300])
