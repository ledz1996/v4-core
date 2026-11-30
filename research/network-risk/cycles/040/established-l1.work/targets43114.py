"""Capture the settled ranges around the Avalanche blocks listed in out/avax_targets.json (chosen for tick crossings,
removals, burns and negative ticks)."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capture as C
C.TRIES = 5; cid = 43114
tg = json.load(open(os.path.join(HERE, "out", "avax_targets.json")))["targets"]
log = open(os.path.join(HERE, "out", "range_43114.log"), "a"); covered = set()
for n in tg:
    if n in covered: continue
    try:
        s1, s2, a, b = C.avax_range_for(cid, n)
        covered.update(range(s1 + 1, s2 + 1))
        if os.path.exists(os.path.join(HERE, "raw", str(cid), f"{s2}.json")): continue
        if s2 - s1 > 12: print(json.dumps({"block": n, "skipped": "range of %d blocks" % (s2 - s1)}), file=log, flush=True); continue
        t0 = time.time(); path, cap = C.capture(cid, s1, s2, a, b)
        print(json.dumps({"block": n, "range": [s1, s2], "rootHeaders": [a, b], "seconds": round(time.time() - t0, 1), "keys": len(cap["keys"]), "kinds": ["targeted"], "file": os.path.relpath(path, HERE)}), file=log, flush=True)
    except Exception as e:
        print(json.dumps({"block": n, "error": str(e)[:300]}), file=log, flush=True); time.sleep(2)
    time.sleep(0.8)
