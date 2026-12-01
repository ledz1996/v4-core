#!/usr/bin/env python3
"""Base fee history of Arc from the public RPC (cycle 48). Read-only: eth_feeHistory, eth_call feeParams().

Every STRIDE-th window of 1024 blocks from the head down to block 0 is fetched with eth_feeHistory (the
endpoint caps blockCount at 1024), and ProtocolConfig.feeParams() is read by eth_call at the newest block of
each fetched window. Per window only a summary is kept (raw/feehist_scan.jsonl): oldest block, number of
entries, min/max base fee, distinct values, min/max gasUsedRatio, feeParams.
Resumable; windows are on an absolute grid (window w = blocks w*1024 .. w*1024+1023) and one run takes\nthe windows with w % STRIDE == phase. Run: python3 -I fee_scan.py [STRIDE] [phase]
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcrpc import rpc, call, WORK

PC = "0x3600000000000000000000000000000000000001"
FEEPARAMS = "0xc2a4c367"  # filled/checked below
OUT = os.path.join(WORK, "raw", "feehist_scan.jsonl")


def main():
    import subprocess
    sel = subprocess.run(["cast", "sig", "feeParams()"], capture_output=True, text=True).stdout.strip()
    stride = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    phase = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            done.add(json.loads(line)["newest"])
    head = int(rpc("eth_blockNumber", [], keep=False)["result"], 16)
    # absolute grid: window w covers blocks [w*1024, w*1024+1023]; this run takes w % stride == phase
    w = head // 1024 - 1
    while w % stride != phase:
        w -= 1
    newest = w * 1024 + 1023
    n = 0
    with open(OUT, "a") as f:
        while newest > 0:
            if newest not in done:
                cnt = min(1024, newest + 1)
                r = rpc("eth_feeHistory", [hex(cnt), hex(newest), []], keep=False, pause=0.12)
                row = {"newest": newest}
                if "result" in r:
                    res = r["result"]
                    fees = [int(x, 16) for x in res["baseFeePerGas"]]
                    ratios = res.get("gasUsedRatio") or [0]
                    row.update({"oldest": int(res["oldestBlock"], 16), "entries": len(fees), "min": min(fees),
                                "max": max(fees), "distinct": sorted(set(fees))[:12], "ratioMax": max(ratios),
                                "ratioMin": min(ratios)})
                else:
                    row["error"] = r.get("error") or r
                p = call(PC, sel, hex(newest), keep=False, pause=0.12)
                v = p.get("result")
                if v and len(v) >= 2 + 64 * 6:
                    row["feeParams"] = [int(v[2 + 64 * i:66 + 64 * i], 16) for i in range(6)]
                else:
                    row["feeParamsError"] = p.get("error") or p
                f.write(json.dumps(row) + "\n")
                f.flush()
                n += 1
            newest -= stride * 1024
    print("windows fetched this run", n)


if __name__ == "__main__":
    main()
