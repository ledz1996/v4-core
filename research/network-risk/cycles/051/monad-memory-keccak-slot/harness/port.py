# Port of monad @2690448babbf memory addressing / expansion code, line by line.
# Every ported instruction carries (file, first_line, last_line, rendered_text).
# transcription.py re-renders each tuple and compares it with the cited source
# lines (whitespace-insensitive), so an operand in this port that differs from
# the source is reported as a mismatch.
#
# Files (relative to src/monad):
#   S  = category/vm/runtime/context.S
#   E  = category/vm/compiler/ir/x86/emitter.cpp
#   T  = category/vm/runtime/types.hpp
import z3

S = "category/vm/runtime/context.S"
E = "category/vm/compiler/ir/x86/emitter.cpp"
T = "category/vm/runtime/types.hpp"

# ---- context.S #defines (lines 19-34) and types.hpp static_asserts ----------
DEFINES = [
    (S, 19, "#define gas_remaining_offset 16", ("gas_remaining_offset", 16)),
    (S, 22, "#define memory_size_offset (264 + 0)", ("memory_size_offset", 264)),
    (S, 25, "#define memory_capacity_offset (264 + 4)", ("memory_capacity_offset", 268)),
    (S, 28, "#define memory_data_offset (264 + 8)", ("memory_data_offset", 272)),
    (S, 31, "#define memory_cost_offset (264 + 16)", ("memory_cost_offset", 280)),
    (S, 34, "#define memory_data_handle_offset (264 + 24)", ("memory_data_handle_offset", 288)),
    (T, 402, "static_assert(offsetof(Context, gas_remaining) == 16);", None),
    (T, 403, "static_assert(offsetof(Context, memory) == 264);", None),
    (T, 404, "static_assert(offsetof(Memory, size) == 0);", None),
    (T, 405, "static_assert(offsetof(Memory, capacity) == 4);", None),
    (T, 406, "static_assert(offsetof(Memory, data) == 8);", None),
    (T, 407, "static_assert(offsetof(Memory, cost) == 16);", None),
    (T, 408, "static_assert(offsetof(Memory, data_handle) == 24);", None),
]
OFF = {d[3][0]: d[3][1] for d in DEFINES if d[3]}
# field map used by the interpreter: displacement -> (name, width bits)
FIELDS = {16: ("gas", 64), 264: ("size", 32), 268: ("cap", 32),
          272: ("data", 64), 280: ("cost", 64), 288: ("handle", 64)}

# ---- context.S: monad_vm_runtime_increase_memory_raw_v1 (lines 53-89) -------
# operand syntax: reg names, ('imm', n), ('mem', base, disp_symbol, width),
# ('lea', base, index, scale, disp)
def m(name, w):
    return ('mem', 'rbx', name, w)

RAW_V1 = [
    (S, 53, ('add', 'edi', ('imm', 0x1f))),
    (S, 54, ('shr', 'edi', ('imm', 5))),
    (S, 57, ('mov', 'edx', 'edi')),
    (S, 58, ('shl', 'edx', ('imm', 5))),
    (S, 61, ('lea', 'rsi', ('lea', 'rdi', 'rdi', 2, 0))),
    (S, 62, ('imul', 'rdi', 'rdi')),
    (S, 63, ('shr', 'rdi', ('imm', 9))),
    (S, 64, ('add', 'rsi', 'rdi')),
    (S, 67, ('mov', 'rcx', 'rsi')),
    (S, 68, ('sub', 'rcx', m('memory_cost_offset', 64))),
    (S, 72, ('sub', m('gas_remaining_offset', 64), 'rcx')),
    (S, 73, ('js', '.out_of_gas_exit')),
    (S, 76, ('mov', m('memory_cost_offset', 64), 'rsi')),
    (S, 79, ('mov', 'esi', m('memory_size_offset', 32))),
    (S, 82, ('mov', m('memory_size_offset', 32), 'edx')),
    (S, 86, ('cmp', m('memory_capacity_offset', 32), 'edx')),
    (S, 87, ('jb', '.increase_capacity')),
    (S, 89, ('ret',)),
]
RAW_MIP3 = [
    (S, 108, ('add', 'edi', ('imm', 0x1f))),
    (S, 109, ('shr', 'edi', ('imm', 5))),
    (S, 112, ('mov', 'edx', 'edi')),
    (S, 113, ('shl', 'edx', ('imm', 5))),
    (S, 116, ('mov', 'rsi', m('memory_data_offset', 64))),
    (S, 117, ('sub', 'rsi', m('memory_data_handle_offset', 64))),
    (S, 120, ('add', 'esi', 'edx')),
    (S, 125, ('cmp', 'esi', ('imm', 8 * 1024 * 1024))),
    (S, 126, ('ja', '.out_of_gas_exit')),
    (S, 129, ('shr', 'edi', ('imm', 1))),
    (S, 132, ('mov', 'rcx', 'rdi')),
    (S, 133, ('sub', 'rcx', m('memory_cost_offset', 64))),
    (S, 137, ('sub', m('gas_remaining_offset', 64), 'rcx')),
    (S, 138, ('js', '.out_of_gas_exit')),
    (S, 141, ('mov', m('memory_cost_offset', 64), 'rdi')),
    (S, 144, ('mov', 'esi', m('memory_size_offset', 32))),
    (S, 147, ('mov', m('memory_size_offset', 32), 'edx')),
    (S, 151, ('cmp', m('memory_capacity_offset', 32), 'edx')),
    (S, 152, ('jb', '.increase_capacity')),
    (S, 154, ('ret',)),
]

