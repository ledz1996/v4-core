"""H1, execution side: tie the PoolManager account, code and storage words to the execution state root that the
sync committee signed (out/lc-*.json, field "signed").

  exec_tie.py <work dir> <lc json> <out json> <rpc1> [<rpc2>]

The state root, block hash, parent hash, receipts root and timestamp used here come from the signed execution
header, never from the RPC. The RPC supplies only preimages: the header fields (their RLP must hash to the signed
block hash), Merkle proof nodes, the code (its keccak must equal the proven code hash) and receipts (their trie
must hash to the signed receipts root).

Proof walking is tools/opdiff/anchor.py verify_proof. RLP encoding, the header hash and the receipts trie are
written here.
"""
import sys, os, json, hashlib, copy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "../../../../tools/opdiff")))
import rpcu
from anchor import verify_proof, rlp_decode, nibbles
from evm import keccak

PM = "0x000000000004444c5dc75cb358380d2e3de08a90"
BEACON_ROOTS = "0x000f3df6d732807ef1319fb7b8bb8522d0beac02"      # EIP-4788
HISTORY = "0x0000f90827f1c53a10cb7a02335b175320002935"           # EIP-2935
RING = 8191
SWAP_TOPIC = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()

def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)
def ib(n): return n.to_bytes((n.bit_length() + 7) // 8, "big")
def qty(s): return ib(int(s, 16))
def rlp(x):
    if isinstance(x, (bytes, bytearray)):
        x = bytes(x)
        if len(x) == 1 and x[0] < 0x80: return x
        return (bytes([0x80 + len(x)]) if len(x) < 56 else bytes([0xb7 + len(ib(len(x)))]) + ib(len(x))) + x
    body = b"".join(rlp(i) for i in x)
    return (bytes([0xc0 + len(body)]) if len(body) < 56 else bytes([0xf7 + len(ib(len(body)))]) + ib(len(body))) + body

HEADER_FIELDS = [("parentHash", 0), ("sha3Uncles", 0), ("miner", 0), ("stateRoot", 0), ("transactionsRoot", 0), ("receiptsRoot", 0),
                 ("logsBloom", 0), ("difficulty", 1), ("number", 1), ("gasLimit", 1), ("gasUsed", 1), ("timestamp", 1), ("extraData", 0),
                 ("mixHash", 0), ("nonce", 0), ("baseFeePerGas", 1), ("withdrawalsRoot", 0), ("blobGasUsed", 1), ("excessBlobGas", 1),
                 ("parentBeaconBlockRoot", 0), ("requestsHash", 0)]
def header_hash(h):
    items = []
    for name, is_int in HEADER_FIELDS:
        if name not in h or h[name] is None: break
        items.append(qty(h[name]) if is_int else hx(h[name]))
    return keccak(rlp(items))

# ---------------------------------------------------------------- a Merkle Patricia trie writer (for the receipts root)
def hp(path, leaf):
    flag = (2 if leaf else 0) + (len(path) & 1)
    n = [flag] + ([] if len(path) & 1 else [0]) + list(path)
    return bytes(n[i] << 4 | n[i + 1] for i in range(0, len(n), 2))
def trie_root(items):
    kvs = sorted((nibbles(k), v) for k, v in items.items())
    def ref(node):
        e = rlp(node); return node if len(e) < 32 else keccak(e)
    def build(kv, d):
        if len(kv) == 1: return [hp(kv[0][0][d:], True), kv[0][1]]
        a, b = kv[0][0], kv[-1][0]; i = d
        while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
        if i > d: return [hp(a[d:i], False), ref(build(kv, i))]
        br = [b""] * 17
        for nib in range(16):
            sub = [x for x in kv if len(x[0]) > d and x[0][d] == nib]
            if sub: br[nib] = ref(build(sub, d + 1))
        for p, v in kv:
            if len(p) == d: br[16] = v
        return br
    if not kvs: return keccak(rlp(b""))
    return keccak(rlp(build(kvs, 0)))
def receipt_bytes(r):
    body = rlp([b"\x01" if int(r["status"], 16) else b"", qty(r["cumulativeGasUsed"]), hx(r["logsBloom"]),
                [[hx(l["address"]), [hx(t) for t in l["topics"]], hx(l["data"])] for l in r["logs"]]])
    t = int(r.get("type", "0x0"), 16)
    return body if t == 0 else bytes([t]) + body
def receipts_root(receipts):
    return trie_root({rlp(ib(i)): receipt_bytes(r) for i, r in enumerate(receipts)})

# ---------------------------------------------------------------- proofs against a given root
def prove_account(root, address, proof):
    v = verify_proof(root, hx(address), [hx(x) for x in proof["accountProof"]])
    if v == b"": return None
    f, _ = rlp_decode(v)
    return {"nonce": int.from_bytes(f[0], "big"), "balance": int.from_bytes(f[1], "big"), "storageRoot": f[2], "codeHash": f[3]}
def prove_slot(storage_root, slot_hex, sp):
    v = verify_proof(storage_root, hx(slot_hex), [hx(x) for x in sp["proof"]])
    return int.from_bytes(rlp_decode(v)[0], "big") if v else 0
def slot_hex(n): return "0x" + format(n, "064x")

def main():
    work, lcp, outp, rpc1 = sys.argv[1:5]; rpc2 = sys.argv[5] if len(sys.argv) > 5 else None
    signed = json.load(open(lcp))["signed"]
    N = signed["executionBlockNumber"]; root = hx(signed["executionStateRoot"]); tag = hex(N)
    rawd = os.path.join(work, "raw"); out = {"signed": signed, "checks": [], "ok": True}
    def check(name, ok, **kw):
        out["checks"].append({"check": name, "ok": bool(ok), **kw}); out["ok"] &= bool(ok)
        print(("ok   " if ok else "FAIL ") + name + " " + json.dumps(kw)[:300], flush=True)
    def save(name, obj):
        p = os.path.join(rawd, name); json.dump(obj, open(p, "w")); return hashlib.sha256(open(p, "rb").read()).hexdigest()
    out["endpoints"] = {rpc1: {"before": rpcu.call(rpc1, "web3_clientVersion", [])}}
    if rpc2: out["endpoints"][rpc2] = {"before": rpcu.call(rpc2, "web3_clientVersion", [])}

    # 1. the header: its RLP must hash to the signed block hash
    head = rpcu.call(rpc1, "eth_getBlockByNumber", [tag, False]); out["headerSha256"] = save(f"header-{N}.json", head)
    hh = header_hash(head)
    check("header RLP hashes to the signed execution block hash", "0x" + hh.hex() == signed["executionBlockHash"], recomputed="0x" + hh.hex(),
          headerFieldsUsed=len([1 for n, _ in HEADER_FIELDS if n in head]))
    check("header stateRoot, receiptsRoot, parentHash, timestamp equal the signed execution header",
          head["stateRoot"] == signed["executionStateRoot"] and head["receiptsRoot"] == signed["executionReceiptsRoot"]
          and head["parentHash"] == signed["executionParentHash"] and int(head["timestamp"], 16) == signed["executionTimestamp"])
    check("header parentBeaconBlockRoot equals the signed beacon header's parent root", head["parentBeaconBlockRoot"] == signed["beaconParentRoot"])
    if rpc2:
        h2 = rpcu.call(rpc2, "eth_getBlockByNumber", [tag, False])
        check("second operator serves the same header", h2 and h2["hash"] == signed["executionBlockHash"] and header_hash(h2) == hh)

    # 2. system contracts whose words the signed headers fix: a test of the proof walk that no RPC can pass by agreement
    ts = signed["executionTimestamp"]
    pr = rpcu.call(rpc1, "eth_getProof", [BEACON_ROOTS, [slot_hex(ts % RING), slot_hex(ts % RING + RING)], tag]); save(f"proof-4788-{N}.json", pr)
    a = prove_account(root, BEACON_ROOTS, pr)
    v0, v1 = prove_slot(a["storageRoot"], slot_hex(ts % RING), pr["storageProof"][0]), prove_slot(a["storageRoot"], slot_hex(ts % RING + RING), pr["storageProof"][1])
    check("EIP-4788 ring: proven timestamp word equals the signed timestamp", v0 == ts, proven=v0)
    check("EIP-4788 ring: proven root word equals the signed beacon parent root", slot_hex(v1) == signed["beaconParentRoot"], proven=slot_hex(v1))
    pr = rpcu.call(rpc1, "eth_getProof", [HISTORY, [slot_hex((N - 1) % RING)], tag]); save(f"proof-2935-{N}.json", pr)
    a = prove_account(root, HISTORY, pr)
    v = prove_slot(a["storageRoot"], slot_hex((N - 1) % RING), pr["storageProof"][0])
    check("EIP-2935 ring: proven word for block N-1 equals the signed parent hash", slot_hex(v) == signed["executionParentHash"], proven=slot_hex(v))

    # 3. receipts of the signed block
    recs = rpcu.call(rpc1, "eth_getBlockReceipts", [tag]); out["receiptsSha256"] = save(f"receipts-{N}.json", recs)
    rr = receipts_root(recs)
    check("receipts trie recomputed from the receipts equals the signed receipts root", "0x" + rr.hex() == signed["executionReceiptsRoot"],
          receipts=len(recs), logs=sum(len(r["logs"]) for r in recs))
    bad = copy.deepcopy(recs); planted = caught = 0
    for i in (0, len(bad) // 2, len(bad) - 1):
        for mut in ("status", "gas", "logdata", "logtopic"):
            b = copy.deepcopy(recs); r = b[i]
            if mut == "status": r["status"] = "0x0" if int(r["status"], 16) else "0x1"
            elif mut == "gas": r["cumulativeGasUsed"] = hex(int(r["cumulativeGasUsed"], 16) + 1)
            elif not r["logs"]: continue
            elif mut == "logdata": r["logs"][-1]["data"] = r["logs"][-1]["data"] + "00"
            else:
                t = r["logs"][-1]["topics"]
                if not t: continue
                t[0] = t[0][:-1] + ("0" if t[0][-1] != "0" else "1")
            planted += 1; caught += receipts_root(b) != rr
    out["receiptFaults"] = {"planted": planted, "caught": caught}
    check("planted receipt faults change the receipts root", planted == caught and planted > 0, planted=planted, caught=caught)

    # 4. the PoolManager: account, code, slots
    swaps = {}
    for r in recs:
        for l in r["logs"]:
            if l["address"].lower() == PM and len(l["topics"]) > 1: swaps.setdefault(l["topics"][1], []).append(l)
    pools = [p for p, ls in swaps.items() if ls[-1]["topics"][0] == SWAP_TOPIC]
    out["poolsWhoseLastPoolManagerLogInBlockIsSwap"] = pools
    slots = {"0 owner": 0, "1 protocolFeesAccrued (mapping base)": 1, "2 protocolFeeController": 2,
             "protocolFeesAccrued[native]": int.from_bytes(keccak(bytes(32) + (1).to_bytes(32, "big")), "big")}
    for p in pools:
        base = int.from_bytes(keccak(hx(p) + (6).to_bytes(32, "big")), "big")
        for i, nm in enumerate(("slot0", "feeGrowthGlobal0X128", "feeGrowthGlobal1X128", "liquidity")): slots[f"pool {p} {nm}"] = base + i
    names = list(slots); sl = [slot_hex(slots[n]) for n in names]
    pr = rpcu.call(rpc1, "eth_getProof", [PM, sl, tag]); out["pmProofSha256"] = save(f"proof-pm-{N}.json", pr)
    acct = prove_account(root, PM, pr)
    check("PoolManager account proven under the signed state root", acct is not None)
    code = hx(rpcu.call(rpc1, "eth_getCode", [PM, tag])); open(os.path.join(rawd, f"code-pm-{N}.bin"), "wb").write(code)
    check("keccak of the code equals the proven code hash", keccak(code) == acct["codeHash"], codeBytes=len(code), codeSha256=hashlib.sha256(code).hexdigest())
    out["account"] = {"nonce": acct["nonce"], "balanceWei": str(acct["balance"]), "storageRoot": "0x" + acct["storageRoot"].hex(), "codeHash": "0x" + acct["codeHash"].hex(),
                      "codeBytes": len(code)}
    build = json.load(open(os.path.join(HERE, "../../../../build/PoolManager.json")))
    brt = bytearray(hx(build["runtime"] if isinstance(build["runtime"], str) else build["runtime"]["object"])); dep = bytearray(code)
    imm = [(r["start"], r["length"]) for refs in build["immutableReferences"].values() for r in refs]
    immvals = set()
    for s, l in imm:
        immvals.add(bytes(dep[s:s + l]).hex()); brt[s:s + l] = bytes(l); dep[s:s + l] = bytes(l)
    check("code equals this checkout's build outside the immutable ranges", bytes(brt) == bytes(dep), immutableRanges=len(imm), immutableValues=sorted(immvals),
          maskedSha256=hashlib.sha256(bytes(dep)).hexdigest())
    check("the immutable is the PoolManager's own address (NoDelegateCall)", immvals == {(bytes(12) + hx(PM)).hex()})
    vals = {}
    for n, s, sp in zip(names, sl, pr["storageProof"]): vals[n] = prove_slot(acct["storageRoot"], s, sp)
    out["slots"] = {n: {"slot": s, "proven": slot_hex(vals[n])} for n, s in zip(names, sl)}
    direct = rpcu.batch(rpc1, [("eth_getStorageAt", [PM, s, tag]) for s in sl])
    check("proven words equal eth_getStorageAt", all(int(d, 16) == vals[n] for n, d in zip(names, direct)), slots=len(sl))
    if rpc2:
        try:
            pr2 = rpcu.call(rpc2, "eth_getProof", [PM, sl, tag]); save(f"proof-pm-{N}-second.json", pr2)
            a2 = prove_account(root, PM, pr2)
            same = a2 == acct and all(prove_slot(a2["storageRoot"], s, sp) == vals[n] for n, s, sp in zip(names, sl, pr2["storageProof"]))
            check("second operator's proof gives the same account and words under the signed root", same)
        except Exception as e: out["secondProofError"] = str(e)[:200]
    out["owner"] = "0x" + format(vals["0 owner"], "040x"); out["protocolFeeController"] = "0x" + format(vals["2 protocolFeeController"], "040x")
    check("slot 1 (mapping base) is zero", vals["1 protocolFeesAccrued (mapping base)"] == 0)

    # 5. pool words against the Swap logs that sit under the signed receipts root
    out["pools"] = []
    for p in pools:
        d = hx(swaps[p][-1]["data"]); w = [int.from_bytes(d[i:i + 32], "big") for i in range(0, 192, 32)]
        s0 = vals[f"pool {p} slot0"]; liq = vals[f"pool {p} liquidity"]
        tick = (s0 >> 160) & 0xffffff; tick -= (1 << 24) if tick >> 23 else 0
        ltick = w[4] & 0xffffff; ltick -= (1 << 24) if ltick >> 23 else 0
        row = {"pool": p, "swapsInBlock": sum(1 for l in swaps[p] if l["topics"][0] == SWAP_TOPIC), "lastSwapLogIndex": int(swaps[p][-1]["logIndex"], 16),
               "slot0SqrtPriceX96": str(s0 & ((1 << 160) - 1)), "logSqrtPriceX96": str(w[2]), "slot0Tick": tick, "logTick": ltick,
               "liquidityWord": str(liq), "logLiquidity": str(w[3]), "protocolFee": (s0 >> 184) & 0xffffff, "lpFee": (s0 >> 208) & 0xffffff,
               "feeGrowthGlobal0X128": str(vals[f"pool {p} feeGrowthGlobal0X128"]), "feeGrowthGlobal1X128": str(vals[f"pool {p} feeGrowthGlobal1X128"])}
        row["equal"] = (s0 & ((1 << 160) - 1)) == w[2] and tick == ltick and liq == w[3]; out["pools"].append(row)
        check(f"pool {p[:12]}: proven sqrtPriceX96, tick and liquidity equal the block's last Swap log", row["equal"], tick=tick, liquidity=str(liq))

    # 6. planted faults on the proofs
    planted = caught = 0; misses = []
    def attempt(label, fn, genuine):
        nonlocal planted, caught
        planted += 1
        try: r = fn()
        except Exception: caught += 1; return
        if r != genuine: caught += 1
        else: misses.append(label)
    ap = pr["accountProof"]
    for i in range(len(ap)):
        for pos in (3, len(hx(ap[i])) // 2, len(hx(ap[i])) - 1):
            def f(i=i, pos=pos):
                q = copy.deepcopy(pr); b = bytearray(hx(q["accountProof"][i])); b[pos] ^= 1; q["accountProof"][i] = "0x" + bytes(b).hex()
                return prove_account(root, PM, q)
            attempt(f"account node {i} byte {pos}", f, acct)
    badroot = bytearray(root); badroot[5] ^= 1
    attempt("state root one bit", lambda: prove_account(bytes(badroot), PM, pr), acct)
    attempt("account proof without its last node", lambda: prove_account(root, PM, {"accountProof": ap[:-1]}), acct)
    attempt("account proof for another address", lambda: prove_account(root, PM[:-1] + "1", pr), acct)
    attempt("account proof with two nodes swapped", lambda: prove_account(root, PM, {"accountProof": [ap[1], ap[0]] + ap[2:]}), acct)
    for n, s, sp in zip(names, sl, pr["storageProof"]):
        if vals[n] == 0: continue
        for i in range(len(sp["proof"])):
            for pos in (3, len(hx(sp["proof"][i])) // 2, len(hx(sp["proof"][i])) - 1):
                def f(i=i, pos=pos, sp=sp, s=s):
                    q = copy.deepcopy(sp); b = bytearray(hx(q["proof"][i])); b[pos] ^= 1; q["proof"][i] = "0x" + bytes(b).hex()
                    return prove_slot(acct["storageRoot"], s, q)
                attempt(f"{n} node {i} byte {pos}", f, vals[n])
        attempt(f"{n} proof used for the next slot", lambda s=s, sp=sp: prove_slot(acct["storageRoot"], slot_hex(int(s, 16) + 1), sp), vals[n])
        attempt(f"{n} proof without its last node", lambda s=s, sp=sp: prove_slot(acct["storageRoot"], s, {"proof": sp["proof"][:-1]}), vals[n])
    out["proofFaults"] = {"planted": planted, "caught": caught, "missed": misses}
    check("planted proof faults are rejected or change the value", planted == caught, planted=planted, caught=caught)

    for u in out["endpoints"]: out["endpoints"][u]["after"] = rpcu.call(u, "web3_clientVersion", [])
    json.dump(out, open(outp, "w"), indent=1)
    print("ok", out["ok"], "owner", out["owner"], "controller", out["protocolFeeController"], json.dumps(out["account"]))
    sys.exit(0 if out["ok"] else 1)

if __name__ == "__main__": main()
