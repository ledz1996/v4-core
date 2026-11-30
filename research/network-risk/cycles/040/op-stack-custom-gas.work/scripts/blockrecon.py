"""Wider sample inside the proof window. For each block: bind header and receipts (header hash recomputed, second provider
serves the same hash, receipts root recomputed), then for every fee-directory token T that (a) has a Transfer log naming the
PoolManager in the block, or (b) was the fee token of a type 0x7b transaction in the block, prove the PoolManager's balance
word in T at N-1 and N and compare the difference with the signed sum of the block's Transfer logs of T naming the PoolManager.
Set P: every block >= LOW in which a fee token transfer names the PoolManager (from the scan files).
Set C: SEED-ed random blocks of the window (control: fee currency transactions of other senders, PoolManager not named).
Usage: blockrecon.py <out.json> <low> <high> <ncontrol> <seed>"""
import sys, json, glob, random, concurrent.futures as cf; sys.path.insert(0, "scripts")
from lib import *
from anchor import verify_proof, rlp_decode
import segment as S
A = S.A; B = S.B; PM = S.PM
fcd = json.load(open("out/fcd.json")); CUR = {r["feeCurrency"]: r for r in fcd["currencies"]}; TOK = {r["token"]: r for r in fcd["currencies"]}
slots = json.load(open("out/slots.json"))
outp, low, high, nc, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
P = set()
for f in glob.glob("out/scan-h-*.json") + ["out/scan-a.json"]:
    for t in json.load(open(f))["all"].values():
        if t["feeTokenTransfers"] and low <= t["block"] <= high: P.add(t["block"])
rnd = random.Random(seed); Cset = set()
while len(Cset) < nc:
    b = rnd.randrange(low, high + 1)
    if b not in P: Cset.add(b)
def slot_of(tok):
    if tok in slots: return slots[tok]
    want = q(rpc(A, "eth_call", [{"to": tok, "data": "0x70a08231" + "0" * 24 + PM[2:]}, "latest"]))
    if want == 0: return None
    for i in list(range(0, 260)) + [0x52c63247e1f47db19d5ce0460030c497f067ca4cebf71ba98eeadabe20bace00]:
        s = h(keccak(bytes(12) + hx(PM) + i.to_bytes(32, "big")))
        v = q(rpc(A, "eth_getStorageAt", [tok, s, "latest"]))
        if v and (v == want or v & ((1 << 255) - 1) == want): slots[tok] = i; return i
    return None
def proven(tok, base, n, root):
    s = h(keccak(bytes(12) + hx(PM) + base.to_bytes(32, "big")))
    pr = rpc(A, "eth_getProof", [tok, [s], hex(n)], tries=12)
    acct = verify_proof(hx(root), hx(tok), [hx(x) for x in pr["accountProof"]]); f, _ = rlp_decode(acct)
    v = verify_proof(f[2], hx(s), [hx(x) for x in pr["storageProof"][0]["proof"]])
    return (int.from_bytes(rlp_decode(v)[0], "big") if v else 0) & ((1 << 255) - 1)
def one(N):
    try:
        hd, rc, c = S.block_bind(N)
        par = rpc(A, "eth_getBlockByNumber", [hex(N - 1), False], accept_null=False)
        okb = all(v for k, v in c.items() if k != "receipts.source") and h(header_hash(par)) == par["hash"] == hd["parentHash"]
        feetoks = {}; n7b = 0
        txs = None
        for r in rc:
            if r["type"] == "0x7b":
                n7b += 1
                # the fee token is the token of the first log (debit) when it is a directory token
                if r["logs"] and r["logs"][0]["address"].lower() in TOK: feetoks[r["logs"][0]["address"].lower()] = feetoks.get(r["logs"][0]["address"].lower(), 0) + 1
        net = {}; cnt = {}
        for r in rc:
            for l in r["logs"]:
                a = l["address"].lower()
                if a in TOK:
                    t = S.tr(l)
                    if t and PM in t[:2]:
                        net[a] = net.get(a, 0) + (t[2] if t[1] == PM else 0) - (t[2] if t[0] == PM else 0); cnt[a] = cnt.get(a, 0) + 1
        rows = []
        for tok in sorted(set(net) | set(feetoks)):
            base = slot_of(tok)
            if base is None: rows.append({"token": tok, "skipped": "no balance slot found (PoolManager holds none)"}); continue
            b0 = proven(tok, base, N - 1, par["stateRoot"]); b1 = proven(tok, base, N, hd["stateRoot"])
            rows.append({"token": tok, "symbol": TOK[tok]["symbol"], "provenDelta": b1 - b0, "logNet": net.get(tok, 0), "pmTransferLogs": cnt.get(tok, 0), "cip64TxsPayingInIt": feetoks.get(tok, 0), "equal": b1 - b0 == net.get(tok, 0)})
        return {"block": N, "hash": hd["hash"], "bound": okb, "cip64Receipts": n7b, "rows": rows}
    except Exception as e:
        return {"block": N, "error": str(e)[:200]}
c0 = rpc(A, "web3_clientVersion", [])
for t in list(TOK): slot_of(t)
json.dump(slots, open("out/slots.json", "w"))
res = {"endpoint": A, "second": B, "clientBefore": c0, "low": low, "high": high, "seed": seed, "P": [], "C": []}
with cf.ThreadPoolExecutor(5) as ex:
    res["P"] = list(ex.map(one, sorted(P))); res["C"] = list(ex.map(one, sorted(Cset)))
res["clientAfter"] = rpc(A, "web3_clientVersion", [])
def summ(L):
    rows = [r for b in L for r in b.get("rows", []) if "equal" in r]
    return {"blocks": len(L), "errors": sum(1 for b in L if "error" in b), "unbound": sum(1 for b in L if b.get("bound") is False), "blocksWithCip64": sum(1 for b in L if b.get("cip64Receipts")),
            "cip64Receipts": sum(b.get("cip64Receipts", 0) for b in L), "tokenRows": len(rows), "equal": sum(r["equal"] for r in rows), "mismatch": [(b["block"], r) for b in L for r in b.get("rows", []) if r.get("equal") is False],
            "rowsWherePMMovedAndSameTokenPaidFees": sum(1 for r in rows if r["pmTransferLogs"] and r["cip64TxsPayingInIt"]), "rowsFeeTokenOnly": sum(1 for r in rows if not r["pmTransferLogs"] and r["cip64TxsPayingInIt"]),
            "cip64FeePaymentsCovered": sum(r["cip64TxsPayingInIt"] for r in rows)}
res["summary"] = {"P": summ(res["P"]), "C": summ(res["C"])}
json.dump(res, open(outp, "w"), indent=1); print(json.dumps(res["summary"], indent=1))
