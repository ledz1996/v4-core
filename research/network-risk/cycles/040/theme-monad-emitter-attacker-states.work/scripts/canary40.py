"""The canary sequence (site B swap, donate(1,1), donate(0,2^97) in the same new pool) through Monad's interpreter and
native compiler (hxf) and pyevm.py, against out/canary.json computed by fresh40.py."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hx40 as H, fresh40 as F, cases40 as K, chain40 as C
can = json.load(open(os.path.join(H.W, 'out', 'canary.json')))
k = H.keyw(0, H.C1, 3000, 32767); i = H.pid(0, H.C1, 3000, 32767)
ext = b''.join(H.step(H.PM, H.c_ext(H.pslot(i, j))) for j in range(4))
s = H.step(H.PM, H.c_init(k, can['initSqrtPriceX96'])) + H.step(H.PM, H.c_mod(k, K.LO, K.HI, K.L0)) + H.close(0)
s += H.step(H.PM, H.c_swap(k, False, -1000, F.MAX_SQRT_PRICE - 1)) + H.close(H.C1) + ext
s += H.step(H.PM, H.c_donate(k, 1, 1)) + H.close(0) + H.close(H.C1) + ext
s += H.step(H.PM, H.c_donate(k, 0, 1 << 97)) + H.close(H.C1) + ext
r = H.parse(H.run(H.world(), H.scen('canary', s), 'canary'))[0]; nat = H.fields(r['native'])
st = [x for x in nat['steps'] if x[0] == 'step']
w = [int(x[2][:64], 16) for x in st]
got = {'mintNativeWei': (1 << 128) - (w[1] >> 128), 'swapDelta': st[2][2], 'afterSwap': {'slot0': hex(w[3]), 'feeGrowthGlobal1X128': w[5], 'liquidity': w[6]},
       'afterDonate(1,1)': {'feeGrowthGlobal0X128': w[9], 'feeGrowthGlobal1X128': w[10]}, 'afterDonate(0,2^97)': {'feeGrowthGlobal0X128': w[14], 'feeGrowthGlobal1X128': w[15]}}
ok = (got['mintNativeWei'] == can['mintNativeWei'] and got['afterSwap']['slot0'] == can['afterSwap']['slot0'] and got['afterSwap']['feeGrowthGlobal1X128'] == can['afterSwap']['feeGrowthGlobal1X128']
      and got['afterSwap']['liquidity'] == can['afterSwap']['liquidity'] and got['afterDonate(1,1)'] == {k_: v for k_, v in can['afterDonate(1,1)'].items() if k_ != 'increment'}
      and got['afterDonate(0,2^97)'] == {k_: v for k_, v in can['afterDonate(0,2^97)'].items() if not k_.startswith('increment')} and st[2][2] == '%064x' % ((-1000) & ((1 << 128) - 1)))
wd = C.py_run(s)
out = {'enginesSame': r['same'], 'tx': nat['tx'][:2], 'nativeEqualsFresh': ok, 'pyevmVsNative': C.compare_dump(wd, nat), 'native': got, 'allStepsOk': all(x[1] == 'success' for x in nat['steps'])}
json.dump(out, open(os.path.join(H.W, 'out', 'canary-check.json'), 'w'), indent=1); print(json.dumps(out, indent=0)[:900])
