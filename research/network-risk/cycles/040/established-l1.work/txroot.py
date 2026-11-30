"""Bind the transaction inputs used by the replay to the block header: fetch the raw bytes of every transaction of each
captured block, check keccak(raw) against the transaction hash, rebuild the transactions trie and compare its root with
the block's transactionsRoot, recompute the block hash from the body's header fields, and check that the input, to and
value fields that the replay used for PoolManager transactions are the ones inside the raw bytes.
  txroot.py <chainId>"""
import json, os, sys, glob, time, ssl, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mpt, verify
URL = {56: ["https://bsc-rpc.publicnode.com", "https://bsc-dataseed1.bnbchain.org"], 137: ["https://polygon-bor-rpc.publicnode.com", "https://rpc-mainnet.matic.quiknode.pro"],
       43114: ["https://api.avax.network/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com"]}
_ctx = ssl.create_default_context()
def batch(urls, reqs):
    body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(reqs)]).encode()
    for a in range(6):
        for u in urls:
            try:
                req = urllib.request.Request(u, body, {"content-type": "application/json", "user-agent": "curl/8"})
                with urllib.request.urlopen(req, timeout=40, context=_ctx) as r: d = json.load(r)
                d = sorted(d, key=lambda x: x["id"])
                if len(d) == len(reqs): return [x.get("result") for x in d]
            except Exception as e: pass
        time.sleep(1 + a)
    return [None] * len(reqs)
DATA_IDX = {0: 5, 1: 6, 2: 7, 3: 7, 4: 7}
def fields(raw):
    ty = 0 if raw[0] >= 0xc0 else raw[0]
    if ty not in DATA_IDX: return None
    it = mpt.dec(raw if ty == 0 else raw[1:]); i = DATA_IDX[ty]
    return {"to": "0x" + it[i - 2].hex() if it[i - 2] else None, "value": int.from_bytes(it[i - 1], "big"), "input": "0x" + it[i].hex()}
def main(cid):
    out = {"chainId": cid, "blocks": 0, "rootOk": 0, "rootOkWithoutStateSync": 0, "blockHashRecomputed": 0, "txs": 0, "hashOk": 0, "pmTxs": 0, "pmInputsBound": 0, "bad": []}
    for p in sorted(glob.glob(os.path.join(HERE, "raw", str(cid), "*.json"))):
        cap = json.load(open(p))
        for b in cap["blocks"]:
            blk = b["block"]; txs = blk["transactions"]; raws = []
            for i in range(0, len(txs), 60): raws += batch(URL[cid], [("eth_getRawTransactionByHash", [t["hash"]]) for t in txs[i:i + 60]])
            for attempt in range(4):   # a provider sometimes answers part of a batch with null
                miss = [i for i, r in enumerate(raws) if r is None]
                if not miss: break
                time.sleep(1 + attempt)
                for i0 in range(0, len(miss), 20):
                    got = batch(list(reversed(URL[cid])) if attempt % 2 else URL[cid], [("eth_getRawTransactionByHash", [txs[i]["hash"]]) for i in miss[i0:i0 + 20]])
                    for i, r in zip(miss[i0:i0 + 20], got): raws[i] = r
            out["blocks"] += 1; out["txs"] += len(txs)
            if verify.header_hash(blk, cid): out["blockHashRecomputed"] += 1
            okh = [r is not None and "0x" + mpt.keccak(bytes.fromhex(r[2:])).hex() == t["hash"] for r, t in zip(raws, txs)]
            out["hashOk"] += sum(okh)
            have = [bytes.fromhex(r[2:]) for r, o in zip(raws, okh) if o]
            root = lambda rs: "0x" + mpt.build_root([(mpt.enc(mpt.int_be(i)), r) for i, r in enumerate(rs)]).hex()
            if all(okh) and root(have) == blk["transactionsRoot"]: out["rootOk"] += 1; good = True
            elif all(okh[:-1]) and txs and root(have[:len(txs) - 1]) == blk["transactionsRoot"]: out["rootOkWithoutStateSync"] += 1; good = True
            else: good = False; out["bad"].append({"file": os.path.relpath(p, HERE), "block": int(blk["number"], 16), "missing": okh.count(False)})
            for i in b["calls"]:
                t = txs[int(i)]; out["pmTxs"] += 1
                if not okh[int(i)] or not good: continue
                f = fields(bytes.fromhex(raws[int(i)][2:]))
                if f and f["input"] == t["input"] and (f["to"] or None) == (t["to"] or None) and f["value"] == int(t["value"], 16): out["pmInputsBound"] += 1
    json.dump(out, open(os.path.join(HERE, "out", f"txroot_{cid}.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "bad"}), "bad:", out["bad"][:3])
if __name__ == "__main__": main(int(sys.argv[1]))
