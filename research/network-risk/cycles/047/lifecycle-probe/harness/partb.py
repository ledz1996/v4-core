#!/usr/bin/env python3
"""cycle 047 / lifecycle-probe, Part B.

Usage:
  python3 -I partb.py deploy  <anvil_rpc> <tree_dir> <out_json>      # deploy PM, token, driver; dump runtime code
  python3 -I partb.py run     <codes_json> <rpc> <out_json> [label]   # eth_call runAll() with state override
  python3 -I partb.py nets    <codes_json> <networks_json> <out_dir>  # run on all networks (read-only)
  python3 -I partb.py compare <ref_json> <out_dir> [--perturb]        # field-by-field comparison

Read-only: only web3_clientVersion, eth_chainId, eth_blockNumber, eth_call (with state override) are sent to networks.
"""
import json, sys, os, time, subprocess, urllib.request, urllib.error

KEY = "0x" + "4c" * 31 + "47"  # fixed scratch deployer key, used only on local anvil
CALLER = "0x00000000000000000000000000000000000c0047"
GAS = 30_000_000
RUNALL = None  # selector filled in deploy


def rpc(url, method, params, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "rpc-probe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": {"code": e.code, "message": "HTTP %d %s" % (e.code, e.read()[:300].decode(errors="replace"))}}
    except Exception as e:  # noqa
        return {"error": {"code": -1, "message": repr(e)[:300]}}


def sh(*a, cwd=None):
    return subprocess.check_output(a, cwd=cwd, text=True).strip()


def keccak(hexdata):
    return sh("cast", "keccak", hexdata)


def mapslot(addr, slot=0):
    return keccak("0x" + addr[2:].lower().rjust(64, "0") + hex(slot)[2:].rjust(64, "0"))


def deploy(anvil, tree, out):
    dep = sh("cast", "wallet", "address", "--private-key", KEY)
    rpc(anvil, "anvil_setBalance", [dep, hex(10**24)])
    def art(path, name):
        j = json.load(open(os.path.join(tree, "out", path, name + ".json")))
        return j["bytecode"]["object"]
    def create(code):
        txh = sh("cast", "send", "--rpc-url", anvil, "--private-key", KEY, "--create", code, "--json")
        rc = json.loads(txh)
        return rc["contractAddress"]
    pm_code = art("PoolManager.sol", "PoolManager") + dep[2:].lower().rjust(64, "0")
    pm = create(pm_code)
    tok = create(art("Driver.sol", "MiniToken"))
    drv = create(art("Driver.sol", "Driver") + pm[2:].lower().rjust(64, "0") + tok[2:].lower().rjust(64, "0"))
    codes = {"deployer": dep, "pm": pm, "tok": tok, "drv": drv}
    for k in ("pm", "tok", "drv"):
        codes[k + "_code"] = rpc(anvil, "eth_getCode", [codes[k], "latest"])["result"]
    # storage the PM needs: Owned.owner at slot 0 (not used by the sequences, carried for fidelity)
    codes["pm_slot0"] = rpc(anvil, "eth_getStorageAt", [pm, "0x0", "latest"])["result"]
    codes["runAll"] = sh("cast", "sig", "runAll()")
    json.dump(codes, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in codes.items() if not k.endswith("_code")}, indent=1))


def override(c):
    bal = hex(10**21)
    return {
        c["pm"]: {"code": c["pm_code"], "balance": bal, "stateDiff": {"0x" + "0" * 64: c["pm_slot0"]}},
        c["tok"]: {"code": c["tok_code"], "stateDiff": {mapslot(c["pm"]): "0x" + hex(10**21)[2:].rjust(64, "0"),
                                                         mapslot(c["drv"]): "0x" + hex(10**21)[2:].rjust(64, "0")}},
        c["drv"]: {"code": c["drv_code"], "balance": bal},
        CALLER: {"balance": hex(10**20)},
    }


def decode(ret):
    out = subprocess.check_output(["cast", "abi-decode", "runAll()(uint256[],uint256[])", ret], text=True)
    lines = [l for l in out.strip().split("\n")]
    def arr(l):
        l = l.strip()[1:-1]
        return [int(x.strip().split(" ")[0]) for x in l.split(",") if x.strip()]
    return arr(lines[0]), arr(lines[1])


def run(c, url, label="", block="latest"):
    res = {"label": label, "rpc": url}
    res["clientVersion"] = rpc(url, "web3_clientVersion", [])
    res["chainId"] = rpc(url, "eth_chainId", [])
    bn = rpc(url, "eth_blockNumber", [])
    res["blockNumber"] = bn
    blk = bn.get("result", "latest") if block == "latest" else block
    call = {"from": CALLER, "to": c["drv"], "data": c["runAll"], "gas": hex(GAS)}
    r = rpc(url, "eth_call", [call, blk, override(c)], timeout=90)
    res["eth_call_raw"] = r
    if "result" in r and r["result"] not in ("0x", None):
        try:
            st, gs = decode(r["result"])
            res["state"] = st
            res["gas"] = gs
            res["override_accepted"] = True
        except Exception as e:  # noqa
            res["decode_error"] = repr(e)
    else:
        res["override_accepted"] = False
    return res


