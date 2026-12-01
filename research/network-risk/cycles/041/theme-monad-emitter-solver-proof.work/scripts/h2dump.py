"""Cycle 41, H2. Wires the three emit entries the cycle 40 driver lacked (lead L-1392) and dumps the 16 donate blocks
from the shipped gcc emitter with everything dump41.py writes:
  CALLVALUE     Emitter::callvalue()      0x37b530 (symbol in the objdump text of monad 0.16.7)
  CALLDATASIZE  Emitter::calldatasize()   0x370470
  LOG3          Emitter::call_runtime<Context*, uint256_t const* x5>(long, bool, fn) 0x352660 with runtime::log3<MonadTraits<10>> 0x44d3c0
usage: python3 -I h2dump.py <out.json> <block> [...]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mchain40 as MC
MC.bm['EMIT'].update({'CALLVALUE': 0x37b530, 'CALLDATASIZE': 0x370470})
MC.CR['LOG3'] = 0x352660; MC.RT['LOG3'] = 0x44d3c0
MC.bm['EMIT']['LOG3'] = 0x352660
import runpy
sys.argv = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dump41.py')] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
