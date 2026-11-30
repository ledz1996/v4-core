"""R2: tools/opdiff/pyevm.py against a go-ethereum node, instruction by instruction, on the
PoolManager runtime. For each generated script the node's debug_traceCall struct log
(state overrides only, nothing is sent) is compared with the pyevm.py trace at every
step: call depth, pc, opcode and the whole stack. The word GAS pushes is taken from the
node's trace. The final output is also compared with eth_call on a reth node.
Usage: python3 r2_trace.py <out.json> <firstSeed> <count> [maxSteps]"""
import json, sys, time, hashlib
import pmgen, pmworld as p, pyevm_feed
from rpclib import rpc, build, head
from r2_probe import overrides
GETH = 'https://docs-demo.quiknode.pro'
RETH = 'https://eth-mainnet.public.blastapi.io'


def world(mod, g):
    W = mod.World(p.codes(), dict(p.PRESET_BALANCE)); W.storage.update(p.PRESET_STORAGE)
    for s_, v in g['hookSlots'].items(): W.storage[(p.HOOK_DELTA, s_)] = v
    for a in p.TOK.values(): W.storage[(a, p.PM)] = 10 ** 30
    return W


def py_run(mod, g, data, feed=None, trace=True, max_steps=None):
    W = world(mod, g); W.max_steps = max_steps
    if trace: W.trace = []; W.trace_stack = 5000
    W.gas_feed = list(feed) if feed else None
    ok, ret = W.call(p.EOA, p.DRV, 0, data, False, 0)
    return W, ok, ret


def compare(mod, g, data, blk):
    tx = {'from': '0x%040x' % p.EOA, 'to': '0x%040x' % p.DRV, 'data': '0x' + data.hex()}
    r = rpc(GETH, 'debug_traceCall', [tx, hex(blk), {'stateOverrides': overrides(g), 'disableStorage': True}], timeout=240)
    if 'error' in r: return {'error': str(r['error'])[:200]}
    logs = r['result']['structLogs']
    feed = [int(logs[i + 1]['stack'][-1], 16) for i, l in enumerate(logs[:-1]) if l['op'] == 'GAS']
    W, ok, ret = py_run(mod, g, data, feed)
    tr = W.trace
    first = None
    for i in range(min(len(tr), len(logs))):
        d, pc, op, st = tr[i]; l = logs[i]
        name = mod.NAMES.get(op, 'opcode %#x not defined' % op)
        if d + 1 != l['depth'] or pc != l['pc'] or name != l['op'] or list(st) != [int(x, 16) for x in l.get('stack') or []]:
            first = {'step': i, 'py': [d + 1, pc, name, [hex(x) for x in st[-6:]]], 'node': [l['depth'], l['pc'], l['op'], (l.get('stack') or [])[-6:]]}
            break
    if first is None and len(tr) != len(logs): first = {'step': min(len(tr), len(logs)), 'lengths': [len(tr), len(logs)]}
    rv = bytes.fromhex(r['result']['returnValue'].removeprefix('0x'))
    h = hashlib.sha256(repr([(d + 1, pc, op, st) for d, pc, op, st in tr]).encode()).hexdigest()
    rr = rpc(RETH, 'eth_call', [tx, 'latest', overrides(g)])
    reth = bytes.fromhex(rr['result'][2:]) if 'result' in rr else None
    ops = {}
    for d, pc, op, st in tr:
        ops[mod.NAMES.get(op, hex(op))] = ops.get(mod.NAMES.get(op, hex(op)), 0) + 1
    return {'steps': len(tr), 'nodeSteps': len(logs), 'firstDivergence': first, 'returnEqualGeth': rv == ret and (not r['result']['failed']) == ok,
            'returnEqualReth': reth == ret, 'traceSha256': h, 'gasWords': len(feed), 'ops': ops, 'pmPcs': sorted(W.cover.get(p.PM, ())),
            'branches': sorted((pc, sorted(v)) for (a, pc), v in W.branches.items() if a == p.PM), 'returnSha256': hashlib.sha256(ret).hexdigest(), 'unlockOk': int.from_bytes(ret[:32], 'big')}


def main(out, first, count, max_steps=30000):
    mod, sha = pyevm_feed.load()
    gb = build(GETH); rb = build(RETH); blk, bh, _ = head(GETH)
    rep = {'pyevmSha256': sha, 'geth': {'url': GETH, 'build': gb, 'block': blk, 'blockHash': bh}, 'reth': {'url': RETH, 'build': rb}, 'scripts': [], 'skippedTooLong': []}
    pcs = set(); br = {}; ops = {}
    seed = first
    while len(rep['scripts']) < count:
        g = pmgen.gen(seed); seed += 1
        dry = p.script(g['items'] + g['probes'], False)
        W, ok, ret = py_run(mod, g, dry, trace=False)
        if W.steps > max_steps: rep['skippedTooLong'].append(g['seed']); continue
        buf = p.parse_buffer(ret[32:])
        deltas = [int.from_bytes(b[-32:], 'big') for _, b in buf[-len(g['curs']):]]
        deltas = [d - (1 << 256) if d >> 255 else d for d in deltas]
        variants = [('unsettled', dry), ('settled', p.script(g['items'] + pmgen.settlement(g['curs'], deltas), True))]
        for name, data in variants:
            res = compare(mod, g, data, blk)
            if 'error' not in res:
                pcs |= set(res.pop('pmPcs'))
                for pc, v in res.pop('branches'): br.setdefault(pc, set()).update(v)
                for k, v in res.pop('ops').items(): ops[k] = ops.get(k, 0) + v
            res.update({'seed': g['seed'], 'variant': name, 'items': len(g['items'])})
            rep['scripts'].append(res)
            print(g['seed'], name, {k: res.get(k) for k in ('steps', 'firstDivergence', 'returnEqualGeth', 'returnEqualReth', 'error')}, flush=True)
            time.sleep(0.4)
        rep['summary'] = {'scripts': len(rep['scripts']), 'steps': sum(s.get('steps', 0) for s in rep['scripts']),
                          'divergences': sum(1 for s in rep['scripts'] if s.get('firstDivergence')), 'errors': sum(1 for s in rep['scripts'] if 'error' in s),
                          'returnMismatchGeth': sum(1 for s in rep['scripts'] if s.get('returnEqualGeth') is False),
                          'returnMismatchReth': sum(1 for s in rep['scripts'] if s.get('returnEqualReth') is False),
                          'unlockReturnedNormally': sum(1 for s in rep['scripts'] if s.get('unlockOk') == 1), 'pmPcsExecuted': len(pcs), 'pmJumpisSeen': len(br), 'pmJumpisBothWays': sum(1 for v in br.values() if len(v) == 2), 'ops': ops}
        json.dump(rep, open(out, 'w'), indent=1)
    print(json.dumps({k: v for k, v in rep['summary'].items() if k != 'ops'}))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), *(int(x) for x in sys.argv[4:]))
