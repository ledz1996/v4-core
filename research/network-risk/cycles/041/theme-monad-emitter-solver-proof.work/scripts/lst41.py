import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mload40 as ML
bm = ML.bm
for b in [int(x, 16) for x in sys.argv[1:]]:
    print('=====', hex(b))
    for l in bm['block_listing'](b): print(l)
