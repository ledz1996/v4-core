"""H2 step 2: bind one mined PoolManager swap and the PoolManager's storage to the L2 block of the confirmed assertion.
 - newest Swap log of the PoolManager at or below the confirmed block N (block S)
 - headers S..N: each hash recomputed from its RLP, each parentHash equal to the hash below it
 - receipts of S: receipts trie root recomputed and compared with header S; the Swap log is inside
 - eth_getProof for the pool's slot0 and liquidity at S (and at N), verified against the header state roots
Writes raw/l2tie-<chain>.json and raw/l2tie-<chain>-headers.json."""
import sys, copy; from lib import *; from mpt import receipts_root, receipt_bytes
import anchor
PM = {"42161": "0x360e68faccca8ca495c1b759fd9eee466db9fb32", "4663": "0x8366a39cc670b4001a1121b8f6a443a643e40951", "99901": "0xE2e105d3F7209A9DA11f83cCf3E7398a753823F1"}
MAIN = {"42161": "https://arb1.arbitrum.io/rpc", "4663": "https://rpc.mainnet.chain.robinhood.com", "99901": "https://rpc.elysium.kinetiq.xyz"}
PROOF = {"42161": ["https://arbitrum-one.public.blastapi.io", "https://arbitrum.meowrpc.com", "https://arb1.arbitrum.io/rpc"],
         "4663": ["https://rpc.mainnet.chain.robinhood.com"], "99901": ["https://rpc.elysium.kinetiq.xyz"]}
T_SWAP = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()
def s(x, bits): return x - (1 << bits) if x >> (bits - 1) else x

def prove(urls, addr, slots, header):
    """eth_getProof at the header's block from the first provider that serves it; verified against header.stateRoot."""
    last = None
    for u in urls:
        try:
            pr = rpc(u, "eth_getProof", [addr, slots, header["number"]], tries=2)
            root = hx(header["stateRoot"])
            acct = anchor.verify_proof(root, hx(addr), [hx(x) for x in pr["accountProof"]])
            if acct == b"": raise ValueError("account absent")
            fields, _ = anchor.rlp_decode(acct); sroot = fields[2]; vals = {}
            for sl, sp in zip(slots, pr["storageProof"]):
                v = anchor.verify_proof(sroot, hx(sl), [hx(x) for x in sp["proof"]])
                vals[sl] = int.from_bytes(anchor.rlp_decode(v)[0], "big") if v else 0
            return {"provider": u, "client": rpc(u, "web3_clientVersion", []), "storageRoot": "0x" + sroot.hex(), "codeHash": "0x" + fields[3].hex(),
                    "balance": int.from_bytes(fields[1], "big"), "nonce": int.from_bytes(fields[0], "big"), "values": {k: hex(v) for k, v in vals.items()}, "raw": pr}
        except Exception as e: last = f"{u}: {str(e)[:160]}"
    return {"error": last}

