# Verifier's own log scan: contiguous chunks, retries, gap accounting. Usage:
# logscan.py URL ADDRESS FROM TO CHUNK OUTJSON [topic0|null] [topic1|null]
import sys, json, urllib.request, time, concurrent.futures as cf
url, addr, lo, hi, ch, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
t0 = None if len(sys.argv) < 8 or sys.argv[7] == 'null' else sys.argv[7]
t1 = None if len(sys.argv) < 9 or sys.argv[8] == 'null' else sys.argv[8]
def rpc(m, p):
    req = urllib.request.Request(url, json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), {"content-type":"application/json","user-agent":"curl/8"})
    return json.load(urllib.request.urlopen(req, timeout=60))
def get(a):
    b = min(a+ch-1, hi)
    for k in range(8):
        try:
            r = rpc("eth_getLogs", [{"address":addr,"fromBlock":hex(a),"toBlock":hex(b),"topics":[t0,t1]}])
            if "result" in r: return (a, b, r["result"], None)
            err = r.get("error")
        except Exception as e: err = str(e)
        time.sleep(1+k)
    return (a, b, None, str(err))
starts = list(range(lo, hi+1, ch))
logs, covered, gaps = [], [], []
with cf.ThreadPoolExecutor(16) as ex:
    for a, b, res, err in ex.map(get, starts):
        if res is None: gaps.append([a, b, err])
        else: covered.append([a, b]); logs += res
covered.sort()
# contiguity check of covered ranges
cont = all(covered[i][1]+1 == covered[i+1][0] for i in range(len(covered)-1)) and covered and covered[0][0]==lo and covered[-1][1]==hi
json.dump({"url":url,"from":lo,"to":hi,"chunk":ch,"chunks":len(starts),"gaps":gaps,"contiguous":bool(cont),"logs":logs}, open(out,"w"))
print("chunks", len(starts), "gaps", len(gaps), "contiguous", bool(cont), "logs", len(logs))
