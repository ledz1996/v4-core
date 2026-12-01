#!/usr/bin/env python3
"""L-01 closure check: raw getNextSqrtPriceFromAmount1RoundingDown(p,0,a,false) returns p (EVM div-by-zero=0) but the only
src callers, getNextSqrtPriceFromInput/Output, revert InvalidPriceOrLiquidity (0x4f2461b8) for liquidity 0.
python3 -I harness/l01_check.py http://127.0.0.1:18549"""
import sys, os, json, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('probe', os.path.join(HERE, 'probe.py'))
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
code = '0x' + open(os.path.join(P.RES, 'SrcProbe.runtime.hex')).read().strip().replace('0x', '')
pr = P.Probe(sys.argv[1], P.PROBE_ADDR, code)
p = 77777614642888659436862116758996696582903814467
out = {}
for sig in ['getNextSqrtPriceFromAmount1RoundingDown(uint160,uint128,uint256,bool)', 'getNextSqrtPriceFromAmount0RoundingUp(uint160,uint128,uint256,bool)',
            'getNextSqrtPriceFromOutput(uint160,uint128,uint256,bool)', 'getNextSqrtPriceFromInput(uint160,uint128,uint256,bool)']:
    for flag in (False, True):
        r = pr.batch([(sig, [p, 0, 9, flag], ['uint160'])])[0]
        out[f'{sig.split("(")[0]}(p,0,9,{flag})'] = r
print(json.dumps(out, indent=1))