def parse_marks(st):
    """split the state digest into (tag -> fields) and loose words."""
    out = []
    i = 0
    while i < len(st):
        if st[i] >= 0xF0000000 and st[i] < 0xF0000000 + 1000 and i + 11 < len(st) + 1:
            out.append(("mark", st[i] - 0xF0000000, st[i + 1:i + 12]))
            i += 12
        else:
            out.append(("word", None, [st[i]]))
            i += 1
    return out


FIELDS = ["lock", "count", "reserves", "syncedCurrency", "delta_native", "delta_tok", "pm_native", "pm_tok",
          "drv_native", "drv_tok", "drv_claims_tok"]


def compare_state(ref, got):
    diffs = []
    a, b = parse_marks(ref), parse_marks(got)
    if len(a) != len(b):
        diffs.append({"what": "structure", "ref_len": len(a), "got_len": len(b)})
    for x, y in zip(a, b):
        if x[0] != y[0] or x[1] != y[1]:
            diffs.append({"what": "structure", "ref": x[:2], "got": y[:2]})
            break
        for k, (u, v) in enumerate(zip(x[2], y[2])):
            if u != v:
                diffs.append({"mark": x[1], "field": FIELDS[k] if x[0] == "mark" else "word", "ref": u, "got": v})
    return diffs


def gas_summary(gs):
    """returns gas words per tag and the forwarding ratio from the probes (0xE0000000 + tag, g0, g1)."""
    d = {}
    i = 0
    probes = {}
    while i < len(gs):
        if gs[i] >= 0xE0000000 and gs[i] < 0xF0000000:
            probes[gs[i] - 0xE0000000] = (gs[i + 1], gs[i + 2])
            i += 3
        else:
            d[gs[i] - 0xF0000000] = gs[i + 1]
            i += 2
    return d, probes


def main():
    cmd = sys.argv[1]
    if cmd == "deploy":
        deploy(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "run":
        c = json.load(open(sys.argv[2]))
        r = run(c, sys.argv[3], sys.argv[5] if len(sys.argv) > 5 else "")
        json.dump(r, open(sys.argv[4], "w"), indent=1)
        print(sys.argv[4], "accepted=", r.get("override_accepted"), "len=", len(r.get("state", [])))
    elif cmd == "nets":
        c = json.load(open(sys.argv[2]))
        nets = json.load(open(sys.argv[3]))["networks"]
        od = sys.argv[4]
        os.makedirs(od, exist_ok=True)
        only = sys.argv[5].split(",") if len(sys.argv) > 5 else None
        for n in nets:
            if only and n["name"] not in only:
                continue
            url = n["rpc"]
            r = run(c, url, n["name"])
            fn = os.path.join(od, "%d.json" % n["chainId"])
            json.dump(r, open(fn, "w"), indent=1)
            cv = r["clientVersion"].get("result", r["clientVersion"].get("error"))
            err = r["eth_call_raw"].get("error")
            print("%-16s %-8s accepted=%s client=%s err=%s" % (n["name"], n["chainId"], r.get("override_accepted"),
                                                              str(cv)[:60], str(err)[:160] if err else ""), flush=True)
            time.sleep(1)
    elif cmd == "compare":
        ref = json.load(open(sys.argv[2]))
        od = sys.argv[3]
        perturb = "--perturb" in sys.argv
        rst = list(ref["state"])
        if perturb:
            # negative control: hand-edit one expected field (mark 2, delta_native) in the reference
            for i, x in enumerate(rst):
                if x == 0xF0000000 + 2:
                    rst[i + 5] += 1
                    break
        rgas, rprobe = gas_summary(ref["gas"])
        report = {}
        for fn in sorted(os.listdir(od)):
            if not fn.endswith(".json"):
                continue
            r = json.load(open(os.path.join(od, fn)))
            if "state" not in r:
                report[r["label"] or fn] = {"status": "no digest", "error": r["eth_call_raw"].get("error")}
                continue
            diffs = compare_state(rst, r["state"])
            g, probe = gas_summary(r["gas"])
            ratios = {t: {"g0": p[0], "g1": p[1], "kept_fraction": p[1] / p[0]} for t, p in probe.items()}
            gdiff = {t: g.get(t, 0) - rgas.get(t, 0) for t in rgas if g.get(t) != rgas.get(t)}
            report[r["label"] or fn] = {"status": "DIFF" if diffs else "same", "state_diffs": diffs[:40],
                                        "n_state_diffs": len(diffs), "gas_probe": ratios,
                                        "gas_marks_minus_ref": gdiff}
        print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
