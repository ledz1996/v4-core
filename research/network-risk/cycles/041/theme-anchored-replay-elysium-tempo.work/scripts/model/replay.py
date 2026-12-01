"""Replication driver: for a range (pre, post] of blocks, model every successful call into the PoolManager
from the source text (model.py), starting from words proven under the root that commits to `pre`, and
compare every word the model writes with the word proven under the root that commits to `post`.

usage: replay.py <chain> <post block | 'live'> [--pre N] [--count K] [--tag T]
"""
import json, os, sys, time, hashlib
from vlib import rpc, keccak, hx, account_from_proof, storage_from_proof, ProofError
import model as m

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = {
    137: dict(pm="0x67366782805870060151383f4bbff9dab53e5cd6",
              proof=["https://api.zan.top/polygon-mainnet", "https://polygon-bor-rpc.publicnode.com"],
              header=["https://api.zan.top/polygon-mainnet", "https://polygon.gateway.tenderly.co", "https://polygon-bor-rpc.publicnode.com"],
              trace=["https://polygon.drpc.org"], settled=False,
              logs=["https://polygon.gateway.tenderly.co", "https://polygon-bor-rpc.publicnode.com", "https://polygon.drpc.org"]),
    56: dict(pm="0x28e2ea090877bf75740558f6bfb36a5ffee9e9df",
             proof=["https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3", "https://public-bsc.nownodes.io"],
             header=["https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3", "https://bsc.blockrazor.xyz", "https://bsc-dataseed1.bnbchain.org"],
             trace=["https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3", "https://public-bsc.nownodes.io"], settled=False),
    4217: dict(pm="0x33620f62c5b9b2086dd6b62f4a297a9f30347029",
               proof=["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"],
               header=["https://rpc.mainnet.tempo.xyz", "https://tempo-mainnet.drpc.org", "https://rpc.tempo.xyz"],
               trace=["https://rpc.mainnet.tempo.xyz", "https://rpc.tempo.xyz"], settled=False),
    43114: dict(pm="0x06380c0e0912312b5150364b9dc4542ba0dbbc85",
                proof=["https://avalanche.api.onfinality.io/public/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com", "https://avalanche.drpc.org"],
                header=["https://api.avax.network/ext/bc/C/rpc", "https://avalanche-c-chain-rpc.publicnode.com", "https://avalanche.api.onfinality.io/public/ext/bc/C/rpc"],
                trace=["https://avax.api.pocket.network"], settled=True),
}


def sel(sig): return keccak(sig.encode())[:4].hex()


KEY = "(address,address,uint24,int24,address)"
S = {
    sel(f"swap({KEY},(bool,int256,uint160),bytes)"): "swap",
    sel(f"modifyLiquidity({KEY},(int24,int24,int256,bytes32),bytes)"): "modifyLiquidity",
    sel(f"donate({KEY},uint256,uint256,bytes)"): "donate",
    sel(f"initialize({KEY},uint160)"): "initialize",
    sel("mint(address,uint256,uint256)"): "mint",
    sel("burn(address,uint256,uint256)"): "burn",
    sel("transfer(address,uint256,uint256)"): "transfer",
    sel("transferFrom(address,address,uint256,uint256)"): "transferFrom",
    sel("approve(address,uint256,uint256)"): "approve",
    sel("setOperator(address,bool)"): "setOperator",
    sel(f"setProtocolFee({KEY},uint24)"): "setProtocolFee",
    sel("collectProtocolFees(address,address,uint256)"): "collectProtocolFees",
    sel(f"updateDynamicLPFee({KEY},uint24)"): "updateDynamicLPFee",
    sel("setProtocolFeeController(address)"): "setProtocolFeeController",
    sel("transferOwnership(address)"): "transferOwnership",
}
NOSTORE = {sel(x): x.split("(")[0] for x in [
    "unlock(bytes)", "take(address,address,uint256)", "settle()", "settleFor(address)", "sync(address)",
    "clear(address,uint256)", "extsload(bytes32)", "extsload(bytes32,uint256)", "extsload(bytes32[])",
    "exttload(bytes32)", "exttload(bytes32[])", "balanceOf(address,uint256)", "allowance(address,address,uint256)",
    "isOperator(address,address)", "owner()", "protocolFeeController()", "protocolFeesAccrued(address)",
    "supportsInterface(bytes4)"]}