def render_S(ins):
    op = ins[0]
    def r(o):
        if isinstance(o, str):
            return o
        if o[0] == 'imm':
            if o[1] == 8 * 1024 * 1024:
                return '8 * 1024 * 1024'
            return hex(o[1]) if o[1] >= 0x10 else str(o[1])
        if o[0] == 'mem':
            return '[%s + %s]' % (o[1], o[2])
        if o[0] == 'lea':
            return '[%s + %s * %d]' % (o[1], o[2], o[3])
    if op in ('js', 'jb', 'ja'):
        return '%s %s' % (op, ins[1])
    if op == 'ret':
        return 'ret'
    return '%s %s, %s' % (op, r(ins[1]), r(ins[2]))

# ---- emitter.cpp touch_memory (lines 6277-6385) ----------------------------
# Each entry: (file, first, last, cpp-text rendered from operands, semantic op)
def touch_ops(read_size_sym='read_size'):
    return {
        'fast_cond': (E, 6303, 6303,
                      'if (offset->touched_memory_size() >= read_size) {',
                      ('fastcond', '>=', 0)),
        'fast_add': (E, 6305, 6308,
                     'as_.add(x86::rax,x86::qword_ptr(reg_context, runtime::context_offset_memory_data));',
                     ('add', 'rax', ('ctx', 'data', 64))),
        'fast_ret': (E, 6309, 6309, 'return x86::qword_ptr(x86::rax);', ('memret', 'rax', 0)),
        'lit_end': (E, 6328, 6328,
                    'auto const read_end = static_cast<int32_t>(lit) + read_size;',
                    ('read_end', 0)),
        'lit_cmp': (E, 6330, 6333,
                    'as_.cmp(x86::dword_ptr(reg_context, runtime::context_offset_memory_size),read_end);',
                    ('cmp', ('ctx', 'size', 32), 'read_end')),
        'lit_jae': (E, 6334, 6334, 'as_.jae(after_increase_label);', ('jae',)),
        'lit_mov': (E, 6335, 6335, 'as_.mov(x86::rdi, read_end);', ('mov', 'rdi', 'read_end')),
        'reg_lea': (E, 6346, 6346, 'as_.lea(x86::rdi, x86::byte_ptr(x86::rax, read_size));',
                    ('lea', 'rdi', 'rax', 0)),
        'reg_cmp': (E, 6348, 6351,
                    'as_.cmp(x86::dword_ptr(reg_context, runtime::context_offset_memory_size),x86::edi);',
                    ('cmp', ('ctx', 'size', 32), 'edi')),
        'reg_jae': (E, 6352, 6352, 'as_.jae(after_increase_label);', ('jae',)),
        'lit_after': (E, 6367, 6370,
                      'as_.mov(x86::rax,x86::qword_ptr(reg_context, runtime::context_offset_memory_data));',
                      ('mov', 'rax', ('ctx', 'data', 64))),
        'lit_ret': (E, 6372, 6372, 'return x86::qword_ptr(x86::rax, static_cast<int32_t>(lit));',
                    ('memret', 'rax', 'lit')),
        'reg_after': (E, 6377, 6380,
                      'as_.add(x86::rax,x86::qword_ptr(reg_context, runtime::context_offset_memory_data));',
                      ('add', 'rax', ('ctx', 'data', 64))),
        'reg_ret': (E, 6381, 6381, 'return x86::qword_ptr(x86::rax);', ('memret', 'rax', 0)),
        'bound': (E, 6316, 6317,
                  'auto const offset_op = is_bounded_by_bits<runtime::Memory::offset_bits>(std::move(offset), error_label_, live);',
                  ('bound', 28)),
    }

TOUCH = touch_ops()

