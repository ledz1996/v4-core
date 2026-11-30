"""Grade audit for cleared[3]: can the researcher's transition check see transient storage that survives a
transaction? In an in-memory copy of their verify.py the line that empties the transient store before each
transaction is removed; their captures are then checked again. Nothing on disk is changed."""
import sys, os, json, inspect, types
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(HERE, "..", "established-l1.work"); sys.path.insert(0, W)
import verify, sevm
src = inspect.getsource(verify)
old = "rp.m.transient = {}; rp.cur_tx = tx[\"hash\"]"
assert src.count(old) == 1
src2 = src.replace(old, "LEFT[0] += 1 if any(rp.m.transient.values()) else 0; LEFT[1] += 1; rp.cur_tx = tx[\"hash\"]")
v2 = types.ModuleType("verify_leaky"); v2.__dict__["LEFT"] = [0, 0]; v2.__dict__["__file__"] = verify.__file__
exec(compile(src2, "verify_leaky(in memory)", "exec"), v2.__dict__)
# and a counting-only copy that still wipes, to learn how many transactions end with a nonzero transient word
src3 = src.replace(old, "LEFT[0] += 1 if any(rp.m.transient.values()) else 0; LEFT[1] += 1; rp.m.transient = {}; rp.cur_tx = tx[\"hash\"]")
v3 = types.ModuleType("verify_count"); v3.__dict__["LEFT"] = [0, 0]; v3.__dict__["__file__"] = verify.__file__
exec(compile(src3, "verify_count(in memory)", "exec"), v3.__dict__)
res = {}
for cid in (137, 56, 43114):
    b = res[str(cid)] = dict(transitions=0, closeWithLeak=0, failWithLeak=0, txBoundaries=0, boundariesWithNonzeroTransientWord=0, fails=[])
    for l in open(os.path.join(W, "out", f"verify_{cid}.jsonl")):
        d = json.loads(l)
        if not d.get("ok"): continue
        p = os.path.join(W, d["file"]); b["transitions"] += 1
        v3.LEFT[0] = v3.LEFT[1] = 0; r3 = v3.verify(p)
        assert r3["ok"], "counting copy must still close"
        b["txBoundaries"] += v3.LEFT[1]; b["boundariesWithNonzeroTransientWord"] += v3.LEFT[0]
        r = v2.verify(p)
        if r["ok"]: b["closeWithLeak"] += 1
        else:
            b["failWithLeak"] += 1
            if len(b["fails"]) < 5: b["fails"].append((d["file"], (r.get("fail") or r.get("incomplete") or "")[:120]))
    print(cid, json.dumps(b), flush=True)
json.dump(res, open(os.path.join(HERE, "out", "step4_transient.json"), "w"), indent=1)
