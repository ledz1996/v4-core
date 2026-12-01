"""Route C, Swap logs: debug_traceCall (callTracer, withLog) of the same eth_call as routeC.py, where the endpoint allows it.
The Swap log data of each swap is hashed and compared with the log data forge recorded (route D). Usage: routeC_logs.py <out.json>"""
import sys, json, hashlib, time
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/041/theme-canary-values-and-symbolic-bounds.work/scripts')
import pmdiff as P
from evm import rpc, keccak
import routeC as RC
SWAP = '0x' + keccak(b'Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)').hex()
res = []
for cid, url in RC.EPS:
    rec = {'chainId': cid, 'url': url}
    try:
        rec['before'] = rpc(url, 'web3_clientVersion', [], timeout=30)
        hb = rpc(url, 'eth_getBlockByNumber', ['latest', False], timeout=30); rec['block'] = int(hb['number'], 16); rec['blockHash'] = hb['hash']
        P.PM = RC.N[cid]['poolManager']; drv = P.driver(); rec['seq'] = {}
        for s in RC.SEQ:
            pid, calls, fee = RC.build(*RC.SEQ[s])
            data = b''.join(RC.item(c) for _, c in calls) + b'\0\0'
            t = rpc(url, 'debug_traceCall', [{'to': P.DRV, 'data': '0x' + data.hex(), 'gas': hex(25_000_000)}, hb['number'],
                    {'tracer': 'callTracer', 'tracerConfig': {'withLog': True}, 'stateOverrides': {P.DRV: {'code': '0x' + drv.hex()}}}], timeout=120)
            logs = []
            def walk(n):
                for l in n.get('logs', []) or []:
                    if l['topics'][0] == SWAP: logs.append(l)
                for c in n.get('calls', []) or []: walk(c)
            walk(t)
            rec['seq'][s] = [{'data': l['data'], 'keccak': '0x' + keccak(bytes.fromhex(l['data'][2:])).hex(), 'poolIdTopic': l['topics'][1]} for l in logs]
            time.sleep(0.3)
        rec['after'] = rpc(url, 'web3_clientVersion', [], timeout=30)
    except Exception as e:
        rec['err'] = str(e)[:200]
    print(cid, url.split('/')[2], rec.get('err'), {k: [x['keccak'][:14] for x in v] for k, v in rec.get('seq', {}).items()}, flush=True)
    res.append(rec)
json.dump(res, open(sys.argv[1], 'w'), indent=1)
