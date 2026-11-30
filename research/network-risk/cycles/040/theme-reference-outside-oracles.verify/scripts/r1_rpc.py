"""R1, route b: the battery dispatcher and calldata sent by eth_call with a code
override to Ethereum nodes; every returned word compared with the battery's expected
word. The runner is written for this verification; the dispatcher bytes, the vectors
and the expected words are the inputs under test (battery.py, targeted.py).
Usage: python3 r1_rpc.py <out.json> <url> [url ...]"""
import sys, os, json, hashlib, concurrent.futures as cf
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'tools', 'opdiff')
sys.path.insert(0, T)
import battery, targeted
from rpclib import rpc, build, head
STUB = '0x00000000000000000000000000000000000c0de5'

def one(url, blk, code, batch):
    data = battery.encode(batch)
    r = rpc(url, 'eth_call', [{'to': STUB, 'data': '0x' + data.hex()}, hex(blk), {STUB: {'code': '0x' + code.hex()}}])
    if 'error' in r: return None, str(r['error'])[:200]
    res = bytes.fromhex(r['result'][2:])
    exp = battery.expected(batch, data)
    if len(res) != 32 * len(batch): return None, f'length {len(res)}'
    bad = []
    for k, (t, e) in enumerate(zip(batch, exp)):
        got = int.from_bytes(res[32 * k:32 * k + 32], 'big')
        if got != e: bad.append({'op': t[0], 'a': hex(t[1]), 'b': hex(t[2]), 'c': hex(t[3]), 'got': hex(got), 'want': hex(e)})
    return bad, None

def main(out, urls):
    code = battery.dispatcher(); V = battery.vectors() + targeted.vectors()
    batches = [V[i:i + 500] for i in range(0, len(V), 500)]
    rep = {'dispatcherSha256': hashlib.sha256(code).hexdigest(), 'vectors': len(V), 'results': []}
    for url in urls:
        b = build(url); num, h, _ = head(url)
        bad = []; errs = []; ran = 0
        with cf.ThreadPoolExecutor(3) as ex:
            for batch, (bd, err) in zip(batches, ex.map(lambda bt: one(url, num, code, bt), batches)):
                if err: errs.append(err)
                else: bad += bd; ran += len(batch)
        per = {}
        rep['results'].append({'url': url, 'build': b, 'block': num, 'blockHash': h, 'ran': ran, 'mismatchCount': len(bad), 'mismatches': bad[:50], 'errors': errs[:10], 'errorCount': len(errs)})
        print(url, b, num, 'ran', ran, 'mismatches', len(bad), 'errors', len(errs), errs[:1], flush=True)
        json.dump(rep, open(out, 'w'), indent=1)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
