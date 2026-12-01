"""Builds world and scenario files for the cycle 27 harness (cycles/027/theme-monad-engine-agreement.work/build/0.16.7/hxf,
monad v0.16.7 source compiled here with clang: Monad's interpreter and Monad's native compiler with the real runtime) and
parses its dump. The harness account that sends the transaction is its own router: PoolManager.unlock calls back into it and
it runs a script of calls. Calldata encoding is written here from the ABI in src/interfaces/IPoolManager.sol."""
import sys, os, json, subprocess, re, hashlib
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/user/v4-core/research/network-risk/tools/opdiff')
from evm import keccak
HXF = '/home/user/v4-core/research/network-risk/cycles/027/theme-monad-engine-agreement.work/build/0.16.7/hxf'
HXFCOV = HXF + 'cov'
PM = 0x188d586ddcf52439676ca21a244753fa19f9ea8e
ROUTER = 0x00000000000000000000000000000000000a11ce
C1 = 0xee8c0e9f1bffb4eb878d8f15f368a02a35481242
M = (1 << 256) - 1
RUNTIME = open(os.path.join(W, 'raw', 'pm-runtime-143.hex')).read().strip()[2:]
def w(x): return (x & M).to_bytes(32, 'big')
def sel(s): return keccak(s.encode())[:4]
KEYT = '(address,address,uint24,int24,address)'
S_UNLOCK = sel('unlock(bytes)'); S_INIT = sel(f'initialize({KEYT},uint160)')
S_MOD = sel(f'modifyLiquidity({KEYT},(int24,int24,int256,bytes32),bytes)')
S_SWAP = sel(f'swap({KEYT},(bool,int256,uint160),bytes)'); S_DONATE = sel(f'donate({KEYT},uint256,uint256,bytes)')
S_EXTSLOAD = sel('extsload(bytes32)'); S_EXTTLOAD = sel('exttload(bytes32)')
def keyw(c0, c1, fee, ts): return w(c0) + w(c1) + w(fee) + w(ts) + w(0)
def pid(c0, c1, fee, ts): return keccak(keyw(c0, c1, fee, ts))
def pslot(i, k): return (int.from_bytes(keccak(i + w(6)), 'big') + k) & M
def c_init(k, price): return S_INIT + k + w(price)
def c_mod(k, lo, hi, d, salt=0): return S_MOD + k + w(lo) + w(hi) + w(d) + w(salt) + w(0x140) + w(0)
def c_swap(k, zfo, amt, lim): return S_SWAP + k + w(int(zfo)) + w(amt) + w(lim) + w(0x120) + w(0)
def c_donate(k, a0, a1): return S_DONATE + k + w(a0) + w(a1) + w(0x100) + w(0)
def c_ext(slot): return S_EXTSLOAD + w(slot)
def step(to, data, value=0, gas=30_000_000): return to.to_bytes(20, 'big') + w(value) + gas.to_bytes(8, 'big') + len(data).to_bytes(4, 'big') + data
def close(cur): return step(0xffff, cur.to_bytes(20, 'big'))
def unlock(script): return S_UNLOCK + w(0x20) + w(len(script)) + script + b'\0' * (-len(script) % 32)
def world(storage=None, tok_pm=1 << 200, bal_pm=1 << 200):
    L = ['code %040x %s' % (PM, RUNTIME), 'token %040x' % C1, 'tok %040x %040x %x' % (C1, ROUTER, 1 << 250), 'tok %040x %040x %x' % (C1, PM, tok_pm),
         'bal %040x %064x' % (ROUTER, 1 << 250), 'bal %040x %064x' % (PM, bal_pm)]
    for k, v in (storage or {}).items(): L.append('st %040x %064x %064x' % (PM, k, v))
    return '\n'.join(L) + '\n'
def scen(name, script): return 'SCEN %s\nTX %040x %040x 00 150000000 %s\n' % (name, ROUTER, PM, unlock(script).hex())
def parse(txt):
    """harness -v output -> list of {name, same, interp: {...}, native: {...}}"""
    res = []; cur = None; side = None
    for line in txt.split('\n'):
        mm = re.match(r'^(SAME|DIFF) (\S+)', line)
        if mm: cur = {'name': mm.group(2), 'same': mm.group(1) == 'SAME', 'interp': [], 'native': []}; res.append(cur); side = None; continue
        if line.startswith('--- interp'): side = 'interp'; continue
        if line.startswith('--- native'): side = 'native'; continue
        if cur is not None and side and line.strip(): cur[side].append(line.strip())
    return res
def fields(lines):
    """one engine's dump -> steps (status, out), tx, storage of the PoolManager, logs"""
    d = {'steps': [], 'st': {}, 'tst': {}, 'logs': [], 'tx': None, 'bal': {}, 'tok': {}}
    for l in lines:
        p = l.split()
        if p[0] in ('step', 'close'):
            kv = dict(x.split('=', 1) for x in p[2:] if '=' in x); d['steps'].append((p[0], kv.get('status'), kv.get('out', ''), int(kv.get('gasleft', 0))))
        elif p[0] == 'tx':
            kv = dict(x.split('=', 1) for x in p[2:] if '=' in x); d['tx'] = (kv.get('status'), kv.get('out', ''), int(kv.get('gasleft', 0)))
        elif p[0] == 'st': d['st'][int(p[2], 16)] = int(p[3], 16)
        elif p[0] == 'tst': d['tst'][int(p[2], 16)] = int(p[3], 16)
        elif p[0] == 'bal': d['bal'][int(p[1], 16)] = int(p[2], 16)
        elif p[0] == 'tok': d['tok'][(int(p[1], 16), int(p[2], 16))] = int(p[3], 16)
        elif p[0] == 'log': d['logs'].append(p[1:])
    return d
def run(worldtxt, scentxt, tag, cov=None, keep=False):
    tmp = os.path.join(W, 'out', 'tmp'); os.makedirs(tmp, exist_ok=True)
    wf = os.path.join(tmp, 'w-%s.txt' % tag); sf = os.path.join(tmp, 's-%s.txt' % tag)
    open(wf, 'w').write(worldtxt); open(sf, 'w').write(scentxt)
    env = dict(os.environ)
    if cov: env['HX_COVOUT'] = cov; env['HX_COVTMP'] = tmp
    p = subprocess.run([HXFCOV if cov else HXF, wf, sf, '-v'], capture_output=True, text=True, env=env)
    if not keep: os.remove(wf); os.remove(sf)
    if p.returncode != 0: raise RuntimeError('harness rc %d: %s' % (p.returncode, p.stderr[-500:]))
    return p.stdout
