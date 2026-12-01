"""Second verification of a tie file with code that shares nothing with lib.py, anchor.py or evm.py: keccak and RLP come from
a keccak and an RLP writer written for this file and checked against foundry's cast (every proof node, and every 25th header), RLP decoding by cast; the proof walk and the header encoding are written again here, headers are refetched from the chain's
second provider. Then faults are planted in the inputs and the verifier is rerun; it reports how many it caught.
Usage: verify2.py <tie.json> <out.json>"""
import sys, json, subprocess, copy, urllib.request, ssl, time
def cast(*a):
    r = subprocess.run(["cast"] + list(a), capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr[:200])
    return r.stdout.strip()
# keccak-f[1600] written for this file from FIPS 202 (rate 1088, padding 0x01), no code shared with tools/opdiff/evm.py
RC_ = []; _r = 1
for _i in range(24):
    c = 0
    for _j in range(7):
        _r = ((_r << 1) ^ ((_r >> 7) * 0x71)) % 256
        if _r & 2: c ^= 1 << ((1 << _j) - 1)
    RC_.append(c)
ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
M64 = (1 << 64) - 1
def _f(A):
    for rnd in range(24):
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ (((C[(x + 1) % 5] << 1) | (C[(x + 1) % 5] >> 63)) & M64) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                r = ROT[x][y]; v = A[x][y]; B[y][(2 * x + 3 * y) % 5] = ((v << r) | (v >> (64 - r))) & M64 if r else v
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y] & M64) for y in range(5)] for x in range(5)]
        A[0][0] ^= RC_[rnd]
    return A
