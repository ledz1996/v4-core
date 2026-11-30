"""The world for the PoolManager replications: the runtime at a fresh address, a
driver, token stubs and hook stubs, and ABI encoders. Written for this verification."""
import json, os, sha3
from asm import asm

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')
M = (1 << 256) - 1
def keccak(b): return sha3.keccak_256(b).digest()
def w(x): return (x & M).to_bytes(32, 'big')

BUILD = json.load(open(os.path.join(ROOT, 'build', 'PoolManager.json')))
SEL = {k.split('(')[0] if k not in ('extsload(bytes32)', 'exttload(bytes32)') else k.split('(')[0]: None for k in BUILD['methodIdentifiers']}
SEL = {}
for k, v in BUILD['methodIdentifiers'].items():
    name = k.split('(')[0]
    if name in ('extsload', 'exttload') and k not in ('extsload(bytes32)', 'exttload(bytes32)'): continue
    if name == 'balanceOf': name = 'claimBalanceOf'
    if name == 'transfer': name = 'claimTransfer'
    SEL[name] = bytes.fromhex(v)
HOOKSEL = {k.split('(')[0]: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, '..', '..', 'out', 'IHooks.sol', 'IHooks.json')))['methodIdentifiers'].items()}
S_CB = bytes.fromhex('91dd7346')
assert keccak(b'unlockCallback(bytes)')[:4] == S_CB and keccak(b'unlock(bytes)')[:4] == SEL['unlock'] and keccak(b'settle()')[:4] == SEL['settle']
S_ERC_BAL = keccak(b'balanceOf(address)')[:4]; S_ERC_TR = keccak(b'transfer(address,uint256)')[:4]; S_ERC_MINT = keccak(b'mint(address,uint256)')[:4]
assert S_ERC_TR.hex() == 'a9059cbb'

PM = 0x00000000000000000000000000000000766d0a01
DRV = 0x00000000000000000000000000000000d7170a02
EOA = 0x000000000000000000000000000000000e0a0a03
SINK = 0x000000000000000000000000000000000beef004
TOK = {m: 0x00000000000000000000000000000000700c0000 + 0x100 * (m + 1) for m in range(8)}  # token stub per return mode
ALL10 = 0x3ff0  # the ten action flags, no return-delta flags
HOOK_OK = 0x00000000000000000000000000000000400c0000 | ALL10
HOOK_SHORT = 0x00000000000000000000000000000000400d0000 | ALL10  # returns 31 bytes
HOOK_WRONG = 0x00000000000000000000000000000000400e0000 | ALL10  # returns another selector
HOOK_REVERT = 0x00000000000000000000000000000000400f0000 | ALL10  # reverts with 36 bytes
HOOK_DELTA = 0x0000000000000000000000000000000040100000 | (1 << 7) | (1 << 6) | (1 << 3) | (1 << 2)  # swap hooks that return deltas


def runtime(addr=PM):
    rt = bytearray(bytes.fromhex(BUILD['runtime'].removeprefix('0x')))
    for refs in BUILD['immutableReferences'].values():
        for r in refs:
            rt[r['start']:r['start'] + r['length']] = addr.to_bytes(32, 'big')
    return bytes(rt)


