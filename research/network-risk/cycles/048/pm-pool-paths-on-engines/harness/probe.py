#!/usr/bin/env python3
"""cycle 048 / pm-pool-paths-on-engines: one eth_call per endpoint that runs this checkout's PoolManager runtime
through initialize, setProtocolFee, modifyLiquidity, swap, donate, ERC-6909 mint/burn and collectProtocolFees.

  python3 -I probe.py codes   <anvil rpc> <out dir with PoolManager> <out dir with PoolDriver.sol> <codes.json> [pm artifact]
  python3 -I probe.py run     <codes.json> <rpc> <out.json> [label]          one call, clientVersion before and after
  python3 -I probe.py nets    <codes.json> <networks.json> <raw dir> [name,...]
  python3 -I probe.py repeat  <codes.json> <rpc> <raw dir> <label> <n> <sleep s>
  python3 -I probe.py compare <reference: 'model' or result.json> <result.json|raw dir> [--perturb] [--json f]
  python3 -I probe.py model   <out.json> [mutant]                            exact-integer expected digest

Methods sent to network endpoints: web3_clientVersion, eth_chainId, eth_blockNumber, eth_call (state override).
The scratch key is used on local anvil only.
"""
import json, os, sys, time, subprocess, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as S

KEY = "0x" + "4c" * 31 + "47"
GAS = 30_000_000


def rpc(url, method, params, timeout=120):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": {"code": e.code, "message": "HTTP %d %s" % (e.code, e.read()[:300].decode(errors="replace"))}}
    except Exception as e:  # noqa
        return {"error": {"code": -1, "message": repr(e)[:300]}}


def sh(*a):
    return subprocess.check_output(a, text=True).strip()


def h(x, n=20):
    return "0x" + format(x, "0%dx" % (2 * n))


def codes(anvil, outdir, drvdir, out, pmname="PoolManager"):
    dep = sh("cast", "wallet", "address", "--private-key", KEY)
    rpc(anvil, "anvil_setBalance", [dep, hex(10 ** 24)])
    nonce = int(rpc(anvil, "eth_getTransactionCount", [dep, "latest"])["result"], 16)
    assert nonce == 0, "deployer nonce must be 0"
    art = json.load(open(os.path.join(outdir, pmname + ".sol", pmname + ".json")))
    pm = json.loads(sh("cast", "send", "--rpc-url", anvil, "--private-key", KEY, "--create",
                       art["bytecode"]["object"] + dep[2:].lower().rjust(64, "0"), "--json"))["contractAddress"]
    assert int(pm, 16) == S.PM, pm
    c = {"pm_artifact": pmname, "pm": h(S.PM), "pm_code": rpc(anvil, "eth_getCode", [pm, "latest"])["result"]}
    c["pm_artifact_runtime"] = art["deployedBytecode"]["object"]
    for nm in ("PoolDriver", "Helper", "MiniToken"):
        c[nm] = json.load(open(os.path.join(drvdir, "PoolDriver.sol", nm + ".json")))["deployedBytecode"]["object"]
    c["runAll"] = sh("cast", "sig", "runAll(address,address,address,address,bytes32[],bytes32[],bytes)")
    json.dump(c, open(out, "w"), indent=1)
    print("pm runtime %d bytes" % ((len(c["pm_code"]) - 2) // 2))


def override(c):
    z = "0x" + "0" * 64
    return {
        h(S.PM): {"code": c["pm_code"], "balance": hex(S.NATIVE_START[S.PM]),
                  "stateDiff": {z: "0x" + format(S.OWNER, "064x"), "0x" + "0" * 63 + "2": "0x" + format(S.DRV, "064x")}},
        h(S.TA): {"code": c["MiniToken"], "balance": "0x0"},
        h(S.TB): {"code": c["MiniToken"], "balance": "0x0"},
        h(S.DRV): {"code": c["PoolDriver"], "balance": hex(S.NATIVE_START[S.DRV])},
        h(S.HLP): {"code": c["Helper"], "balance": hex(S.NATIVE_START[S.HLP])},
        h(S.CALLER): {"balance": hex(10 ** 20)},
    }


def calldata(c):
    slots = [s for _, s in S.slot_list()]
    tslots = [s for _, s in S.tslot_list()]
    prog = S.encode(S.ops())
    enc = sh("cast", "abi-encode", "f(address,address,address,address,bytes32[],bytes32[],bytes)",
             h(S.PM), h(S.TA), h(S.TB), h(S.HLP),
             "[" + ",".join("0x%064x" % x for x in slots) + "]", "[" + ",".join("0x%064x" % x for x in tslots) + "]",
             "0x" + prog.hex())
    return c["runAll"] + enc[2:]


def decode(ret):
    b = bytes.fromhex(ret[2:])
    w = [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b), 32)]
    assert w[0] == 32
    return w[2:2 + w[1]]


_CD = {}


def run(c, url, label="", gas=GAS):
    if "cd" not in _CD:
        _CD["cd"] = calldata(c)
    res = {"label": label, "rpc": url, "gas": gas, "t0": time.time()}
    res["clientVersion_before"] = rpc(url, "web3_clientVersion", [])
    res["chainId"] = rpc(url, "eth_chainId", [])
    bn = rpc(url, "eth_blockNumber", [])
    res["blockNumber"] = bn
    blk = bn.get("result", "latest")
    call = {"from": h(S.CALLER), "to": h(S.DRV), "data": _CD["cd"], "gas": hex(gas)}
    r = rpc(url, "eth_call", [call, blk, override(c)], timeout=180)
    res["clientVersion_after"] = rpc(url, "web3_clientVersion", [])
    res["eth_call_raw"] = r if not isinstance(r.get("result"), str) else {"result_len": len(r["result"])}
    res["digest_ok"] = False
    if isinstance(r.get("result"), str) and len(r["result"]) > 130:
        try:
            res["words"] = [hex(x) for x in decode(r["result"])]
            res["digest_ok"] = True
        except Exception as e:  # noqa
            res["decode_error"] = repr(e)
            res["eth_call_raw"] = r
    return res


