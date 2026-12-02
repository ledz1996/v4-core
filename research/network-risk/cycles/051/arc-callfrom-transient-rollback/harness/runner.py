"""cycle 051: batched eth_call runner with a persistent per-series point cache (burnTo or G -> route record).

A point is [ok, success, cost, len] of the route under test (VIA record with the series' entry and cap).
"""
import json
import os

import clib
from clib import parse, run_many, chunks


def top_via(items, entry, g):
    vs = [it for it in items if it["k"] == "via" and it["gas"] == g and it["entry"] == entry]
    return vs[0] if vs else None


class Runner:
    def __init__(self, block, per_req, pm_out=None):
        self.block, self.per_req, self.pm_out = block, per_req, pm_out
        self.requests = 0

    def run(self, progs, tag):
        out = []
        for ch in chunks(progs, self.per_req):
            rs, ans = run_many(ch, self.block, pm_out=self.pm_out, tag=tag)
            self.requests += 1
            if rs is None:
                raise SystemExit("eth_call failed (%s): %s" % (tag, json.dumps(ans)[:400]))
            assert len(rs) == len(ch)
            out += rs
            print("  %s %d/%d" % (tag, len(out), len(progs)), flush=True)
        return out


class PointCache:
    def __init__(self, fn):
        self.fn = fn
        self.d = {}
        if os.path.exists(fn):
            self.d = {int(k): (None if v is None else tuple(v)) for k, v in json.load(open(fn)).items()}

    def save(self):
        json.dump({str(k): v for k, v in sorted(self.d.items())}, open(self.fn, "w"))

    def sweep(self, runner, mk, xs, entry, gfun, tag):
        todo = [x for x in xs if x not in self.d]
        if todo:
            for ch in chunks(todo, runner.per_req * 4):
                rs = runner.run([mk(x) for x in ch], tag)
                for x, r in zip(ch, rs):
                    p = None
                    if r["raw"] is not None:
                        v = top_via(parse(r["raw"], 0)[0], entry, gfun(x))
                        if v is not None:
                            p = (v["ok"], v["success"], v["gasAfter"], v["len"])
                    self.d[x] = p
                self.save()
        return {x: self.d[x] for x in xs}