T_SWAP = "0x" + keccak(b"Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex()
T_MOD = "0x" + keccak(b"ModifyLiquidity(bytes32,address,int24,int24,int256,bytes32)").hex()


def words(data: bytes): return [int.from_bytes(data[i:i + 32], "big") for i in range(0, len(data) - len(data) % 32, 32)]
def sgn(x, bits=256): return x - (1 << bits) if x >> (bits - 1) else x


def walk(fr, pm, out, tx):
    if fr.get("error"): return
    if fr.get("to", "").lower() == pm and fr.get("type") == "CALL":
        out.append(dict(tx=tx, frm=int(fr["from"], 16), input=fr.get("input", "0x"), output=fr.get("output", "0x")))
    for c in fr.get("calls", []) or []:
        walk(c, pm, out, tx)


class Range:
    def __init__(self, chain, pre, post, tag, rawdir):
        self.c = CFG[chain]; self.chain = chain; self.pre = pre; self.post = post; self.tag = tag
        self.raw = rawdir; os.makedirs(rawdir, exist_ok=True)
        self.rep = dict(chain=chain, pre=pre, post=post, tag=tag, endpoints={}, notes=[])

    def save(self, name, obj):
        p = os.path.join(self.raw, name)
        with open(p, "w") as f: json.dump(obj, f, separators=(",", ":"))
        return p

    def first(self, urls, method, params, **kw):
        err = None
        for uu in urls:
            try:
                return uu, rpc(uu, method, params, **kw)
            except Exception as e:
                err = e
        raise RuntimeError(f"all endpoints failed for {method}: {err}")

    # ---- which header commits to the state after block n
    def committing_header(self, n):
        """returns (header json, url). For Avalanche since the settledHeight field exists: the first header
        whose settledHeight equals n. Elsewhere: header n itself."""
        if not self.c["settled"]:
            uu, h = self.first(self.c["header"], "eth_getBlockByNumber", [hex(n), False])
            return h, uu
        for k in range(n + 1, n + 60):
            uu, h = self.first(self.c["header"], "eth_getBlockByNumber", [hex(k), False])
            if h is None: break
            sh = int(h["settledHeight"], 16)
            if sh == n: return h, uu
            if sh > n: break
        return None, None

    def second_header(self, h, first_url):
        """same block number from other providers; returns list of (url, same hash, same stateRoot)"""
        out = []
        for uu in self.c["header"]:
            if uu == first_url: continue
            try:
                h2 = rpc(uu, "eth_getBlockByNumber", [h["number"], False], retries=1)
                out.append((uu, h2 is not None and h2["hash"] == h["hash"], h2 is not None and h2["stateRoot"] == h["stateRoot"]))
            except Exception as e:
                out.append((uu, None, str(e)[:60]))
        return out

    def proofs(self, slots, n, root):
        last = None
        for uu in self.c["proof"]:
            try:
                # Avalanche's state database clears bit 248 of every contract storage key before it reaches the
                # trie (the other half of the key space holds multi-coin balances), so the trie path of slot k
                # is keccak(k with bit 248 cleared). The proof is requested and walked for that key.
                nk = [(s & ~(1 << 248)) if self.c.get("settled") else s for s in slots]
                if len(set(nk)) != len(nk): raise ProofError("two modelled slots share one normalised key")
                res = rpc(uu, "eth_getProof", [self.c["pm"], ["0x%064x" % s for s in nk], hex(n)], timeout=40)
                acct = account_from_proof(hx(root), hx(self.c["pm"]), res["accountProof"])
                if acct is None: raise ProofError("account absent")
                vals = {}
                for s_, k_, ent in zip(slots, nk, res["storageProof"]):
                    if int(ent["key"], 16) != k_: raise ProofError("order")
                    vals[s_] = storage_from_proof(acct["storageRoot"], k_, ent["proof"])
                    if int(ent["value"], 16) != vals[s_]: self.rep.setdefault("valueFieldDiffers", []).append((uu, n, hex(s_)))
                return uu, acct, vals, res
            except Exception as e:
                last = e
        raise RuntimeError(f"no verified proof at {n}: {last}")

    def run(self):
        c = self.c; pm = c["pm"]; rep = self.rep
        t0 = time.time()
        # 1. logs of the PoolManager in (pre, post]
        lu, logs = self.first(c.get("logs", c["proof"] + c["header"]), "eth_getLogs", [{"address": pm, "fromBlock": hex(self.pre + 1), "toBlock": hex(self.post)}])
        self.save("logs.json", logs); rep["endpoints"]["logs"] = lu
        txs = []
        for lg in logs:
            if lg["transactionHash"] not in txs: txs.append(lg["transactionHash"])
        if getattr(self, "txs_override", None) is not None: txs = list(self.txs_override)
        rep["pmLogs"] = len(logs); rep["pmTxs"] = len(txs)
        # 2. call trees
        calls = []
        traces = {}
        for tx in txs:
            tu, tr = self.first(c["trace"], "debug_traceTransaction", [tx, {"tracer": "callTracer"}], timeout=40)
            traces[tx] = tr; rep["endpoints"]["trace"] = tu
            walk(tr, pm, calls, tx)
        self.save("traces.json", traces)
        # 3. decode into operations
        ops = []; tainted_pools = set(); tainted_fee = set(); unknown = []
        for cl in calls:
            data = hx(cl["input"]); s4 = data[:4].hex(); w = words(data[4:])
            if s4 in NOSTORE: continue
            if s4 not in S:
                unknown.append((cl["tx"], s4)); continue
            name = S[s4]
            op = dict(name=name, tx=cl["tx"], frm=cl["frm"], w=w, out=cl["output"])
            if name in ("swap", "modifyLiquidity", "donate", "initialize", "setProtocolFee", "updateDynamicLPFee"):
                c0, c1, fee, sp, hooks = w[0], w[1], w[2], sgn(w[3]), w[4]
                op["pid"] = m.pool_id(c0, c1, fee, sp, hooks); op["key"] = (c0, c1, fee, sp, hooks)
                if hooks != 0 or name == "updateDynamicLPFee":
                    tainted_pools.add(op["pid"])
                    if name == "swap": tainted_fee.add(c0 if w[5] else c1)
                    op["skip"] = "pool has a hook"
            ops.append(op)
        rep["calls"] = len(calls); rep["unknownSelectors"] = unknown
        if unknown: rep["notes"].append("calls with a selector the model does not know; their storage effect is not modelled")

        def execute(st):
            ev = []
            for op in ops:
                if op.get("skip"): continue
                w = op["w"]; name = op["name"]
                if name in ("swap", "modifyLiquidity", "donate", "initialize", "setProtocolFee"):
                    if op["pid"] in tainted_pools: continue
                    base = m.pool_base(op["pid"]); c0, c1, fee, sp, hooks = op["key"]
                if name == "swap":
                    zfo = bool(w[5]); r = m.pool_swap(st, base, sgn(w[6]), sp, zfo, w[7])
                    if len(r) == 8 and r[2] > 0:
                        fs = m.fees_slot(c0 if zfo else c1); st.store(fs, m.add(st.load(fs), r[2]))
                    ev.append(("swap", op["tx"], op["pid"].hex(), r))
                elif name == "modifyLiquidity":
                    ld = sgn(w[7])
                    r = m.pool_modifyLiquidity(st, base, op["frm"], sgn(w[5]), sgn(w[6]), m._toInt128(ld), sp, w[8].to_bytes(32, "big"))
                    ev.append(("modifyLiquidity", op["tx"], op["pid"].hex(), r))
                elif name == "donate":
                    m.pool_donate(st, base, w[5], w[6]); ev.append(("donate", op["tx"], op["pid"].hex(), None))
                elif name == "initialize":
                    m.pool_initialize(st, base, w[5], 0 if fee == 0x800000 else fee); ev.append(("initialize", op["tx"], op["pid"].hex(), None))
                elif name == "setProtocolFee":
                    st.store(base, m.s0_setProtocolFee(st.load(base), w[5])); ev.append(("setProtocolFee", op["tx"], op["pid"].hex(), None))
                elif name == "mint":
                    m.claims_mint(st, w[0], w[1], w[2]); ev.append(("mint", op["tx"], None, None))
                elif name == "burn":
                    m.claims_burn(st, op["frm"], w[0], w[1], w[2]); ev.append(("burn", op["tx"], None, None))
                elif name == "transfer":
                    m.claims_transfer(st, op["frm"], op["frm"], w[0], w[1], w[2], False); ev.append(("transfer", op["tx"], None, None))
                elif name == "transferFrom":
                    m.claims_transfer(st, op["frm"], w[0], w[1], w[2], w[3], True); ev.append(("transferFrom", op["tx"], None, None))
                elif name == "approve":
                    st.store(m.allow_slot(op["frm"], w[0], w[1]), w[2]); ev.append(("approve", op["tx"], None, None))
                elif name == "setOperator":
                    sl = m.isop_slot(op["frm"], w[0]); st.store(sl, (st.load(sl) & (m.M ^ 0xFF)) | (1 if w[1] else 0)); ev.append(("setOperator", op["tx"], None, None))
                elif name == "collectProtocolFees":
                    fs = m.fees_slot(w[1]); acc = st.load(fs); amt = acc if w[2] == 0 else w[2]
                    st.store(fs, m._checked_sub(acc, amt)); ev.append(("collectProtocolFees", op["tx"], None, None))
                elif name == "setProtocolFeeController":
                    st.store(2, (st.load(2) & (m.M ^ m.U160)) | w[0])
                elif name == "transferOwnership":
                    st.store(0, (st.load(0) & (m.M ^ m.U160)) | w[0])
            return ev

        # 4. discovery run on unproven words to learn the slot set
        pu0 = c["proof"][0]
        def loader(slot):
            for uu in c["proof"]:
                try: return int(rpc(uu, "eth_getStorageAt", [pm, "0x%064x" % slot, hex(self.pre)], retries=1), 16)
                except Exception as e: err = e
            raise RuntimeError(f"storage loader: {err}")
        st = m.Storage(loader=loader)
        try:
            execute(st)
        except m.Revert as e:
            rep["error"] = f"model reverted in discovery: {e}"; return rep
        slots = sorted(st.reads | set(st.writes))
        rep["slots"] = len(slots)
        if not slots:
            rep["error"] = "nothing modelled in this range"; return rep
        # 5. headers and proofs
        hpre, upre = self.committing_header(self.pre)
        hpost, upost = self.committing_header(self.post)
        if hpre is None or hpost is None:
            rep["error"] = "no header commits to pre or post height"; return rep
        self.save("header_pre.json", hpre); self.save("header_post.json", hpost)
        pu, apre, vpre, rpre = self.proofs(slots, self.pre, hpre["stateRoot"])
        pu2, apost, vpost, rpost = self.proofs(slots, self.post, hpost["stateRoot"])
        self.save("proof_pre.json", rpre); self.save("proof_post.json", rpost)
        rep["tProofs"] = round(time.time() - t0, 1)
        rep["endpoints"].update(proofPre=pu, proofPost=pu2, headerPre=upre, headerPost=upost)
        rep["headerPre"] = dict(number=int(hpre["number"], 16), hash=hpre["hash"], stateRoot=hpre["stateRoot"])
        rep["headerPost"] = dict(number=int(hpost["number"], 16), hash=hpost["hash"], stateRoot=hpost["stateRoot"])
        rep["account"] = dict(storageRootPre=apre["storageRoot"].hex(), storageRootPost=apost["storageRoot"].hex(),
                              codeHash=apost["codeHash"].hex(), balancePre=apre["balance"], balancePost=apost["balance"], nonce=apost["nonce"])
        # 6. strict run on proven words only
        st2 = m.Storage(pre=vpre)
        try:
            ev = execute(st2)
        except (m.Revert, KeyError) as e:
            rep["error"] = f"strict run failed: {e}"; return rep
        wr = st2.writes
        bad = [(hex(k), hex(v), hex(vpost[k])) for k, v in wr.items() if vpost[k] != v]
        changed = sum(1 for k, v in wr.items() if vpre[k] != v)
        ro_changed = [hex(k) for k in st2.reads if k not in wr and vpre[k] != vpost[k]]
        rep.update(wordsWritten=len(wr), wordsWrittenChanged=changed, wordsMismatch=bad, readOnlyWordsThatChanged=ro_changed)
        # 7. model results against the mined logs
        swaps_m = [e for e in ev if e[0] == "swap"]
        swaps_l = [lg for lg in logs if lg["topics"][0] == T_SWAP and bytes.fromhex(lg["topics"][1][2:]) not in tainted_pools]
        logbad = []
        if len(swaps_m) != len(swaps_l): logbad.append(("count", len(swaps_m), len(swaps_l)))
        for e, lg in zip(swaps_m, swaps_l):
            d = words(hx(lg["data"])); r = e[3]
            got = (sgn(d[0] & m.U128, 128), sgn(d[1] & m.U128, 128), d[2], d[3], sgn(d[4] & 0xFFFFFF, 24), d[5])
            want = (r[0], r[1], r[4], r[6], r[5], r[3])
            if got != want or lg["topics"][1][2:] != e[2]: logbad.append((lg["transactionHash"], got, want))
        mods_m = [e for e in ev if e[0] == "modifyLiquidity"]
        rep["ops"] = {}
        for e in ev: rep["ops"][e[0]] = rep["ops"].get(e[0], 0) + 1
        rep["swapDetail"] = [dict(tx=e[1], pool=e[2], steps=e[3][7] if len(e[3]) == 8 else 0, exactOut=None, toProtocol=str(e[3][2])) for e in swaps_m]
        rep["modDetail"] = [dict(tx=e[1], pool=e[2], delta0=str(e[3][0]), delta1=str(e[3][1]), fees0=str(e[3][2]), fees1=str(e[3][3])) for e in mods_m]
        for d_, op in zip(rep["swapDetail"], [o for o in ops if o["name"] == "swap" and not o.get("skip") and o["pid"] not in tainted_pools]):
            d_["exactOut"] = sgn(op["w"][6]) > 0; d_["zeroForOne"] = bool(op["w"][5])
            d_["limit"] = str(op["w"][7])
        rep["skippedHooked"] = sum(1 for o in ops if o.get("skip"))
        rep["swapLogMismatch"] = logbad
        rep["second"] = dict(pre=self.second_header(hpre, upre), post=self.second_header(hpost, upost))
        rep["ok"] = (not bad) and (not logbad) and not rep.get("error")
        self.vpre, self.vpost, self.st2, self.ops, self.execute = vpre, vpost, st2, ops, execute
        return rep


def main():
    chain = int(sys.argv[1]); arg = sys.argv[2]
    tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else "run"
    outdir = os.path.join(HERE, "..", "..", "out", "model"); os.makedirs(outdir, exist_ok=True)
    c = CFG[chain]
    results = []
    if arg == "live":
        count = int(sys.argv[sys.argv.index("--count") + 1]) if "--count" in sys.argv else 5
        back = int(sys.argv[sys.argv.index("--back") + 1]) if "--back" in sys.argv else 40
        deadline = time.time() + (int(sys.argv[sys.argv.index("--secs") + 1]) if "--secs" in sys.argv else 240)
        seen = set()
        while len([r for r in results if r.get("ok") is not None]) < count and time.time() < deadline:
            latest = int(rpc(c["proof"][0], "eth_blockNumber", []), 16)
            logs = None
            for lu_ in c.get("logs", c["proof"]):
                try:
                    logs = rpc(lu_, "eth_getLogs", [{"address": c["pm"], "fromBlock": hex(latest - back), "toBlock": hex(latest - 2),
                                                     "topics": [[T_SWAP, T_MOD]]}], retries=0); break
                except Exception as e: print("logs endpoint failed", lu_, str(e)[:80], flush=True)
            if logs is None: time.sleep(3); continue
            blocks = sorted({int(l["blockNumber"], 16) for l in logs} - seen, reverse=True)
            if not blocks:
                time.sleep(2); continue
            for n in blocks[:3]:
                seen.add(n)
                r = Range(chain, n - 1, n, tag, os.path.join(HERE, "..", "..", "raw", "model", str(chain), f"{tag}-{n}"))
                try: rep = r.run()
                except Exception as e: rep = dict(chain=chain, pre=n - 1, post=n, error=str(e)[:300])
                print(json.dumps({k: rep.get(k) for k in ("post", "ok", "error", "ops", "slots", "wordsWritten", "wordsWrittenChanged", "wordsMismatch", "swapLogMismatch", "skippedHooked", "tProofs", "readOnlyWordsThatChanged")}), flush=True)
                results.append(rep)
    else:
        post = int(arg); pre = int(sys.argv[sys.argv.index("--pre") + 1]) if "--pre" in sys.argv else post - 1
        r = Range(chain, pre, post, tag, os.path.join(HERE, "..", "..", "raw", "model", str(chain), f"{tag}-{post}"))
        rep = r.run(); results.append(rep)
        print(json.dumps(rep, indent=1, default=str)[:6000])
    fn = os.path.join(outdir, f"{chain}-{tag}.json")
    old = json.load(open(fn)) if os.path.exists(fn) else []
    json.dump(old + results, open(fn, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
