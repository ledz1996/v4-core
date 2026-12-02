"""Operand-level extraction for the transcription check (extends cycle 050's cppx.py, which lists mnemonics only).

For every assembler call `as_.<mn>(args)` / `(as_.*TT[ix])(args)` in a function body (comments and strings
blanked, as cppx.blank_comments does) this returns the top-level argument texts, and for each argument a
constraint the port's operand must satisfy:

  ('reg', name, bits)    x86::<name> with an optional .r8()/.r16()/.r32() view
  ('width', bits)        <expr>.r8()/.r16()/.r32() of a symbolic register
  ('imm', {values})      an integer literal, or an expression over loop / shift variables evaluated over their
                         domains (DOMAIN below)
  ('disp', {values})     an x86::Mem variable: the set of byte displacements it can carry at this call, built from
                         the `<var>.addOffset(expr)` statements between its declaration and the call, straight-line
                         or carried by an enclosing / earlier for loop (0..4 iterations)
  ('sym', text)          anything else (not compared)

usage: python3 -I cppx2.py <emitter.cpp> <qualified function> [nth]
"""
import re
import sys
import itertools
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "p050"))
import cppx

DOMAIN = {"i": range(0, 4), "j": range(0, 4), "dword_shift": range(0, 4), "sri": range(0, 4), "sro": range(0, 8),
          "bit_shift": range(0, 64), "k": range(0, 4), "reg_ix": range(0, 4), "ix": range(0, 32),
          "byte_index": range(0, 32), "last_ix": range(0, 4)}
REGW = {"eax": ("rax", 32), "al": ("rax", 8), "ax": ("rax", 16), "edi": ("rdi", 32), "esi": ("rsi", 32),
        "ecx": ("rcx", 32), "edx": ("rdx", 32), "cl": ("rcx", 8)}
CALL_RE = re.compile(r"(?:em_->)?as_\.([A-Za-z_][A-Za-z0-9_]*)\s*\(|\(\s*as_\.\*\s*([A-Z]{2})\b[^)]*\)\s*\(")


def match_paren(s, i):
    """s[i] is just after an opening '('; returns index of the matching ')'"""
    d = 1
    while d:
        c = s[i]
        if c in "([{":
            d += 1
        elif c in ")]}":
            d -= 1
        i += 1
    return i - 1


def split_args(t):
    out, d, cur = [], 0, ""
    for c in t:
        if c in "([{<" and not (c == "<" and cur.rstrip().endswith("<")):
            d += 1 if c != "<" else 0
        if c in ")]}":
            d -= 1
        if c == "," and d == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    if cur.strip():
        out.append(cur.strip())
    return out


def eval_set(expr):
    e = expr.strip()
    e = re.sub(r"static_cast<[^>]*>", "", e)
    e = re.sub(r"\b(\d+)(?:u|U|ul|UL|ULL|ll|LL)\b", r"\1", e)
    if re.search(r"[^\w\s\+\-\*\(\)<>&|]", e) or re.search(r"\b[A-Za-z_]\w*\s*\(", e):
        return None
    ids = sorted(set(re.findall(r"\b[A-Za-z_]\w*\b", e)))
    if any(i not in DOMAIN for i in ids):
        return None
    vals = set()
    for combo in itertools.product(*[DOMAIN[i] for i in ids]):
        env = dict(zip(ids, combo))
        try:
            vals.add(eval(e, {"__builtins__": {}}, env))
        except Exception:
            return None
    return vals


def loops(clean, b0, b1):
    """for-loop bodies in [b0, b1): list of (start_of_for, body_open, body_close)"""
    res = []
    for m in re.finditer(r"\bfor\s*\(", clean[b0:b1]):
        s = b0 + m.start()
        p = match_paren(clean, b0 + m.end())
        j = p + 1
        while clean[j] in " \t\n":
            j += 1
        if clean[j] == "{":
            depth, k = 0, j
            while True:
                if clean[k] == "{":
                    depth += 1
                elif clean[k] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            res.append((s, j, k))
        else:
            res.append((s, j, clean.find(";", j)))
    return res


def brace_blocks(clean, b0, b1):
    st, res = [], [(b0 - 1, b1 + 1)]
    for k in range(b0, b1):
        if clean[k] == "{":
            st.append(k)
        elif clean[k] == "}" and st:
            res.append((st.pop(), k))
    return res