def driver():
    return asm(f'''
      #0 CALLDATALOAD #224 SHR #4:0x91dd7346 EQ @cb JUMPI
      #4:0x{SEL['unlock'].hex()} #224 SHL #0 MSTORE
      #0x20 #4 MSTORE
      CALLDATASIZE #36 MSTORE
      CALLDATASIZE #0 #68 CALLDATACOPY
      #0 #0 CALLDATASIZE #68 ADD #0 #0 #20:{PM} GAS CALL
      #0 MSTORE
      RETURNDATASIZE #0 #32 RETURNDATACOPY
      RETURNDATASIZE #32 ADD #0 RETURN
    :cb
      #68 #0x3f00 MSTORE
      #0x4000 #0x3f20 MSTORE
    :loop
      #0x3f00 MLOAD CALLDATALOAD
      DUP1 #240 SHR
      DUP1 ISZERO @end JUMPI
      DUP1 #0x3f00 MLOAD #32 ADD #0 CALLDATACOPY
      #0 #0 DUP3 #0
      DUP6 #160 SHR #10:0xffffffffffffffffffff AND
      DUP7 #20:0xffffffffffffffffffffffffffffffffffffffff AND
      GAS CALL
      #0x3f20 MLOAD MSTORE
      RETURNDATASIZE #0x3f20 MLOAD #32 ADD MSTORE
      RETURNDATASIZE #0 #0x3f20 MLOAD #64 ADD RETURNDATACOPY
      #0x3f20 MLOAD #64 ADD RETURNDATASIZE ADD #0x3f20 MSTORE
      #0x3f00 MLOAD ADD #32 ADD #0x3f00 MSTORE
      POP
      @loop JUMP
    :end
      POP
      #232 SHR #0xff AND
      @ret JUMPI
      #0x4000 #0x3f20 MLOAD SUB #0x4000 REVERT
    :ret
      #0x20 #0x3fc0 MSTORE
      #0x4000 #0x3f20 MLOAD SUB
      DUP1 #0x3fe0 MSTORE
      #31 ADD #0x1f NOT AND
      #64 ADD #0x3fc0 RETURN
    ''')


def token(mode):
    """balanceOf(a) = sload(a); mint(a, n); transfer(to, n) moves without a balance check, then answers by mode."""
    tail = {0: '#1 #0 MSTORE #32 #0 RETURN', 1: 'STOP', 2: '#0 #0 MSTORE #32 #0 RETURN', 3: '#0xdeadbeef #0 MSTORE #4 #28 REVERT',
            4: '#1 #0 MSTORE #7 #32 MSTORE #64 #0 RETURN', 5: '#1 #0 MSTORE #31 #0 RETURN', 6: '#2 #0 MSTORE #32 #0 RETURN',
            7: '#1 #0 MSTORE #31 #1 RETURN'}[mode]
    return asm(f'''
      #0 CALLDATALOAD #224 SHR
      DUP1 #4:0x{S_ERC_BAL.hex()} EQ @bal JUMPI
      DUP1 #4:0x{S_ERC_TR.hex()} EQ @tr JUMPI
      DUP1 #4:0x{S_ERC_MINT.hex()} EQ @mint JUMPI
      STOP
    :bal
      #4 CALLDATALOAD SLOAD #0 MSTORE #32 #0 RETURN
    :mint
      #36 CALLDATALOAD #4 CALLDATALOAD SLOAD ADD #4 CALLDATALOAD SSTORE STOP
    :tr
      #36 CALLDATALOAD CALLER SLOAD SUB CALLER SSTORE
      #36 CALLDATALOAD #4 CALLDATALOAD SLOAD ADD #4 CALLDATALOAD SSTORE
      {tail}
    ''')


def hook(kind):
    sel_mask = '#4:0xffffffff #224 SHL'
    if kind == 'ok':  # selector word, 96 bytes for beforeSwap, 32 otherwise
        return asm(f'''#0 CALLDATALOAD {sel_mask} AND DUP1 #0 MSTORE
          #224 SHR #4:0x{HOOKSEL['beforeSwap'].hex()} EQ @bs JUMPI #32 #0 RETURN :bs #96 #0 RETURN''')
    if kind == 'short':
        return asm(f'#0 CALLDATALOAD {sel_mask} AND #0 MSTORE #31 #0 RETURN')
    if kind == 'wrong':
        return asm(f'#0 CALLDATALOAD {sel_mask} AND #1 #224 SHL XOR #0 MSTORE #96 #0 RETURN')
    if kind == 'revert':
        return asm('#0x08c379a0 #0 MSTORE #0x20 #32 MSTORE #36 #28 REVERT')
    if kind == 'delta':  # beforeSwap: (selector, specified delta = sload(0), unspecified = sload(1) packed, fee 0); afterSwap: (selector, sload(2))
        return asm(f'''#0 CALLDATALOAD {sel_mask} AND DUP1 #0 MSTORE
          #224 SHR #4:0x{HOOKSEL['beforeSwap'].hex()} EQ @bs JUMPI
          #2 SLOAD #32 MSTORE #64 #0 RETURN
        :bs #0 SLOAD #128 SHL #1 SLOAD #16:0xffffffffffffffffffffffffffffffff AND OR #32 MSTORE #96 #0 RETURN''')
    raise KeyError(kind)


