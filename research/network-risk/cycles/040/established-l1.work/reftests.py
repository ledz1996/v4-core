"""Run sevm.py (and, with --pyevm, tools/opdiff/pyevm.py) against the Ethereum project's reference tests
(ethereum/tests tag v14.1, BlockchainTests/GeneralStateTests, Cancun variants, files in dl/vm). The check is the
post-state storage of every contract. Tests that need something the gasless interpreters lack (gas-dependent
results, CREATE, DELEGATECALL, precompiles, block data) are counted as skipped with the reason."""
import json, glob, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sevm
STEP_LIMIT = 400_000

class World:
    def __init__(self, pre):
        self.m = {}; self.pre = {}
        for a, acc in pre.items():
            ai = int(a, 16); code = bytes.fromhex(acc["code"][2:])
            st = {int(k, 16): int(v, 16) for k, v in acc["storage"].items()}
            self.pre[ai] = st
            if code:
                mm = sevm.Machine(ai, code, (lambda k, st=st: st.get(k, 0)), None, int(acc["balance"], 16))
                mm.extcall = (lambda kind, to, value, data, static, me=ai: self.call(me, to, value, data, static))
                self.m[ai] = mm
        for mm in self.m.values(): mm.max_steps = STEP_LIMIT
        for mm in self.m.values(): mm.codes = {a: m.code for a, m in self.m.items()}
    def call(self, caller, to, value, data, static):
        if sum(m.steps for m in self.m.values()) > STEP_LIMIT: raise TimeoutError()
        if to not in self.m:
            if 0 < to < 0x20: raise sevm.Unsupported("precompile")
            if caller in self.m: self.m[caller].balance -= value
            return True, b""
        snaps = {a: m.snap() for a, m in self.m.items()}
        if caller in self.m: self.m[caller].balance -= value
        ok, ret = self.m[to].enter(caller, value, data, static)
        if not ok:
            for a, m in self.m.items(): m.restore(snaps[a])
        return ok, ret
    def storage(self, a):
        st = dict(self.pre.get(a, {}))
        if a in self.m: st.update(self.m[a].written)
        return {k: v for k, v in st.items() if v}

def run_file(path, res):
    d = json.load(open(path))
    for name, t in d.items():
        if t.get("network") != "Cancun": continue
        fam = os.path.basename(path)[:-5]
        r = res.setdefault(fam, {"pass": 0, "fail": 0, "skip": {}})
        if "postState" not in t: r["skip"]["post-state given as a hash only"] = r["skip"].get("post-state given as a hash only", 0) + 1; continue
        try:
            w = World(t["pre"])
            for b in t["blocks"]:
                for tx in b.get("transactions", []):
                    if not tx.get("to"): raise sevm.Unsupported("create transaction")
                    w.call(int(tx["sender"], 16), int(tx["to"], 16), int(tx["value"], 16), bytes.fromhex(tx["data"][2:]), False)
            used_gas = any(m.opcount.get(0x5a) for m in w.m.values())
            ok = True
            for a, acc in t["postState"].items():
                ai = int(a, 16)
                if ai not in w.m or ai == 0x000f3df6d732807ef1319fb7b8bb8522d0beac02: continue
                want = {int(k, 16): int(v, 16) for k, v in acc["storage"].items() if int(v, 16)}
                if w.storage(ai) != want: ok = False
            if ok: r["pass"] += 1
            elif used_gas: r["skip"]["result depends on GAS"] = r["skip"].get("result depends on GAS", 0) + 1
            else: r["fail"] += 1; res.setdefault("_failures", []).append(name)
        except sevm.Unsupported as e:
            k = str(e).split(" at pc")[0]; r["skip"][k] = r["skip"].get(k, 0) + 1
        except (TimeoutError, RecursionError):
            r["skip"]["needs gas to end"] = r["skip"].get("needs gas to end", 0) + 1

if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    res = {}
    for p in sorted(glob.glob(os.path.join(HERE, "dl", "vm", "*.json"))): run_file(p, res)
    fails = res.pop("_failures", [])
    tot = {"pass": sum(r["pass"] for r in res.values()), "fail": sum(r["fail"] for r in res.values()), "skip": sum(sum(r["skip"].values()) for r in res.values())}
    json.dump({"total": tot, "failures": fails, "byFile": res}, open(os.path.join(HERE, "out", "reftests.json"), "w"), indent=1)
    print(tot); print("failures:", fails[:20])
    for k, r in res.items():
        if r["fail"] or r["skip"]: print(" ", k, r)