def cv(r, k):
    x = r.get(k, {})
    return x.get("result", x.get("error"))


def load_words(path):
    if path == "model":
        m, w, l = S.expected()
        return w, l, "exact-integer model"
    r = json.load(open(path))
    return [int(x, 16) for x in r["words"]], r.get("labels"), r.get("label", path)


def compare(ref, labels, got):
    d = []
    if len(ref) != len(got):
        d.append({"what": "length", "ref": len(ref), "got": len(got)})
    for i, (u, v) in enumerate(zip(ref, got)):
        if u != v:
            d.append({"index": i, "where": labels[i] if labels else None, "ref": hex(u), "got": hex(v)})
    return d


def main():
    a = sys.argv[1:]
    cmd = a[0]
    if cmd == "codes":
        codes(a[1], a[2], a[3], a[4], a[5] if len(a) > 5 else "PoolManager")
    elif cmd == "model":
        mut = None
        if len(a) > 2:
            import mutants
            mut = getattr(mutants, a[2])
        m, w, l = S.expected(mut)
        json.dump({"label": "model" + (":" + a[2] if len(a) > 2 else ""), "words": [hex(x) for x in w], "labels": l},
                  open(a[1], "w"), indent=0)
        print(a[1], len(w), "words")
    elif cmd == "run":
        c = json.load(open(a[1]))
        r = run(c, a[2], a[4] if len(a) > 4 else "")
        json.dump(r, open(a[3], "w"), indent=0)
        print(a[3], "digest", r["digest_ok"], len(r.get("words", [])), cv(r, "clientVersion_before"), cv(r, "clientVersion_after"),
              "" if r["digest_ok"] else str(r["eth_call_raw"])[:300])
    elif cmd == "nets":
        c = json.load(open(a[1]))
        nets = json.load(open(a[2]))["networks"]
        os.makedirs(a[3], exist_ok=True)
        only = a[4].split(",") if len(a) > 4 else None
        for n in nets:
            if only and n["name"] not in only:
                continue
            r = run(c, n["rpc"], n["name"])
            json.dump(r, open(os.path.join(a[3], "%d.json" % n["chainId"]), "w"), indent=0)
            print("%-16s %-8s digest=%s client=%s / %s %s" % (n["name"], n["chainId"], r["digest_ok"], cv(r, "clientVersion_before"),
                  cv(r, "clientVersion_after"), "" if r["digest_ok"] else str(r["eth_call_raw"])[:250]), flush=True)
            time.sleep(1.5)
    elif cmd == "repeat":
        c = json.load(open(a[1]))
        os.makedirs(a[3], exist_ok=True)
        for k in range(int(a[5])):
            r = run(c, a[2], "%s#%d" % (a[4], k))
            json.dump(r, open(os.path.join(a[3], "%s_%02d.json" % (a[4], k)), "w"), indent=0)
            print(k, "digest=%s" % r["digest_ok"], cv(r, "clientVersion_before"), "|", cv(r, "clientVersion_after"),
                  r["blockNumber"].get("result"), "" if r["digest_ok"] else str(r["eth_call_raw"])[:200], flush=True)
            err = r["eth_call_raw"].get("error") if isinstance(r["eth_call_raw"], dict) else None
            if err and (err.get("code") in (429, 403) or "override" in str(err).lower()):
                print("refusal recorded, stopping this endpoint for eth_call:", err)
                break
            time.sleep(float(a[6]))
    elif cmd == "compare":
        ref, labels, rl = load_words(a[1])
        if labels is None:
            _, _, labels = S.expected()
        note = None
        if "--perturb" in a:
            i = labels.index("snap 5 P0.feeGrowthGlobal0")
            ref = list(ref)
            ref[i] ^= 1
            note = "reference perturbed by hand at index %d (%s)" % (i, labels[i])
        tgt = a[2]
        files = [os.path.join(tgt, f) for f in sorted(os.listdir(tgt)) if f.endswith(".json")] if os.path.isdir(tgt) else [tgt]
        rep = {"_reference": rl, "_note": note, "_words": len(ref)}
        for f in files:
            r = json.load(open(f))
            nm = r.get("label") or f
            if not r.get("words"):
                rep[nm] = {"status": "NO DIGEST", "client": [cv(r, "clientVersion_before"), cv(r, "clientVersion_after")],
                           "error": r.get("eth_call_raw")}
                continue
            d = compare(ref, labels, [int(x, 16) for x in r["words"]])
            rep[nm] = {"status": "DIFF" if d else "identical", "n_diffs": len(d), "diffs": d[:40],
                       "client": [cv(r, "clientVersion_before"), cv(r, "clientVersion_after")],
                       "block": r.get("blockNumber", {}).get("result") if isinstance(r.get("blockNumber"), dict) else None}
        if "--json" in a:
            json.dump(rep, open(a[a.index("--json") + 1], "w"), indent=1)
        for k, v in rep.items():
            if k.startswith("_"):
                print(k, v)
                continue
            print("%-22s %-10s diffs=%-4s client=%s" % (k, v["status"], v.get("n_diffs", "-"), str(v["client"])[:110]))
            for x in v.get("diffs", [])[:6]:
                print("     ", x)
            if v["status"] == "NO DIGEST":
                print("     ", str(v["error"])[:300])


if __name__ == "__main__":
    main()
