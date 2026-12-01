"""Run the researcher's verify2.py in memory with one change of the verifier's choosing:
the protocol fee nibble is taken from the wrong direction in the third writing.
argv: <verify2.py> <tie.json> <out.json> <mode: orig|mut>"""
import sys, os
src = open(sys.argv[1]).read()
old = 'pf = (be["pf"] & 0xfff) if z else (be["pf"] >> 12)'
new = 'pf = (be["pf"] >> 12) if z else (be["pf"] & 0xfff)'
assert src.count(old) == 1
if sys.argv[4] == "mut": src = src.replace(old, new)
sys.path.insert(0, os.path.dirname(sys.argv[1]))
sys.argv = [sys.argv[1], sys.argv[2], sys.argv[3]]
exec(compile(src, "verify2-inmemory", "exec"), {"__name__": "__main__"})
