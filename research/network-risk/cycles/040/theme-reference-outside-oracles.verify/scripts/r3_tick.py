"""R3, part 1: the solc output of src/libraries/TickMath.sol (out/TickMathTest.sol, a wrapper
with getSqrtPriceAtTick and getTickAtSqrtPrice) executed by Ethereum nodes through eth_call
with code overrides, compared with tools/opdiff/v4math.py.
Usage: python3 r3_tick.py <out.json> <url> sqrt|tick [step]"""
import sys, os, json, hashlib, concurrent.futures as cf
import sha3
from asm import asm
from rpclib import rpc, build, head
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')
sys.path.insert(0, os.path.join(ROOT, 'tools', 'opdiff'))
import v4math
REPO = os.path.join(ROOT, '..', '..')
ART = json.load(open(os.path.join(REPO, 'out', 'TickMathTest.sol', 'TickMathTest.json')))
WRAP = 0x00000000000000000000000000000000717c0001
SWEEP = 0x00000000000000000000000000000000717c0002
MARK = 1 << 255
M = (1 << 256) - 1


def source_check():
    md = json.loads(ART['rawMetadata']); res = {}
    for path, info in md['sources'].items():
        res[path] = sha3.keccak_256(open(os.path.join(REPO, path), 'rb').read()).hexdigest() == info['keccak256'][2:]
    return {'compiler': md['compiler']['version'], 'evmVersion': md['settings'].get('evmVersion'), 'viaIR': md['settings'].get('viaIR'),
            'optimizerRuns': md['settings']['optimizer'].get('runs'), 'sourceHashesEqualRepositoryFiles': res}


def sweeper():
    return asm(f'''
      #0 CALLDATALOAD #0 MSTORE
      #32
    :loop
      DUP1 CALLDATASIZE GT ISZERO @done JUMPI
      DUP1 CALLDATALOAD #4 MSTORE
      #1 #255 SHL #0x40 MSTORE
      #32 #0x40 #36 #0 #20:{WRAP} GAS STATICCALL
      ISZERO @fail JUMPI
      RETURNDATASIZE #32 GT @fail JUMPI
      @store JUMP
    :fail
      #1 #255 SHL #0x40 MSTORE
    :store
      #0x40 MLOAD DUP2 #0x1000 ADD MSTORE
      #32 ADD
      @loop JUMP
    :done
      POP #32 CALLDATASIZE SUB #0x1020 RETURN
    ''')


def call(url, blk, selector, args):
    data = selector + bytes(28) + b''.join((a & M).to_bytes(32, 'big') for a in args)
    ov = {'0x%040x' % WRAP: {'code': ART['deployedBytecode']['object']}, '0x%040x' % SWEEP: {'code': '0x' + sweeper().hex()}}
    r = rpc(url, 'eth_call', [{'to': '0x%040x' % SWEEP, 'data': '0x' + data.hex(), 'gas': hex(45_000_000)}, hex(blk), ov], timeout=120)
    if 'error' in r: raise RuntimeError(str(r['error'])[:200])
    out = bytes.fromhex(r['result'][2:])
    assert len(out) == 32 * len(args), len(out)
    return [int.from_bytes(out[i:i + 32], 'big') for i in range(0, len(out), 32)]


def want_sqrt(t):
    try: return v4math.get_sqrt_price_at_tick(t)
    except v4math.Revert: return MARK


def want_tick(p):
    try: return v4math.get_tick_at_sqrt_price(p) & M
    except v4math.Revert: return MARK


def main(out, url, mode, step=1):
    b = build(url); blk, bh, _ = head(url)
    sel_s = bytes.fromhex(ART['methodIdentifiers']['getSqrtPriceAtTick(int24)']); sel_t = bytes.fromhex(ART['methodIdentifiers']['getTickAtSqrtPrice(uint160)'])
    if mode == 'sqrt':
        args = list(range(-887272, 887273, step)) + [-887273, 887273, -887274, 887274, -(1 << 23), (1 << 23) - 1]
        sel, want = sel_s, want_sqrt
    else:
        ticks = sorted(set(list(range(-887272, 887273, step)) + list(range(-887272, -887272 + 300)) + list(range(887272 - 300, 887273)) + list(range(-300, 301))))
        args = []
        for t in ticks:
            p = v4math.get_sqrt_price_at_tick(t); args += [p - 1, p, p + 1]
        args += [0, 1, 4295128738, 4295128739, 4295128740, v4math.MAX_SQRT_PRICE - 1, v4math.MAX_SQRT_PRICE, v4math.MAX_SQRT_PRICE + 1, (1 << 160) - 1]
        import random
        rnd = random.Random(40)
        for _ in range(20000):
            k = rnd.randrange(33, 161); args.append(rnd.getrandbits(k) | (1 << (k - 1)))
        sel, want = sel_t, want_tick
    chunks = [args[i:i + 4000] for i in range(0, len(args), 4000)]
    bad = []; n = 0; reverts = 0
    with cf.ThreadPoolExecutor(3) as ex:
        for ch, res in zip(chunks, ex.map(lambda c: call(url, blk, sel, c), chunks)):
            for a, got in zip(ch, res):
                w = want(a); n += 1; reverts += got == MARK
                if got != w: bad.append({'arg': a, 'got': hex(got), 'want': hex(w)})
    rep = {'url': url, 'build': b, 'block': blk, 'blockHash': bh, 'mode': mode, 'step': step, 'inputs': n, 'revertedOnNode': reverts, 'mismatchCount': len(bad), 'mismatches': bad[:40],
           'wrapperRuntimeSha256': hashlib.sha256(bytes.fromhex(ART['deployedBytecode']['object'][2:])).hexdigest(), 'source': source_check()}
    json.dump(rep, open(out, 'w'), indent=1)
    print(json.dumps({k: rep[k] for k in ('url', 'build', 'block', 'mode', 'inputs', 'revertedOnNode', 'mismatchCount')}), rep['source'])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], *(int(x) for x in sys.argv[4:]))
