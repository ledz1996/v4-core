#!/usr/bin/env python3
"""Write eth_call JSON bodies (state override carrying this checkout's code) into results/curl/.
python3 -I mkbody.py   (no network access; just writes files)"""
import json, os, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.join(HERE, '..', 'results')
spec = importlib.util.spec_from_file_location('probe', os.path.join(HERE, 'probe.py')); P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
code = open(os.path.join(RES, 'SrcProbe.runtime.hex')).read().strip()
code = code if code.startswith('0x') else '0x' + code
pr = P.Probe('x', P.PROBE_ADDR, code)
os.makedirs(os.path.join(RES, 'curl'), exist_ok=True)
def w(name, body): open(os.path.join(RES, 'curl', name), 'w').write(json.dumps(body))
w('probe_mulDiv.json', pr.body('mulDiv(uint256,uint256,uint256)', [P.Q96, P.Q96 * 3, 1 << 100], 1))
w('probe_getSqrtPriceAtTick.json', pr.body('getSqrtPriceAtTick(int24)', [887272], 1))
w('probe_getTickAtSqrtPrice.json', pr.body('getTickAtSqrtPrice(uint160)', [1461446703485210103287273052203988822378723970341], 1))
w('probe_computeSwapStep.json', pr.body('computeSwapStep(uint160,uint160,uint128,int256,uint24)', [P.Q96, int(P.ref_sqrt_at_tick_exact(-600)), 10**18, -10**15, 3000], 1))
# PoolManager at the scratch address, owner slot 0 set through stateDiff
pm_addr = '0x5FbDB2315678afecb367f032d93F642f64180aa3'
pm = open(os.path.join(RES, 'PoolManager.runtime.' + pm_addr + '.hex')).read().strip()
pm = pm if pm.startswith('0x') else '0x' + pm
owner = '0x00000000000000000000000000000000000c0de0'
key = '(' + ','.join(['0x0000000000000000000000000000000000000001', '0x0000000000000000000000000000000000000002', '3000', '60', '0x0000000000000000000000000000000000000000']) + ')'
# calldata built by python encoder: initialize(PoolKey,uint160) -> head is 6 static words
sel = P.selector('initialize((address,address,uint24,int24,address),uint160)')
data = sel + P.encode(['address', 'address', 'uint24', 'int24', 'address', 'uint160'], [1, 2, 3000, 60, 0, P.Q96])
def pmbody(to, bid=1):
    return {"jsonrpc": "2.0", "id": bid, "method": "eth_call", "params": [{"to": to, "data": "0x" + data.hex()}, "latest",
            {to: {"code": pm, "stateDiff": {"0x" + "00" * 32: "0x" + owner[2:].rjust(64, '0')}}}]}
w('poolmanager_initialize_at_scratch.json', pmbody(pm_addr))
w('poolmanager_initialize_at_other_address.json', pmbody('0x00000000000000000000000000000000000047a1'))
print('ok')
