"""Absence check that does not rest on eth_getLogs: every Monad header in [from, to] is fetched, its hash is recomputed
from its RLP (so the bloom is bound to the hash), parentHash is checked against the hash of the header before it, and
the logs bloom is tested for the three items a Swap log of the pool must set (PoolManager address, Swap topic, pool id).
A bloom has no false negatives, so a block whose bloom lacks one of the nine bits holds no such log.
BLOOMFAULT=1 flips one bloom bit of every 1000th header before hashing; the hash check must then fail there.
Usage: monadbloom.py <from> <to> <out.jsonl> <summary.json> [threads]"""
import sys, json, os, subprocess, threading, queue, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpc import batch
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
a, b, outp, summ = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]
nt = int(sys.argv[5]) if len(sys.argv) > 5 else 3
URLS = ['https://rpc.monad.xyz', 'https://rpc1.monad.xyz']
FAULT = os.environ.get('BLOOMFAULT') == '1'
kp = subprocess.Popen([W + '/build/keccak256'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1); klock = threading.Lock()
def keccak_many(hexes):
    with klock:
        kp.stdin.write('\n'.join(hexes) + '\n'); kp.stdin.flush()
        return [kp.stdout.readline().strip() for _ in hexes]
PM = '188d586ddcf52439676ca21a244753fa19f9ea8e'
SWAP = '40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
POOL = 'e61e66129b20fb39c91c4628ae4d32a4eda6f4732addeea15eed5d9144510e8e'
def bits(item_hex):
    h = bytes.fromhex(keccak_many([item_hex])[0]); return [((h[i] << 8) | h[i + 1]) & 2047 for i in (0, 2, 4)]
NEED = {'pm': bits(PM), 'swap': bits(SWAP), 'pool': bits(POOL)}
def has(bloom, bs): return all(bloom[255 - x // 8] >> (x % 8) & 1 for x in bs)
def rl(bs):
    if len(bs) == 1 and bs[0] < 0x80: return bs
    if len(bs) < 56: return bytes([0x80 + len(bs)]) + bs
    n = len(bs).to_bytes((len(bs).bit_length() + 7) // 8, 'big'); return bytes([0xb7 + len(n)]) + n + bs
def num(h):
    v = int(h, 16); return rl(v.to_bytes((v.bit_length() + 7) // 8, 'big'))
def hx(h): return rl(bytes.fromhex(h[2:]))
def header_rlp(h, flip):
    bloom = bytearray(bytes.fromhex(h['logsBloom'][2:]))
    if flip: bloom[17] ^= 4
    f = [hx(h['parentHash']), hx(h['sha3Uncles']), hx(h['miner']), hx(h['stateRoot']), hx(h['transactionsRoot']), hx(h['receiptsRoot']), rl(bytes(bloom)), num(h['difficulty']),
         num(h['number']), num(h['gasLimit']), num(h['gasUsed']), num(h['timestamp']), hx(h['extraData']), hx(h['mixHash']), hx(h['nonce'])]
    for k, enc in (('baseFeePerGas', num), ('withdrawalsRoot', hx), ('blobGasUsed', num), ('excessBlobGas', num), ('parentBeaconBlockRoot', hx), ('requestsHash', hx)):
        if h.get(k) is not None: f.append(enc(h[k]))
    body = b''.join(f); n = len(body).to_bytes((len(body).bit_length() + 7) // 8, 'big')
    return (bytes([0xf7 + len(n)]) + n + body).hex()
done = set()
if os.path.exists(outp):
    for l in open(outp): done.add(int(l.split()[0]))
q = queue.Queue(); lock = threading.Lock(); f = open(outp, 'a')
for s in range(a, b + 1, 50):
    if s not in done: q.put(s)
def work(ti):
    while True:
        try: s = q.get_nowait()
        except queue.Empty: return
        e = min(b, s + 49); r = None
        for k in range(8):
            try:
                r = batch(URLS[(ti + k) % len(URLS)], [('eth_getBlockByNumber', [hex(n), False]) for n in range(s, e + 1)], 60)
                if all(x.get('result') for x in r): break
                r = None
            except Exception as ex: time.sleep(1.0 + k)
        if r is None: continue
        hs = [x['result'] for x in r]
        digs = keccak_many([header_rlp(h, FAULT and int(h['number'], 16) % 1000 == 0) for h in hs])
        lines = []
        for h, dg in zip(hs, digs):
            bl = bytes.fromhex(h['logsBloom'][2:])
            flags = '%d%d%d' % (has(bl, NEED['pm']), has(bl, NEED['swap']), has(bl, NEED['pool']))
            lines.append('%d %s %s %d %s %d' % (int(h['number'], 16), h['hash'], h['parentHash'], dg == h['hash'][2:], flags, len(h['transactions'])))
        with lock: f.write('%d chunk\n' % s + '\n'.join(lines) + '\n'); f.flush()
ts = [threading.Thread(target=work, args=(i,)) for i in range(nt)]
[t.start() for t in ts]; [t.join() for t in ts]
f.close()
H = {}
for l in open(outp):
    p = l.split()
    if len(p) == 6: H[int(p[0])] = p
missing = [n for n in range(a, b + 1) if n not in H]
badhash = [n for n, p in H.items() if p[3] != '1']
badlink = [n for n in range(a + 1, b + 1) if n in H and n - 1 in H and H[n][2] != H[n - 1][1]]
cand = sorted(n for n, p in H.items() if p[4] == '111')
json.dump({'from': a, 'to': b, 'headers': len(H), 'missing': len(missing), 'missingFirst': missing[:10], 'hashRecomputeFailed': len(badhash), 'hashRecomputeFailedFirst': sorted(badhash)[:10],
           'parentLinkBroken': len(badlink), 'firstHash': H[a][1] if a in H else None, 'lastHash': H[b][1] if b in H else None,
           'blocksWithAllNineBits': cand, 'blocksWithPmBits': sum(1 for p in H.values() if p[4][0] == '1'), 'blocksWithSwapBits': sum(1 for p in H.values() if p[4][1] == '1'),
           'blocksWithPoolBits': sum(1 for p in H.values() if p[4][2] == '1'), 'bloomBits': NEED, 'fault': FAULT}, open(summ, 'w'), indent=1)
print(open(summ).read()[:1500])
