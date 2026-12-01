"""Read the proven receipts of the eight blocks and print every log of each transaction that moved XAMP at the PoolManager.
usage: txs.py <raw dir> <token> <tx hashes...>   (run with python3 -I)"""
import sys, json, glob
raw = sys.argv[1]; token = sys.argv[2].lower(); want = set(sys.argv[3:])
PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
NAMES = {
 "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef": "Transfer(from,to,value|tokenId)",
 "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925": "Approval",
 "0xf208f4912782fd25c7f114ca3723a2d5dd6f3bcc3ac8db5af63baa85f711d5ec": "ModifyLiquidity(id,sender,tickLower,tickUpper,liquidityDelta,salt)",
 "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f": "Swap(id,sender,...)",
 "0xdd466e674ea557f56295e2d0218a125ea4b4f0f6f3307b95f85e6110838d6438": "Initialize(id,currency0,currency1,...)",
 "0x1b3d7edb2e9c0b0e7c525b20aaaef0f5940d2ed71663c7d39266ecafac728859": "ERC6909 Transfer(caller,from,to,id,amount)",
 "0x29ef05caaff9404b7cb6d1c0e9bbae9eaa7ab2541feba1a9c4248594c08156cb": "Donate",
 "0x9e71bc8eea02a63969f509818f2dafb9254532904319f9dbda79b67bd34a5f3d": "LogRebase? (unchecked name)",
}
def s256(h):
    v = int(h, 16); return v - (1 << 256) if v >> 255 else v
outp = []
for f in sorted(glob.glob(raw + "/block_*.json")):
    d = json.load(open(f)); h = d["header"]
    for r in d["receipts"]:
        if r["transactionHash"] not in want: continue
        print("=" * 100)
        print("block", int(h["number"], 16), "time", int(h["timestamp"], 16), "tx", r["transactionHash"], "index", int(r["transactionIndex"], 16), "status", r["status"], "from", r["from"], "to", r["to"], "gasUsed", int(r["gasUsed"], 16), "type", r.get("type"))
        rows = []
        for l in r["logs"]:
            t0 = l["topics"][0] if l["topics"] else ""
            nm = NAMES.get(t0, t0[:10])
            line = f'  log {int(l["logIndex"],16)} {l["address"]} {nm}'
            if t0.startswith("0xddf252ad") and len(l["topics"]) == 3:
                line += f' from 0x{l["topics"][1][26:]} to 0x{l["topics"][2][26:]} value {int(l["data"],16)}'
            elif t0.startswith("0xddf252ad") and len(l["topics"]) == 4:
                line += f' from 0x{l["topics"][1][26:]} to 0x{l["topics"][2][26:]} tokenId {int(l["topics"][3],16)}'
            elif t0.startswith("0xf208f491"):
                dd = l["data"][2:]
                line += f' poolId {l["topics"][1]} sender 0x{l["topics"][2][26:]} tickLower {s256(dd[0:64])} tickUpper {s256(dd[64:128])} liquidityDelta {s256(dd[128:192])} salt 0x{dd[192:256]}'
            else:
                line += f' topics {l["topics"][1:]} data {l["data"][:200]}'
            print(line); rows.append(line.strip())
        outp.append({"block": int(h["number"], 16), "timestamp": int(h["timestamp"], 16), "tx": r["transactionHash"], "index": int(r["transactionIndex"], 16), "status": r["status"], "fromAsServed": r["from"], "to": r["to"], "logs": rows})
json.dump(outp, open(raw + "/tx_logs_" + token[:8] + ".json", "w"), indent=1)
