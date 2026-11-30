"""Avalanche: find the settled heights around block N and replay the range between them.
usage: avax.py <block N> [--tag T]"""
import sys, json, os
from vlib import rpc
import replay

def settled_window(n, urls):
    """returns (pre, post): the largest height below n and the smallest height >= n that some header names as settledHeight"""
    hs = {}
    def hdr(k):
        for u in urls:
            try:
                h = rpc(u, "eth_getBlockByNumber", [hex(k), False], retries=1)
                if h: return h
            except Exception as e: err = e
        raise RuntimeError(str(err))
    settled = set()
    for k in range(n - 12, n + 40):
        h = hdr(k); settled.add(int(h["settledHeight"], 16))
        if max(settled) >= n and k > n + 2 and len([x for x in settled if x >= n]) >= 1 and int(h["settledHeight"], 16) > n: break
    pre = max(x for x in settled if x < n); post = min(x for x in settled if x >= n)
    return pre, post

if __name__ == "__main__":
    n = int(sys.argv[1]); tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else "hist"
    pre, post = settled_window(n, replay.CFG[43114]["header"])
    r = replay.Range(43114, pre, post, tag, os.path.join(replay.HERE, "raw", "43114", f"{tag}-{n}"))
    try: rep = r.run()
    except Exception as e: rep = dict(chain=43114, pre=pre, post=post, error=str(e)[:400])
    rep["targetBlock"] = n
    print(json.dumps({k: rep.get(k) for k in ("targetBlock", "pre", "post", "ok", "error", "ops", "slots", "wordsWritten", "wordsWrittenChanged", "wordsMismatch", "swapLogMismatch", "skippedHooked", "readOnlyWordsThatChanged", "unknownSelectors", "endpoints", "second")}, default=str))
    fn = os.path.join(replay.HERE, "out", f"43114-{tag}.json")
    old = json.load(open(fn)) if os.path.exists(fn) else []
    json.dump(old + [rep], open(fn, "w"), indent=1, default=str)