def disp_set(clean, b0, b1, var, pos, header):
    """possible displacements of Mem variable `var` at call position `pos`"""
    decl_re = re.compile(r"(?:x86::Mem|asmjit::x86::Mem|auto)\s+(?:const\s+)?" + re.escape(var) + r"\b\s*[={]|(?<![\w.])" + re.escape(var) + r"\s*=(?!=)")
    decls = [b0 + m.start() for m in decl_re.finditer(clean[b0:pos])]
    is_param = re.search(r"\bx86::Mem\s+(?:const\s*)?&?\s*" + re.escape(var) + r"\b", header) is not None
    typed = re.search(r"\b(?:asmjit::)?x86::Mem\s+(?:const\s+)?&?\s*" + re.escape(var) + r"\b", clean[b0:b1]) is not None
    has_add = re.search(re.escape(var) + r"\.addOffset\(", clean[b0:b1]) is not None
    if not (is_param or typed or has_add):
        return None                              # not known to be an x86::Mem (an auto / variant operand)
    if not decls and not is_param:
        return None
    pd = decls[-1] if decls else b0
    adds = [(b0 + m.start(), m.group(1)) for m in re.finditer(re.escape(var) + r"\.addOffset\(([^;]*)\)\s*;", clean[b0:b1])]
    lps = loops(clean, b0, b1)
    blocks = brace_blocks(clean, b0, b1)
    total = {0}
    for p, expr in adds:
        # branch awareness: the innermost { } holding the addOffset must hold the call, or be a for-loop body
        # whose own enclosing block holds the call (a completed loop)
        inner = min((bl for bl in blocks if bl[0] < p < bl[1]), key=lambda bl: bl[1] - bl[0])
        if not (inner[0] < pos < inner[1]):
            lpb = [l for l in lps if l[1] == inner[0]]
            if not lpb:
                continue
            outer = min((bl for bl in blocks if bl[0] < lpb[0][0] < bl[1]), key=lambda bl: bl[1] - bl[0])
            if not (outer[0] < pos < outer[1]):
                continue
        vs = eval_set(expr)
        if vs is None:
            return None
        # loops enclosing this addOffset that do not enclose the declaration
        carried = [l for l in lps if l[1] < p < l[2] and not (l[1] < pd < l[2])]
        if p > pd and p < pos:
            if carried:
                lp = carried[-1]
                if lp[1] < pos < lp[2]:
                    mult = range(1, 5)          # in the call's loop, before the call: k+1 times
                else:
                    mult = range(0, 5)          # a completed loop: 0..4 iterations
            else:
                mult = [1]
        elif p > pos and carried and any(l[1] < pos < l[2] for l in carried):
            mult = range(0, 4)                  # after the call inside the call's loop: k times
        else:
            continue
        nt = set()
        for t in total:
            for v in vs:
                for m in mult:
                    nt.add(t + m * v)
        total = nt
        if len(total) > 4096:
            return None
    return total


def constraint(arg, clean, b0, b1, pos, header):
    a = arg.strip()
    m = re.fullmatch(r"x86::(\w+)(?:\.r(8|16|32|64)\(\))?", a)
    if m:
        name = m.group(1)
        bits = int(m.group(2)) if m.group(2) else None
        if name in REGW:
            name, bits = REGW[name]
        return ("reg", name, bits or 64)
    m = re.fullmatch(r"(?:asmjit::)?(?:Imm\s*[({])?\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*[)}]?", a)
    if m:
        return ("imm", {int(m.group(1), 0)})
    m = re.fullmatch(r".*\.r(8|16|32)\(\)", a)
    if m:
        return ("width", int(m.group(1)))
    if re.fullmatch(r"[A-Za-z_]\w*", a):
        if a in DOMAIN:
            return ("imm", set(DOMAIN[a]))
        d = disp_set(clean, b0, b1, a, pos, header)
        if d is not None:
            return ("disp", d)
        return ("sym", a)
    vs = eval_set(a)
    if vs is not None:
        return ("imm", vs)
    return ("sym", a)


def extract_ops(text, qualname, nth=0, clean=None):
    clean = clean or cppx.blank_comments(text)
    defs = cppx.find_defs(clean, qualname)
    start, brace = defs[nth]
    b0, b1 = cppx.body(clean, brace)
    header = clean[start:brace]
    calls = []
    for m in CALL_RE.finditer(clean, b0, b1):
        mn = m.group(1) if m.group(1) else "*" + m.group(2)
        a0 = m.end()
        a1 = match_paren(clean, a0)
        args = split_args(clean[a0:a1])
        line = clean.count("\n", 0, m.start()) + 1
        cons = [constraint(x, clean, b0, b1, m.start(), header) for x in args]
        calls.append(dict(mn=mn, line=line, args=args, cons=cons))
    return calls


if __name__ == "__main__":
    txt = open(sys.argv[1]).read()
    for k, c in enumerate(extract_ops(txt, sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)):
        print(k, c["mn"], c["line"], [(a, (cn[0], sorted(cn[1])[:8] if isinstance(cn[1], set) else cn[1:])) for a, cn in zip(c["args"], c["cons"])])
