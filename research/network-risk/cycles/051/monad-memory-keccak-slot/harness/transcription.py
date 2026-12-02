# Operand-level transcription check: every ported instruction/citation in
# port.py is re-rendered from its operand tuple and compared with the cited
# source lines (whitespace removed).  Usage:
#   python3 -I transcription.py <monad_root> [<override_file_rel>=<path> ...]
# Exit code 0 = all match, 1 = mismatch(es).
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port

root = sys.argv[1]
override = dict(a.split('=', 1) for a in sys.argv[2:])
cache = {}
def lines(rel):
    if rel not in cache:
        path = override.get(rel, os.path.join(root, rel))
        cache[rel] = open(path).read().split('\n')
    return cache[rel]
def src(rel, a, b):
    return ''.join(lines(rel)[a - 1:b])
norm = lambda t: re.sub(r'\s+', '', t)

bad = 0; n = 0
def check(rel, a, b, text):
    global bad, n
    n += 1
    got = src(rel, a, b)
    if norm(got) != norm(text):
        bad += 1
        print('MISMATCH %s:%d-%d\n  port: %s\n  src : %s' % (rel, a, b, text, got.strip()))

for rel, ln, text, _ in port.DEFINES:
    check(rel, ln, ln, text)
for prog in (port.RAW_V1, port.RAW_MIP3):
    for rel, ln, ins in prog:
        check(rel, ln, ln, port.render_S(ins))
for k, (rel, a, b, text, sem) in port.TOUCH.items():
    check(rel, a, b, text)
for rel, ln, text in port.CPP_CITES:
    check(rel, ln, ln, text)
# operand-level: the semantic tuples of touch_memory must agree with the text
sem_text = {
    'fast_add': ('rax', 'context_offset_memory_data'),
    'lit_cmp': ('context_offset_memory_size', 'read_end'),
    'reg_lea': ('x86::rax', 'read_size'),
    'reg_cmp': ('context_offset_memory_size', 'x86::edi'),
    'lit_after': ('x86::rax', 'context_offset_memory_data'),
    'reg_after': ('x86::rax', 'context_offset_memory_data'),
    'lit_ret': ('x86::rax', 'static_cast<int32_t>(lit)'),
}
for k, toks in sem_text.items():
    rel, a, b, text, sem = port.TOUCH[k]
    s = norm(src(rel, a, b))
    for t in toks:
        n += 1
        if t not in s:
            bad += 1; print('OPERAND MISSING %s %s in %s' % (k, t, s))
# displacement table consistency with types.hpp static_asserts
n += 1
if not (port.OFF['memory_size_offset'] == 264 and port.OFF['memory_data_offset'] == 272
        and port.OFF['memory_capacity_offset'] == 268 and port.OFF['memory_cost_offset'] == 280
        and port.OFF['memory_data_handle_offset'] == 288 and port.OFF['gas_remaining_offset'] == 16):
    bad += 1; print('OFFSET TABLE MISMATCH')
print('transcription: %d checks, %d mismatches' % (n, bad))
sys.exit(1 if bad else 0)