def run(cid, window):
    a = json.load(open(os.path.join(RAW, f"assertion-{cid}.json"))); u = MAIN[cid]
    top = a["l2"][0]["header"]; N = int(top["number"], 16); out = {"chainId": cid, "confirmedBlock": N, "confirmedHash": top["hash"], "client": rpc(u, "web3_clientVersion", [])}
    logs = []; hi = N
    while not logs and hi > N - 400 * window:
        lo = hi - window + 1
        logs = rpc(u, "eth_getLogs", [{"address": PM[cid], "topics": [T_SWAP], "fromBlock": hex(lo), "toBlock": hex(hi)}]); hi = lo - 1
    assert logs, "no swap found below the confirmed block"
    S = max(int(l["blockNumber"], 16) for l in logs)
    in_block = [l for l in logs if int(l["blockNumber"], 16) == S]; lg = max(in_block, key=lambda l: int(l["logIndex"], 16))
    out.update(swapBlock=S, distance=N - S, swapLog=lg, swapsInBlock=len(in_block))
    # header chain S..N
    hs = rpc_batch(u, [("eth_getBlockByNumber", [hex(n), False]) for n in range(S, N + 1)])
    json.dump(hs, open(os.path.join(RAW, f"l2tie-{cid}-headers.json"), "w"))
    ok_hash = all(header_hash(h) == h["hash"] for h in hs); ok_link = all(hs[i + 1]["parentHash"] == hs[i]["hash"] for i in range(len(hs) - 1))
    out.update(headers=len(hs), allHashesRecompute=ok_hash, allParentLinks=ok_link, topIsConfirmed=hs[-1]["hash"] == top["hash"] == a["decoded"]["after"]["blockHash"])
    hS = hs[0]
    # receipts of S
    rc = rpc(u, "eth_getBlockReceipts", [hex(S)]); json.dump(rc, open(os.path.join(RAW, f"l2tie-{cid}-receipts.json"), "w"))
    root = receipts_root(rc); out.update(receipts=len(rc), receiptTypes=sorted(set(r.get("type") for r in rc)), receiptsRootRecomputed=root, receiptsRootOK=root == hS["receiptsRoot"])
    hit = [(i, j) for i, r in enumerate(rc) for j, l in enumerate(r["logs"]) if l["address"].lower() == PM[cid].lower() and l["topics"] == lg["topics"] and l["data"] == lg["data"] and l["logIndex"] == lg["logIndex"]]
    out["swapLogInReceipts"] = hit; out["swapTx"] = lg["transactionHash"]
    if hit: out["swapTxStatus"] = rc[hit[0][0]]["status"]; out["swapTxTo"] = rc[hit[0][0]].get("to")
    # planted faults on the receipts of S
    planted = {"tried": 0, "caught": 0}
    if hit:
        i, j = hit[0]
        for kind in ("amount nibble", "price nibble", "status", "log removed"):
            r2 = copy.deepcopy(rc)
            if kind == "amount nibble": d = r2[i]["logs"][j]["data"]; r2[i]["logs"][j]["data"] = d[:65] + ("0" if d[65] != "0" else "1") + d[66:]
            elif kind == "price nibble": d = r2[i]["logs"][j]["data"]; r2[i]["logs"][j]["data"] = d[:193] + ("0" if d[193] != "0" else "1") + d[194:]
            elif kind == "status": r2[i]["status"] = "0x0" if r2[i]["status"] == "0x1" else "0x1"
            else: r2[i]["logs"].pop(j)
            planted["tried"] += 1; planted["caught"] += receipts_root(r2) != hS["receiptsRoot"]
    out["plantedReceiptFaults"] = planted
    # decode the swap
    d = hx(lg["data"]); w = [int.from_bytes(d[k:k + 32], "big") for k in range(0, 192, 32)]
    pool = lg["topics"][1]
    sw = {"poolId": pool, "sender": "0x" + lg["topics"][2][26:], "amount0": s(w[0], 256), "amount1": s(w[1], 256), "sqrtPriceX96": w[2], "liquidity": w[3], "tick": s(w[4], 256), "fee": w[5]}
    out["swap"] = {k: (str(v) if isinstance(v, int) else v) for k, v in sw.items()}
    later = [l for l in in_block if l["topics"][1] == pool and int(l["logIndex"], 16) > int(lg["logIndex"], 16)]
    base = int.from_bytes(keccak(hx(pool) + (6).to_bytes(32, "big")), "big")
    slots = ["0x" + format(base + k, "064x") for k in (0, 1, 2, 3)]
    for name, hdr in (("proofAtSwapBlock", hS), ("proofAtConfirmedBlock", hs[-1])):
        p = prove(PROOF[cid], PM[cid], slots, hdr); out[name] = {k: v for k, v in p.items() if k != "raw"}
        if "raw" in p: json.dump(p["raw"], open(os.path.join(RAW, f"l2tie-{cid}-{name}.json"), "w"))
        if "values" in p:
            s0 = int(p["values"][slots[0]], 16); liq = int(p["values"][slots[3]], 16) & ((1 << 128) - 1)
            out[name]["slot0"] = {"sqrtPriceX96": str(s0 & ((1 << 160) - 1)), "tick": s((s0 >> 160) & 0xffffff, 24), "protocolFee": (s0 >> 184) & 0xffffff, "lpFee": (s0 >> 208) & 0xffffff, "liquidity": str(liq)}
            if name == "proofAtSwapBlock":
                out[name]["equalsSwapEvent"] = (s0 & ((1 << 160) - 1)) == sw["sqrtPriceX96"] and s((s0 >> 160) & 0xffffff, 24) == sw["tick"] and liq == sw["liquidity"]
                # planted fault: a proof node with one byte changed must be rejected
                try:
                    bad = copy.deepcopy(p["raw"]); x = bad["storageProof"][0]["proof"][-1]; bad["storageProof"][0]["proof"][-1] = x[:-2] + ("00" if x[-2:] != "00" else "01")
                    anchor.verify_proof(hx(p["storageRoot"]), hx(slots[0]), [hx(y) for y in bad["storageProof"][0]["proof"]]); out[name]["plantedProofFaultCaught"] = False
                except ValueError: out[name]["plantedProofFaultCaught"] = True
    save(f"l2tie-{cid}.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "swapLog"}, indent=1))

if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]))
