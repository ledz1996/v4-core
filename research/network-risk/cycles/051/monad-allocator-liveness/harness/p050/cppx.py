"""Mechanical extraction of the assembler-call sequence of functions in a copy of Monad's emitter.cpp.

For each requested function definition the body is located by text (name + n-th definition), `//` comments and
string literals are blanked, braces are matched, and every assembler call is listed in textual order as
(ordinal, mnemonic, line):

  * `as_.<mn>(` and `em_->as_.<mn>(`         -> mnemonic <mn>
  * `(as_.*GG[instr_ix++])` style dispatch    -> mnemonic '*GG' (table resolved through the macro, see below)
  * `(as_.*VV)(`                              -> mnemonic '*VV'
  * macro call sites `GENERAL_BIN_INSTR(a, b)` / `AVX_OR_GENERAL_BIN_INSTR(a, b)` -> ('MACRO', name, [a, b])

`macro_tables(text)` parses the #define bodies of GENERAL_BIN_INSTR and AVX_OR_GENERAL_BIN_INSTR into the
template-argument tables (GG, GM, GI, MG, MI as 4-entry lists of macro parameter names; VV, VM as one name).

usage: python3 -I cppx.py <emitter.cpp>   (prints the extraction for the functions the port covers)
"""
import re
import sys

ASM_RE = re.compile(r"(?:em_->)?as_\.([A-Za-z_][A-Za-z0-9_]*)\s*\(|\(\s*as_\.\*\s*([A-Z]{2})\b")
MACRO_RE = re.compile(r"\b(GENERAL_BIN_INSTR|AVX_OR_GENERAL_BIN_INSTR)\s*\(\s*([A-Za-z_0-9]+)\s*,\s*([A-Za-z_0-9]+)\s*\)")


def blank_comments(text):
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:j]))
            i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append('"' + " " * (j - i - 1) + '"')
            i = j + 1
        elif c == "'" and i + 2 < n and (text[i + 2] == "'" or text[i + 1] == "\\"):
            j = text.find("'", i + 2 if text[i + 1] != "\\" else i + 3)
            out.append(" " * (j - i + 1))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def find_defs(clean, qualname):
    """start offsets of definitions `<qualname>(` that are followed (after the parameter list and any
    qualifiers) by a `{` body - not by `;` (declaration) and not used as a call inside an expression."""
    res = []
    for m in re.finditer(r"(?<![A-Za-z0-9_:])" + re.escape(qualname) + r"\s*\(", clean):
        # must be a definition: preceded on its line by a type or nothing; skip calls `x.Emitter::...` none exist
        i = m.end()
        depth = 1
        while depth:
            if clean[i] == "(":
                depth += 1
            elif clean[i] == ")":
                depth -= 1
            i += 1
        j = i
        while clean[j] in " \t\n" or clean.startswith("const", j) or clean.startswith("noexcept", j):
            j += 5 if clean.startswith("const", j) else (8 if clean.startswith("noexcept", j) else 1)
        if clean[j] == "{":
            res.append((m.start(), j))
    return res


def body(clean, brace):
    depth = 0
    i = brace
    while True:
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return brace, i + 1
        i += 1


def extract(text, qualname, nth=0):
    clean = blank_comments(text)
    defs = find_defs(clean, qualname)
    if nth >= len(defs):
        raise KeyError("%s: %d definitions, wanted #%d" % (qualname, len(defs), nth))
    start, brace = defs[nth]
    b0, b1 = body(clean, brace)
    seq = []
    events = []
    for m in ASM_RE.finditer(clean, b0, b1):
        events.append((m.start(), "asm", m.group(1) if m.group(1) else "*" + m.group(2)))
    for m in MACRO_RE.finditer(clean, b0, b1):
        events.append((m.start(), "macro", (m.group(1), [m.group(2), m.group(3)])))
    events.sort()
    k = 0
    macros = []
    for pos, kind, v in events:
        line = clean.count("\n", 0, pos) + 1
        if kind == "asm":
            seq.append((k, v, line))
            k += 1
        else:
            macros.append((v[0], v[1], line))
    return dict(name=qualname, nth=nth, line=clean.count("\n", 0, start) + 1,
                end_line=clean.count("\n", 0, b1) + 1, seq=seq, macros=macros)


def macro_tables(text):
    clean = blank_comments(text)
    out = {}
    for name in ("GENERAL_BIN_INSTR", "AVX_OR_GENERAL_BIN_INSTR"):
        m = re.search(r"#define\s+" + name + r"\s*\(([^)]*)\)((?:[^\n]*\\\n)*[^\n]*\n)", clean)
        params = [p.strip() for p in m.group(1).split(",")]
        bodytxt = m.group(2).replace("\\\n", " ")
        groups = re.findall(r"\{([^{}]*)\}", bodytxt)
        tables = [re.findall(r"&x86::Assembler::([A-Za-z_0-9]+)", g) for g in groups]
        after = bodytxt[bodytxt.rfind("}") + 1:]
        singles = re.findall(r"&x86::Assembler::([A-Za-z_0-9]+)", after)
        names = ["GG", "GM", "GI", "MG", "MI"]
        d = {names[i]: tables[i] for i in range(len(tables))}
        if singles:
            d["VV"], d["VM"] = singles[0], singles[1]
        out[name] = dict(params=params, tables=d)
    return out


def resolve(macro_tab, macro, args, table, ix):
    t = macro_tab[macro]
    sym = t["tables"][table][ix] if isinstance(t["tables"][table], list) else t["tables"][table]
    return args[t["params"].index(sym)]


if __name__ == "__main__":
    import json
    txt = open(sys.argv[1]).read()
    from port import PORTED
    for q, nth in PORTED:
        e = extract(txt, q, nth)
        print("%s#%d  lines %d-%d  %d asm calls  macros=%s" % (q, nth, e["line"], e["end_line"], len(e["seq"]), e["macros"]))
        print("   " + " ".join("%d:%s@%d" % s for s in e["seq"]))
    print(json.dumps(macro_tables(txt)))
