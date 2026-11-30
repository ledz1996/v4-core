# Verifier's library: hand-assembled driver, ABI encoding, pool state reader. Own code only.
import json, subprocess, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import rpc
from keccak import keccak256
PM = '0x188d586ddcf52439676ca21a244753fa19f9ea8e'
DRIVER = '0x7e57000000000000000000000000000000000001'
B = 126727302
BH = hex(B)
SEL = {'unlock': '48c89491', 'initialize': '6276cbbe', 'modifyLiquidity': '5a6bcfda', 'swap': 'f3cd914c',
       'donate': '234266d7', 'extsload': '1e2eaeaf', 'extsloadN': 'dbd035ff'}
OPS = {'STOP':0x00,'ADD':0x01,'SUB':0x03,'LT':0x10,'EQ':0x14,'ISZERO':0x15,'SHR':0x1c,'CALLER':0x33,'CALLDATALOAD':0x35,
       'CALLDATASIZE':0x36,'CALLDATACOPY':0x37,'RETURNDATASIZE':0x3d,'RETURNDATACOPY':0x3e,'POP':0x50,'MLOAD':0x51,
       'MSTORE':0x52,'JUMP':0x56,'JUMPI':0x57,'GAS':0x5a,'JUMPDEST':0x5b,'PUSH0':0x5f,'DUP1':0x80,'DUP3':0x82,
       'CALL':0xf1,'RETURN':0xf3,'REVERT':0xfd}
def assemble(src):
    toks = src.split(); out = bytearray(); labels = {}; fix = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t.endswith(':'):
            labels[t[:-1]] = len(out); out.append(OPS['JUMPDEST'])
        elif t.startswith('PUSH') and t != 'PUSH0':
            nb = int(t[4:]); arg = toks[i+1]; i += 1
            out.append(0x5f + nb)
            if arg.startswith('@'):
                fix.append((len(out), arg[1:], nb)); out += b'\0' * nb
            else:
                out += int(arg, 16).to_bytes(nb, 'big')
        else:
            out.append(OPS[t])
        i += 1
    for pos, lab, nb in fix:
        out[pos:pos+nb] = labels[lab].to_bytes(nb, 'big')
    return bytes(out)
def driver_code(pm=PM):
    a = pm[2:]
    return assemble(f'''
      CALLER PUSH20 {a} EQ PUSH2 @cb JUMPI
      CALLDATASIZE PUSH0 PUSH0 CALLDATACOPY
      PUSH0 PUSH0 CALLDATASIZE PUSH0 PUSH0 PUSH20 {a} GAS CALL POP
      RETURNDATASIZE PUSH0 PUSH0 RETURNDATACOPY
      RETURNDATASIZE PUSH0 RETURN
    cb:
      PUSH1 44 PUSH0 MSTORE
      PUSH1 60 PUSH1 20 MSTORE
      PUSH1 24 CALLDATALOAD PUSH1 44 ADD PUSH1 40 MSTORE
    loop:
      PUSH1 40 MLOAD PUSH0 MLOAD LT ISZERO PUSH2 @done JUMPI
      PUSH0 MLOAD CALLDATALOAD PUSH1 f0 SHR
      DUP1 PUSH0 MLOAD PUSH1 02 ADD PUSH1 20 MLOAD CALLDATACOPY
      PUSH0 PUSH0 DUP3 PUSH1 20 MLOAD PUSH0 PUSH20 {a} GAS CALL
      PUSH1 20 MLOAD MSTORE
      RETURNDATASIZE PUSH1 20 MLOAD PUSH1 20 ADD MSTORE
      RETURNDATASIZE PUSH0 PUSH1 20 MLOAD PUSH1 40 ADD RETURNDATACOPY
      PUSH1 20 MLOAD PUSH1 40 ADD RETURNDATASIZE ADD PUSH1 20 MSTORE
      PUSH0 MLOAD ADD PUSH1 02 ADD PUSH0 MSTORE
      PUSH2 @loop JUMP
    done:
      PUSH1 60 PUSH1 20 MLOAD SUB PUSH1 60 REVERT
    ''')
M256 = (1 << 256) - 1
def w(x):
    if isinstance(x, str): x = int(x, 16)
    return (x & M256).to_bytes(32, 'big')
def key_words(key):  # (currency0, currency1, fee, tickSpacing, hooks)
    return b''.join(w(v) for v in key)
def pool_id(key): return keccak256(key_words(key))
def c_initialize(key, sp): return bytes.fromhex(SEL['initialize']) + key_words(key) + w(sp)
def c_modify(key, lo, hi, dl, salt=0):
    return bytes.fromhex(SEL['modifyLiquidity']) + key_words(key) + w(lo) + w(hi) + w(dl) + w(salt) + w(0x140) + w(0)
def c_swap(key, zfo, amount, limit):
    return bytes.fromhex(SEL['swap']) + key_words(key) + w(1 if zfo else 0) + w(amount) + w(limit) + w(0x120) + w(0)
def c_donate(key, a0, a1):
    return bytes.fromhex(SEL['donate']) + key_words(key) + w(a0) + w(a1) + w(0x100) + w(0)
def c_extsload(slot): return bytes.fromhex(SEL['extsload']) + w(slot)
def pool_slot(pid): return int.from_bytes(keccak256(pid + w(6)), 'big')
def tick_slot(pid, tick): return int.from_bytes(keccak256(w(tick) + w(pool_slot(pid) + 4)), 'big')
def bitmap_slot(pid, wp): return int.from_bytes(keccak256(w(wp) + w(pool_slot(pid) + 5)), 'big')
def state_reads(pid):
    s = pool_slot(pid)
    return [c_extsload(s), c_extsload(s + 3), c_extsload(s + 1), c_extsload(s + 2)]
def unlock_calldata(calls):
    data = b''.join(len(c).to_bytes(2, 'big') + c for c in calls)
    pad = (-len(data)) % 32
    return bytes.fromhex(SEL['unlock']) + w(0x20) + w(len(data)) + data + b'\0' * pad
def parse(ret):
    b = bytes.fromhex(ret[2:]); out = []; p = 0
    while p < len(b):
        ok = int.from_bytes(b[p:p+32], 'big'); n = int.from_bytes(b[p+32:p+64], 'big')
        out.append((ok, b[p+64:p+64+n].hex())); p += 64 + n
    return out
def run_calls(ep, calls, block=BH, overrides=None, frm=None, gas=None):
    ov = {DRIVER: {'code': '0x' + driver_code().hex()}}
    if overrides: ov.update(overrides)
    tx = {'to': DRIVER, 'data': '0x' + unlock_calldata(calls).hex()}
    if frm: tx['from'] = frm
    if gas: tx['gas'] = hex(gas)
    import time
    for attempt in range(8):
        r = rpc.call(ep, 'eth_call', [tx, block, ov])
        m = str((r.get('error') or {}).get('message', ''))
        if 'rate limit' in m or 'Too many' in m or 'transport' in m: time.sleep(11); continue
        break
    if 'result' in r: return parse(r['result']), None
    return None, r.get('error')
def sgn(x, bits=256):
    return x - (1 << bits) if x >> (bits - 1) else x