# ---- types.hpp/context.cpp C++ functions ported (cited for the record) ------
CPP_CITES = [
    (T, 119, "static constexpr auto offset_bits = 28;"),
    (T, 317, "if (memory.size < *min_size) {"),
    (T, 321, "Bin<30> const new_size = word_count_to_memory_size(word_count);"),
    (T, 340, "if (MONAD_UNLIKELY(memory.capacity < *new_size)) {"),
    ("category/vm/runtime/context.cpp", 68,
     "non_temporal_memcpy(new_handle, ctx->memory.data_handle, *old_total_size);"),
    ("category/vm/runtime/context.cpp", 69,
     "non_temporal_bzero("),
    ("category/vm/runtime/context.cpp", 70,
     "new_handle + *old_total_size, *new_total_capacity - *old_total_size);"),
    ("category/vm/runtime/context.cpp", 73,
     "ctx->memory.capacity = *new_total_capacity - *parent_total_size;"),
    ("category/vm/runtime/context.cpp", 75,
     "ctx->memory.data = new_handle + *parent_total_size;"),
    ("category/vm/runtime/keccak.hpp", 38, "ctx->expand_memory<traits>(offset + size);"),
    ("category/vm/runtime/keccak.hpp", 44,
     "auto const hash = keccak256({ctx->memory.data + *offset, *size});"),
    ("category/vm/runtime/memory.hpp", 64,
     "ctx->expand_memory<traits>(max(dst, src) + size);"),
    ("category/vm/runtime/memory.hpp", 67, "std::memmove("),
    ("category/vm/runtime/memory.hpp", 68,
     "ctx->memory.data + *dst, ctx->memory.data + *src, *size);"),
    ("category/vm/runtime/data.cpp", 181, "ctx->expand_memory<traits>(dest_offset + size);"),
    ("category/vm/runtime/data.cpp", 186, "std::copy_n("),
    ("category/vm/runtime/data.cpp", 187, "ctx->env.return_data + offset,"),
    ("category/vm/runtime/data.cpp", 189, "ctx->memory.data + *dest_offset);"),
    ("category/vm/runtime/call.cpp", 79, "ctx->expand_memory<traits>("),
    ("category/vm/runtime/call.cpp", 80,
     "max(args_offset + args_size, ret_offset + ret_size));"),
    ("category/vm/runtime/call.cpp", 166,
     "(*args_size > 0) ? ctx->memory.data + *args_offset : nullptr,"),
    ("category/vm/runtime/call.cpp", 172, ".memory = ctx->memory.data + ctx->memory.size,"),
    ("category/vm/runtime/call.cpp", 173,
     ".memory_capacity = ctx->memory.capacity - ctx->memory.size,"),
    ("category/vm/runtime/call.cpp", 190,
     "result.output_data, copy_size, ctx->memory.data + *ret_offset);"),
    (T, 361, "non_temporal_bzero(memory.data, memory.size);"),
    (T, 368, "p.capacity = memory.capacity + p.size;"),
    (T, 367, "p.data = memory.data - p.size;"),
]

# is_bounded_by_bits<28> (emitter.cpp:6197-6275), ported in model.check_bounded
BOUND_CITES = [
    (E, 6218, "as_.mov(x86::rax, gpq[0]);"), (E, 6220, "as_.and_(x86::rax, mask);"),
    (E, 6225, "as_.or_(x86::rax, gpq[1]);"), (E, 6226, "as_.or_(x86::rax, gpq[2]);"),
    (E, 6227, "as_.or_(x86::rax, gpq[3]);"), (E, 6228, "as_.jnz(skip_label);"),
    (E, 6231, "as_.mov(x86::rax, gpq[0]);"), (E, 6233, "as_.and_(gpq[0], mask);"),
    (E, 6238, "as_.or_(gpq[3], gpq[2]);"), (E, 6239, "as_.or_(gpq[1], gpq[0]);"),
    (E, 6240, "as_.or_(gpq[3], gpq[1]);"), (E, 6241, "as_.jnz(skip_label);"),
    (E, 6248, "as_.vptest(y, rodata_.add32(mask));"), (E, 6250, "as_.vmovd(x86::eax, y.xmm());"),
    (E, 6257, "mem.addOffset(8);"), (E, 6258, "as_.mov(x86::rax, mem);"),
    (E, 6260, "as_.or_(x86::rax, mem);"), (E, 6262, "as_.or_(x86::rax, mem);"),
    (E, 6264, "mem.addOffset(-24);"), (E, 6265, "as_.mov(x86::rax, mem);"),
    (E, 6267, "as_.test(x86::rax, mask);"), (E, 6272, "as_.jnz(skip_label);"),
]
CPP_CITES += BOUND_CITES

# big-endian word store/load (emitter.cpp:2305-2385), ported in bswap.py
BSWAP_CITES = [
    (E, 2310, "as_.movbe(gpq[3 - i], m);"), (E, 2311, "m.addOffset(8);"),
    (E, 2323, "as_.vpermq(dst, *y, 27);"),
    (E, 2327, "as_.vpermq(dst, std::get<x86::Mem>(src), 27);"),
    (E, 2330, "{0x0001020304050607,"), (E, 2331, "0x08090a0b0c0d0e0f,"),
    (E, 2332, "0x0001020304050607,"), (E, 2333, "0x08090a0b0c0d0e0f});"),
    (E, 2337, "as_.vpshufb(dst, dst, t);"),
    (E, 2369, "as_.movbe(m, gpq[3 - i]);"), (E, 2370, "m.addOffset(8);"),
    (E, 2384, "as_.vmovups(m, y);"),
]
CPP_CITES += BSWAP_CITES
