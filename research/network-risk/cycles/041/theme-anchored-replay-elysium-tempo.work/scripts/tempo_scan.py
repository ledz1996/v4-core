"""Tempo: repeatedly find blocks inside the proof window that hold PoolManager logs (eth_getLogs) or a PoolManager
call frame including reverted ones (trace_filter toAddress, 100 block chunks), and capture each with capture.py.
  tempo_scan.py <rounds> <sleep_seconds>
Each round brackets its calls with web3_clientVersion of the head endpoint."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capture
from rpc import rpc
CID = 4217; C = capture.CFG[CID]; PM = C["pm"]; U = C["head"][0]
RAW = os.path.join(HERE, "..", "raw", str(CID)); os.makedirs(RAW, exist_ok=True)
LOG = open(os.path.join(HERE, "..", "out", "tempo_scan.log"), "a")
def say(**k): print(json.dumps(k), file=LOG, flush=True)
rounds, nap = int(sys.argv[1]), int(sys.argv[2])
for r in range(rounds):
    try:
        v0 = rpc(U, "web3_clientVersion", [])[0]
        head = int(rpc(U, "eth_blockNumber", [])[0], 16); lo = head - 4300; hi = head - 2
        blocks = {}
        lg = rpc(U, "eth_getLogs", [{"address": PM, "fromBlock": hex(lo), "toBlock": hex(hi)}], 60)[0]
        for l in lg: blocks.setdefault(int(l["blockNumber"], 16), set()).add("log")
        for a in range(lo, hi + 1, 100):
            tr = rpc(U, "trace_filter", [{"fromBlock": hex(a), "toBlock": hex(min(hi, a + 99)), "toAddress": [PM]}], 60)[0]
            for t in tr: blocks.setdefault(t["blockNumber"], set()).add("traceErr" if t.get("error") else "trace")
        todo = sorted(n for n in blocks if not os.path.exists(os.path.join(RAW, f"{n}.json")))
        say(round=r, head=head, clientVersion=v0, found=len(blocks), todo=len(todo), kinds={str(n): sorted(blocks[n]) for n in todo})
        for n in todo:
            t0 = time.time()
            try:
                path, cap = capture.capture(CID, n - 1, n)
                say(block=n, seconds=round(time.time() - t0, 1), keys=len(cap["keys"]), why=sorted(blocks[n]))
            except Exception as e: say(block=n, error=str(e)[:300])
        say(round=r, clientVersionAfter=rpc(U, "web3_clientVersion", [])[0])
    except Exception as e: say(round=r, error=str(e)[:300])
    if r < rounds - 1: time.sleep(nap)