def codes():
    c = {PM: runtime(), DRV: driver(), HOOK_OK: hook('ok'), HOOK_SHORT: hook('short'), HOOK_WRONG: hook('wrong'), HOOK_REVERT: hook('revert'), HOOK_DELTA: hook('delta')}
    for m, a in TOK.items(): c[a] = token(m)
    return c


# ---- ABI encoders for PoolManager calls ----
def key(c0, c1, fee, spacing, hooks=0): return w(c0) + w(c1) + w(fee) + w(spacing) + w(hooks)
def dyn(data): return w(len(data)) + data + bytes(-len(data) % 32)
def c_initialize(k, price): return SEL['initialize'] + k + w(price)
def c_modify(k, lo, hi, liq, salt=0, hook_data=b''): return SEL['modifyLiquidity'] + k + w(lo) + w(hi) + w(liq) + w(salt) + w(0x140) + dyn(hook_data)
def c_swap(k, zfo, amount, limit, hook_data=b''): return SEL['swap'] + k + w(int(zfo)) + w(amount) + w(limit) + w(0x120) + dyn(hook_data)
def c_donate(k, a0, a1, hook_data=b''): return SEL['donate'] + k + w(a0) + w(a1) + w(0x100) + dyn(hook_data)
def c_take(cur, to, amount): return SEL['take'] + w(cur) + w(to) + w(amount)
def c_settle(): return SEL['settle']
def c_settle_for(a): return SEL['settleFor'] + w(a)
def c_sync(cur): return SEL['sync'] + w(cur)
def c_mint(to, cid, amount): return SEL['mint'] + w(to) + w(cid) + w(amount)
def c_burn(frm, cid, amount): return SEL['burn'] + w(frm) + w(cid) + w(amount)
def c_clear(cur, amount): return SEL['clear'] + w(cur) + w(amount)
def c_extsload(slot): return SEL['extsload'] + w(slot)
def c_exttload(slot): return SEL['exttload'] + w(slot)
def c_claim_balance(owner, cid): return SEL['claimBalanceOf'] + w(owner) + w(cid)
def c_claim_transfer(to, cid, amount): return SEL['claimTransfer'] + w(to) + w(cid) + w(amount)
def c_set_protocol_fee(k, fee): return SEL['setProtocolFee'] + k + w(fee)
def c_collect(to, cur, amount): return SEL['collectProtocolFees'] + w(to) + w(cur) + w(amount)
def c_unlock(data): return SEL['unlock'] + w(0x20) + dyn(data)
def c_update_fee(k, fee): return SEL['updateDynamicLPFee'] + k + w(fee)
def t_mint(to, amount): return S_ERC_MINT + w(to) + w(amount)
def t_balance(a): return S_ERC_BAL + w(a)


def item(target, data, value=0):
    assert 0 < len(data) < 0x3000 and value < (1 << 80)
    return ((len(data) << 240) | (value << 160) | target).to_bytes(32, 'big') + data


def script(items, ret):
    """items: list of (target, calldata, value). ret: True ends with a normal return from the callback."""
    return b''.join(item(*it) for it in items) + ((int(ret) << 232).to_bytes(32, 'big'))


def parse_buffer(buf):
    out = []; p = 0
    while p + 64 <= len(buf):
        ok = int.from_bytes(buf[p:p + 32], 'big'); n = int.from_bytes(buf[p + 32:p + 64], 'big')
        out.append((ok, buf[p + 64:p + 64 + n])); p += 64 + n
    return out


SLOT_UNLOCKED = 0xc090fc4683624cfc3884e9d8de5eca132f2d0ec062aff75d43c0465d5ceeab23
SLOT_RESERVES = 0x1e0745a7db1623981f0b2a5d4232364c00787266eb75ad546f190e6cebe9bd95
SLOT_CURRENCY = 0x27e098c505d44ec3574004bca052aabf76bd35004c182099d8c575fb238593b9
PRESET_STORAGE = {(PM, 0): DRV, (PM, 2): DRV}  # owner and protocol fee controller are the driver
PRESET_BALANCE = {DRV: 10 ** 21, PM: 10 ** 20}
