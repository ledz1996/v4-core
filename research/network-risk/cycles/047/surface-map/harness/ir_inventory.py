#!/usr/bin/env python3
"""Extract every site of interest from the optimized IR (stripped of @src comments) with its enclosing IR function or dispatcher case.
python3 -I ir_inventory.py  -> results/ir/ir_sites.json"""
import re, json, os
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, '..', 'results', 'ir')
lines = open(os.path.join(R, 'PoolManager.irOptimized.stripped.yul')).read().split('\n')
mi = {}
for l in open(os.path.join(R, 'PoolManager.methodIdentifiers.json')):
    m = re.match(r'\|\s*(\S.*?)\s*\|\s*([0-9a-f]{8})\s*\|', l)
    if m and m.group(2) != 'Identifier': mi[m.group(2)] = m.group(1)
OPS = ['mulmod', 'addmod', 'sdiv', 'smod', 'byte(', 'exp(', 'mcopy', 'call(', 'staticcall', 'delegatecall', 'callcode', 'tload', 'tstore', 'returndatacopy', 'calldatacopy', 'keccak256', 'selfbalance', 'balance(', 'extcodesize', 'extcodehash', 'gas()', 'sar(', 'signextend', 'sstore', 'sload', 'create', 'selfdestruct', 'origin', 'timestamp', 'number', 'chainid', 'coinbase', 'prevrandao', 'basefee', 'blobbasefee', 'blobhash', 'blockhash', 'gaslimit', 'gasprice', 'codecopy', 'pc()']
RE_FN = re.compile(r'^\s*function (\w+)\(')
RE_CASE = re.compile(r'^\s*case (0x[0-9a-f]{8}) \{')
cur = 'constructor/prologue'
in_deployed = False
sites = []
for i, l in enumerate(lines, 1):
    if 'PoolManager_1767_deployed' in l and 'object' in l: in_deployed = True; cur = 'dispatcher'
    m = RE_FN.match(l)
    if m: cur = m.group(1)
    m = RE_CASE.match(l)
    if m and cur == 'dispatcher' or (m and cur.startswith('case ')):
        sel = m.group(1)[2:]; cur = 'case ' + sel + ' ' + mi.get(sel, '?')
    code = l.strip()
    for op in OPS:
        if re.search(r'(?<![\w$])' + re.escape(op) if op.endswith('(') else r'(?<![\w$])' + op + r'\b', code):
            sites.append({'ir_line': i, 'region': 'runtime' if in_deployed else 'constructor', 'enclosing': cur, 'op': op.rstrip('('), 'expr': code[:260]})
counts = {}
for s in sites: counts[(s['op'], s['region'])] = counts.get((s['op'], s['region']), 0) + 1
json.dump({'note': 'ir_line indexes results/ir/PoolManager.irOptimized.stripped.yul (the @src-stripped copy of forge inspect PoolManager irOptimized)', 'counts': {f'{k[0]}:{k[1]}': v for k, v in sorted(counts.items())}, 'sites': sites}, open(os.path.join(R, 'ir_sites.json'), 'w'), indent=1)
print(len(sites), {f'{k[0]}:{k[1]}': v for k, v in sorted(counts.items())})
