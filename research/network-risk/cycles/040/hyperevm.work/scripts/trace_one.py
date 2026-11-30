import sys, json
sys.path.insert(0, 'scripts')
from rpc import *
tr = open('scripts/ctrace.js').read()
ep, tx = sys.argv[1], sys.argv[2]
import time; t = time.time()
r = call(ep, 'debug_traceTransaction', [tx, {'tracer': tr, 'timeout': '120s'}], 300)
print(type(r), len(r) if isinstance(r, str) else r, time.time() - t, file=sys.stderr)
print(r if isinstance(r, str) else json.dumps(r))