def keccak2(data):
    data = bytearray(data); data.append(1)
    while len(data) % 136: data.append(0)
    data[-1] |= 0x80; A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(data), 136):
        for i in range(17):
            A[i % 5][i // 5] ^= int.from_bytes(data[off + 8 * i:off + 8 * i + 8], "little")
        A = _f(A)
    return b"".join(A[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
def rlp2(x):
    """RLP writer, second writing. x: hex string item or list."""
    if isinstance(x, list):
        body = b"".join(rlp2(i) for i in x); n = len(body)
        return (bytes([0xc0 + n]) if n <= 55 else bytes([0xf7 + (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8, "big")) + body
    b = bytes.fromhex(x[2:]); n = len(b)
    if n == 1 and b[0] <= 0x7f: return b
    return (bytes([0x80 + n]) if n <= 55 else bytes([0xb7 + (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8, "big")) + b
KC = {}; RC = {}; TC = {}; CASTCHK = {"keccak": 0, "rlp": 0}
def K(hexs, force=False):
    if hexs not in KC:
        KC[hexs] = "0x" + keccak2(bytes.fromhex(hexs[2:])).hex()
        if force or len(KC) % 25 == 1:
            assert cast("keccak", hexs) == KC[hexs], "keccak2 differs from cast"; CASTCHK["keccak"] += 1
    return KC[hexs]
def unrlp(hexs):
    if hexs not in RC: RC[hexs] = json.loads(cast("from-rlp", hexs))
    return RC[hexs]
def torlp(items):
    k = json.dumps(items)
    if k not in TC:
        TC[k] = "0x" + rlp2(items).hex()
        if len(TC) % 25 == 1:
            assert cast("to-rlp", k) == TC[k], "rlp2 differs from cast"; CASTCHK["rlp"] += 1
    return TC[k]
def get(url, method, params):
    for t in range(8):
        try:
            req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
            d = json.load(urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()))
            if d.get("result") is not None: return d["result"]
        except Exception as e: pass
        time.sleep(1 + t)
    raise RuntimeError("rpc " + method)
def qty(x):
    v = int(x, 16); return "0x" if v == 0 else "0x" + (lambda s: s if len(s) % 2 == 0 else "0" + s)(format(v, "x"))
def hhash(hd):
    f = [hd["parentHash"], hd["sha3Uncles"], hd["miner"], hd["stateRoot"], hd["transactionsRoot"], hd["receiptsRoot"], hd["logsBloom"], qty(hd["difficulty"]), qty(hd["number"]),
         qty(hd["gasLimit"]), qty(hd["gasUsed"]), qty(hd["timestamp"]), hd["extraData"], hd["mixHash"], hd["nonce"]]
    for k, isq in (("baseFeePerGas", 1), ("withdrawalsRoot", 0), ("blobGasUsed", 1), ("excessBlobGas", 1), ("parentBeaconBlockRoot", 0), ("requestsHash", 0)):
        if hd.get(k) is not None: f.append(qty(hd[k]) if isq else hd[k])
    return K(torlp(f))
def walk(root, keyhex, proof):
    """Merkle Patricia proof walk, second writing: nibble string as hex text, nodes decoded by cast."""
    path = K(keyhex)[2:]; want = root.lower(); i = 0
    for n in proof:
        if K(n, True) != want: raise ValueError("node hash")
        items = unrlp(n)
        if len(items) == 17:
            if i == len(path): return items[16]
            ref = items[int(path[i], 16)]; i += 1
            if ref == "0x": return None
            want = ref.lower()
        elif len(items) == 2:
            enc = items[0][2:]; flag = int(enc[0], 16); seg = enc[1:] if flag & 1 else enc[2:]
            if path[i:i + len(seg)] != seg: return None
            i += len(seg)
            if flag & 2:
                if i != len(path): raise ValueError("short leaf")
                return items[1]
            want = items[1].lower()
        else: raise ValueError("node shape")
    raise ValueError("proof ends early")
def val(x): return 0 if x is None else int(unrlp(x) if x.startswith("0x") and len(x) > 4 and int(x[2:4], 16) >= 0x80 else x, 16) if x != "0x" else 0
def storage(pr, stateRoot, addr):
    acct = walk(stateRoot, addr, pr["accountProof"])
    if acct is None: raise ValueError("no account")
    f = unrlp(acct); out = {}
    for sp in pr["storageProof"]:
        key = "0x" + format(int(sp["key"], 16), "064x"); v = walk(f[2], key, sp["proof"])
        out[int(key, 16)] = 0 if v is None else int(unrlp(v), 16) if int(v[2:4], 16) >= 0x80 else int(v, 16)
    return f[2], out
MP = "0x4200000000000000000000000000000000000016"
def verify(T, H):
    """T: tie record (possibly with planted faults). H: headers {n: header} refetched from the second provider. Returns list of failed checks."""
    bad = []; g = T["game"]; gb = T["gameBlock"]; sw = T["swap"]; cid = T["chainId"]
    hG = H[gb["l2Block"]]
    if hhash(hG) != hG["hash"] or hG["hash"] != gb["hash"]: bad.append("game block header hash")
    sr, _ = storage(T["_mpProof"], hG["stateRoot"], MP)
    if sr != hG["withdrawalsRoot"]: bad.append("message passer storage root")
    oroot = K("0x" + "00" * 32 + hG["stateRoot"][2:] + sr[2:] + hG["hash"][2:])
    if g.get("superTimestamp") is not None:
        pre = "0x01" + format(g["superTimestamp"], "016x") + format(cid, "064x") + oroot[2:]
        if K(pre) != g["rootClaim()"] or gb["superPreimage"] != pre: bad.append("super root claim")
    elif oroot != g["rootClaim()"]: bad.append("output root claim")
    # header walk
    want = hG["parentHash"]; n = gb["l2Block"] - 1; lo = sw["block"] - 1
    while n >= lo:
        hd = H[n]
        if hhash(hd) != want or int(hd["number"], 16) != n: bad.append("header chain at %d" % n); break
        want = hd["parentHash"]; n -= 1
    hb, ha = H[sw["block"] - 1], H[sw["block"]]
    base = int(sw["slots"]["base"], 16); pm = T["poolManager"]
    try:
        _, b = storage(sw["proofs"]["before"], hb["stateRoot"], pm); _, a = storage(sw["proofs"]["after"], ha["stateRoot"], pm); _, bm = storage(sw["proofs"]["bitmap"], hb["stateRoot"], pm)
    except ValueError as e:
        bad.append("storage proof: " + str(e)); return bad
    def s0(w): return w & ((1 << 160) - 1), ((w >> 160) & 0xffffff) - ((1 << 24) if (w >> 183) & 1 else 0), (w >> 184) & 0xffffff, (w >> 208) & 0xffffff
    pb, pa = s0(b[base]), s0(a[base]); be, af = sw["before"], sw["after"]
    if (pb[0], pb[1], pb[2], pb[3], b[base + 3], b[base + 1], b[base + 2]) != (be["sqrtP"], be["tick"], be["pf"], be["lpFee"], be["L"], be["feeGrowth0"], be["feeGrowth1"]): bad.append("proven words before")
    if (pa[0], pa[1], a[base + 3], a[base + 1], a[base + 2]) != (af["sqrtP"], af["tick"], af["L"], af["feeGrowth0"], af["feeGrowth1"]): bad.append("proven words after")
    if list(bm.values())[0] != int(sw["bitmap"]["word"], 16): bad.append("bitmap word")
    # pool key -> id and slot derivation
    if K(sw["key"]["raw"]) != sw["poolId"] or int(K(sw["poolId"] + format(6, "064x")), 16) != base: bad.append("pool id or slot")
    # third writing of the single step arithmetic (exact input only, both directions), plain integers
    lg = sw["log"]; z = sw["zeroForOne"]; L = be["L"]; P = be["sqrtP"]; fee = lg["fee"]
    if sw["mode"] == "exact input":
        ain_total = -(lg["amount0"] if z else lg["amount1"]); less = ain_total * (10 ** 6 - fee) // 10 ** 6; n1 = L << 96
        if z:
            prod = less * P
            nxt = -((-n1 * P) // (n1 + prod)) if prod < 2 ** 256 and n1 + prod < 2 ** 256 else -((-n1) // (n1 // P + less))
            out_ = L * (P - nxt) // (1 << 96)
        else:
            nxt = P + (less << 96) // L; out_ = ((n1 * (nxt - P)) // nxt) // P
        f = ain_total - less; pf = (be["pf"] & 0xfff) if z else (be["pf"] >> 12)
        if pf: f -= f if fee == pf else ain_total * pf // 10 ** 6
        fg = ((be["feeGrowth0"] if z else be["feeGrowth1"]) + f * (1 << 128) // L) % (1 << 256)
        if nxt != lg["sqrtP"] or nxt != af["sqrtP"]: bad.append("price after")
        if out_ != (lg["amount1"] if z else lg["amount0"]): bad.append("amount out")
        if fg != (af["feeGrowth0"] if z else af["feeGrowth1"]): bad.append("fee growth")
        if af["L"] != L or lg["L"] != L: bad.append("liquidity")
        if (af["feeGrowth1"] if z else af["feeGrowth0"]) != (be["feeGrowth1"] if z else be["feeGrowth0"]): bad.append("other fee growth")
        if af["tick"] != lg["tick"]: bad.append("tick")
    else: bad.append("mode not covered by the third writing")
    return bad
import os
T = json.load(open(sys.argv[1])); L2B = os.environ.get("HDRURL") or T["l2"]["second"]; L2A = T["l2"]["endpoint"]; G = T["gameBlock"]["l2Block"]; lo = T["swap"]["block"] - 1
nums = list(range(lo, G + 1)); H = {}; SAMPLE = False
if SAMPLE:
    import random; rnd = random.Random(41); nums = sorted(set(nums[:150] + nums[-150:] + rnd.sample(nums, 300)))
for k in range(0, len(nums), 100):
    body = [{"jsonrpc": "2.0", "id": i, "method": "eth_getBlockByNumber", "params": [hex(n), False]} for i, n in enumerate(nums[k:k + 100])]
    for t in range(8):
        try:
            req = urllib.request.Request(L2B, json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
            d = json.load(urllib.request.urlopen(req, timeout=90, context=ssl.create_default_context()))
            if isinstance(d, list) and all(x.get("result") for x in d) and len(d) == len(body):
                for x in d: H[int(x["result"]["number"], 16)] = x["result"]
                break
        except Exception as e: pass
        time.sleep(1 + t)
    else:
        for n in nums[k:k + 100]: H[n] = get(L2B, "eth_getBlockByNumber", [hex(n), False])
T["_mpProof"] = get(L2A, "eth_getProof", [MP, [], hex(G)])
if SAMPLE:
    # sampled walk: check every sampled header hash and every link between adjacent sampled numbers
    okh = all(hhash(H[n]) == H[n]["hash"] for n in nums); okl = all(H[n]["parentHash"] == H[n - 1]["hash"] for n in nums if n - 1 in H)
    full = dict(H)
    def verify_s(T_, H_):
        T2 = copy.deepcopy(T_); sw = T2["swap"]; gb = T2["gameBlock"]
        # collapse the walk to the two ends for the sampled case; link checks are reported separately
        Hs = {gb["l2Block"]: H_[gb["l2Block"]], sw["block"]: H_[sw["block"]], sw["block"] - 1: H_[sw["block"] - 1]}
        Hs[gb["l2Block"]] = dict(Hs[gb["l2Block"]]); bad = []
        r = verify(T2, {**{n: H_[n] for n in H_}, **Hs}) if False else None
        return r
base = verify(T, H) if not SAMPLE else None
if SAMPLE:
    # verify with a walk only over the last 150 headers below the game block and the first 150 above the swap; the middle is covered by the sampled links
    T_low = copy.deepcopy(T)
    def verify_sampled(T_, H_):
        bad = []
        save = T_["swap"]["block"]
        # top segment: game block down 149 headers
        Ttop = copy.deepcopy(T_); Ttop["swap"]["block"] = G - 148
        b1 = [x for x in verify(Ttop, H_) if x.startswith("game") or x.startswith("message") or x.startswith("super") or x.startswith("output") or x.startswith("header chain")]
        Tbot = copy.deepcopy(T_); Tbot["gameBlock"] = dict(T_["gameBlock"]); 
        # bottom segment: the swap headers and the proofs
        hb, ha = H_[save - 1], H_[save]
        if hhash(hb) != hb["hash"] or hhash(ha) != ha["hash"] or ha["parentHash"] != hb["hash"]: bad.append("header chain at swap")
        Hb = dict(H_); Tb = copy.deepcopy(T_); Tb["gameBlock"]["l2Block"] = save; Hb[save] = dict(ha)
        b2 = [x for x in verify(Tb, Hb) if not (x.startswith("game") or x.startswith("message") or x.startswith("super") or x.startswith("output"))]
        return b1 + bad + b2
    base = verify_sampled(T, H)
    if not (okh and okl): base.append("sampled header hashes or links")
V = (lambda T_, H_: verify_sampled(T_, H_)) if SAMPLE else verify
# planted faults
def flip(hexs, pos=-1):
    b = bytearray.fromhex(hexs[2:]); b[pos] ^= 1; return "0x" + b.hex()
faults = []
def plant(name, fn):
    T2 = copy.deepcopy(T); H2 = copy.deepcopy(H); fn(T2, H2)
    try: r = V(T2, H2)
    except Exception as e: r = ["exception " + str(e)[:60]]
    faults.append({"fault": name, "caught": bool(r), "by": r[:3]})
sb = T["swap"]["block"]
plant("state root of the game block header changed by one bit", lambda t, h: h[G].__setitem__("stateRoot", flip(h[G]["stateRoot"])))
plant("withdrawalsRoot of the game block header changed by one bit", lambda t, h: h[G].__setitem__("withdrawalsRoot", flip(h[G]["withdrawalsRoot"])))
plant("root claim on Ethereum changed by one bit", lambda t, h: t["game"].__setitem__("rootClaim()", flip(t["game"]["rootClaim()"])))
plant("state root of the block before the swap changed by one bit", lambda t, h: h[sb - 1].__setitem__("stateRoot", flip(h[sb - 1]["stateRoot"])))
plant("gasUsed of the swap block header changed by one", lambda t, h: h[sb].__setitem__("gasUsed", hex(int(h[sb]["gasUsed"], 16) + 1)))
plant("last account proof node after the swap changed by one bit", lambda t, h: t["swap"]["proofs"]["after"]["accountProof"].__setitem__(-1, flip(t["swap"]["proofs"]["after"]["accountProof"][-1])))
plant("slot0 leaf after the swap changed by one bit (price)", lambda t, h: t["swap"]["proofs"]["after"]["storageProof"][0]["proof"].__setitem__(-1, flip(t["swap"]["proofs"]["after"]["storageProof"][0]["proof"][-1])))
plant("fee growth leaf before the swap changed by one bit", lambda t, h: t["swap"]["proofs"]["before"]["storageProof"][1 if T["swap"]["zeroForOne"] else 2]["proof"].__setitem__(-1, flip(t["swap"]["proofs"]["before"]["storageProof"][1 if T["swap"]["zeroForOne"] else 2]["proof"][-1])))
plant("recorded liquidity before the swap raised by one", lambda t, h: t["swap"]["before"].__setitem__("L", t["swap"]["before"]["L"] + 1))
plant("logged output amount lowered by one unit", lambda t, h: t["swap"]["log"].__setitem__("amount1" if T["swap"]["zeroForOne"] else "amount0", t["swap"]["log"]["amount1" if T["swap"]["zeroForOne"] else "amount0"] - 1))
plant("logged input amount raised by one unit", lambda t, h: t["swap"]["log"].__setitem__("amount0" if T["swap"]["zeroForOne"] else "amount1", t["swap"]["log"]["amount0" if T["swap"]["zeroForOne"] else "amount1"] - 1))
plant("logged fee raised by one pip", lambda t, h: t["swap"]["log"].__setitem__("fee", t["swap"]["log"]["fee"] + 1))
plant("recorded fee growth after raised by one", lambda t, h: t["swap"]["after"].__setitem__("feeGrowth0" if T["swap"]["zeroForOne"] else "feeGrowth1", t["swap"]["after"]["feeGrowth0" if T["swap"]["zeroForOne"] else "feeGrowth1"] + 1))
plant("pool key tick spacing changed", lambda t, h: t["swap"]["key"].__setitem__("raw", t["swap"]["key"]["raw"][:-80] + format(int(t["swap"]["key"]["raw"][-80:-64], 16) ^ 1, "016x") + t["swap"]["key"]["raw"][-64:]))
if not SAMPLE and G - 1 > sb:
    mid = (G + sb) // 2
    plant("a header in the middle of the walk replaced by its parent", lambda t, h: h.__setitem__(mid, h[mid - 1]))
plant("logged tick changed by one", lambda t, h: t["swap"]["log"].__setitem__("tick", t["swap"]["log"]["tick"] + 1))
out = {"tie": sys.argv[1], "chainId": T["chainId"], "headersFrom": L2B, "headersChecked": len(H), "walkSampled": SAMPLE, "keccakCalls": len(KC), "checkedAgainstCast": CASTCHK, "failedChecks": base, "ok": not base,
       "faultsPlanted": len(faults), "faultsCaught": sum(f["caught"] for f in faults), "faults": faults}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(T["chainId"], "second verification:", "OK" if not base else base, "| faults caught", out["faultsCaught"], "of", out["faultsPlanted"], [f["fault"] for f in faults if not f["caught"]])
