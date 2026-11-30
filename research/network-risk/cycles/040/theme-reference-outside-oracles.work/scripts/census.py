"""Opcode census of the PoolManager runtime in research/network-risk/build/PoolManager.json.
Linear sweep with PUSH data skipped (the same rule the specification uses for jump destinations).
Writes out/census.json."""
import json, hashlib, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'tools', 'opdiff'))
from pyevm import NAMES
b = json.load(open(os.path.join(HERE, '..', '..', '..', '..', 'build', 'PoolManager.json')))
code = bytes.fromhex(b['runtime'][2:] if b['runtime'].startswith('0x') else b['runtime'])
cnt = {}; i = 0; n = len(code); unknown = {}
while i < n:
    op = code[i]
    nm = NAMES.get(op)
    if nm is None: unknown[op] = unknown.get(op, 0) + 1; nm = f'0x{op:02x}'
    cnt[nm] = cnt.get(nm, 0) + 1
    i += op - 0x5e if 0x60 <= op <= 0x7f else 1
out = {'runtimeBytes': n, 'sha256': hashlib.sha256(code).hexdigest(), 'counts': dict(sorted(cnt.items(), key=lambda kv: -kv[1])),
       'distinct': len(cnt), 'unknownBytes': {f'0x{k:02x}': v for k, v in unknown.items()},
       'note': 'A linear sweep also decodes data placed after the last instruction. Opcodes that only occur there are listed as they decode.'}
json.dump(out, open(os.path.join(HERE, '..', 'out', 'census.json'), 'w'), indent=1)
print(n, out['sha256']); print(out['counts']); print('unknown', out['unknownBytes'])
